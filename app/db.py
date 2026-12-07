"""قاعدة البيانات (SQLite). المخطط:

wilayas ─1:N─ dairas ─1:N─ communes
subdivisionnaires
beneficiaries ──N:1──► communes          (المستفيد = رقم القرار + بياناته + نوع البناء + رخصة البناء)
documents     ──N:1──► beneficiaries     (كل ملحق مولَّد: النوع، الشطر، المبلغ، ملف PDF، لقطة كاملة للمدخلات)
settings                                 (قيم الإعانة والنسب)
"""
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime

from . import config
from .rules import DEFAULT_SETTINGS

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS wilayas (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS dairas (
  id INTEGER PRIMARY KEY, wilaya_id INTEGER NOT NULL REFERENCES wilayas(id) ON DELETE CASCADE,
  name TEXT NOT NULL, UNIQUE (wilaya_id, name));
CREATE TABLE IF NOT EXISTS communes (
  id INTEGER PRIMARY KEY, daira_id INTEGER NOT NULL REFERENCES dairas(id) ON DELETE CASCADE,
  name TEXT NOT NULL, UNIQUE (daira_id, name));
CREATE TABLE IF NOT EXISTS subdivisionnaires (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS beneficiaries (
  id INTEGER PRIMARY KEY,
  code TEXT NOT NULL UNIQUE,
  last5 TEXT NOT NULL,
  nom_prenom TEXT NOT NULL,
  adresse TEXT NOT NULL DEFAULT '',
  commune_id INTEGER REFERENCES communes(id) ON DELETE SET NULL,
  account_no TEXT NOT NULL DEFAULT '',
  bank TEXT NOT NULL DEFAULT 'BADR',
  date_decision TEXT NOT NULL,
  building_type TEXT NOT NULL DEFAULT 'talia' CHECK (building_type IN ('talia','ardhi')),
  permis_no TEXT NOT NULL DEFAULT '',
  permis_date TEXT,
  phone TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_ben_last5 ON beneficiaries(last5);
CREATE INDEX IF NOT EXISTS ix_ben_nom ON beneficiaries(nom_prenom);
CREATE INDEX IF NOT EXISTS ix_ben_commune ON beneficiaries(commune_id);

CREATE TABLE IF NOT EXISTS documents (
  id INTEGER PRIMARY KEY,
  beneficiary_id INTEGER NOT NULL REFERENCES beneficiaries(id) ON DELETE CASCADE,
  annexe TEXT NOT NULL CHECK (annexe IN ('05','06')),
  tranche TEXT NOT NULL CHECK (tranche IN ('t1','t2','both')),
  building_type TEXT NOT NULL,
  bank TEXT NOT NULL,
  amount INTEGER NOT NULL,
  doc_date TEXT,
  wilaya TEXT NOT NULL DEFAULT '', daira TEXT NOT NULL DEFAULT '', commune TEXT NOT NULL DEFAULT '',
  subdivisionnaire TEXT NOT NULL DEFAULT '',
  params TEXT NOT NULL,
  pdf_file TEXT NOT NULL,
  created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_doc_ben ON documents(beneficiary_id);
CREATE INDEX IF NOT EXISTS ix_doc_created ON documents(created_at);
"""

DEFAULT_LOOKUPS = {
    "CHLEF": {"CHLEF": ["Chlef"], "TABLAT": ["Deux bassins", "Ouled Fares"]},
    "MEDEA": {},
}
DEFAULT_SUBDIVISIONNAIRES = ["AMRANI AHMED"]


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(config.DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = WAL")
    return con


@contextmanager
def session():
    con = connect()
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def init_db():
    with session() as con:
        con.executescript(SCHEMA)
        for k, v in DEFAULT_SETTINGS.items():
            con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES (?,?)", (k, v))
        if con.execute("SELECT COUNT(*) FROM wilayas").fetchone()[0] == 0:
            for w, dairas in DEFAULT_LOOKUPS.items():
                wid = con.execute("INSERT INTO wilayas(name) VALUES (?)", (w,)).lastrowid
                for d, communes in dairas.items():
                    did = con.execute("INSERT INTO dairas(wilaya_id,name) VALUES (?,?)", (wid, d)).lastrowid
                    for c in communes:
                        con.execute("INSERT INTO communes(daira_id,name) VALUES (?,?)", (did, c))
        if con.execute("SELECT COUNT(*) FROM subdivisionnaires").fetchone()[0] == 0:
            for s in DEFAULT_SUBDIVISIONNAIRES:
                con.execute("INSERT INTO subdivisionnaires(name) VALUES (?)", (s,))
        con.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


# ---------------- إعدادات ----------------
def get_settings(con) -> dict:
    s = dict(DEFAULT_SETTINGS)
    s.update({r["key"]: r["value"] for r in con.execute("SELECT key,value FROM settings")})
    return s


def put_settings(con, data: dict):
    for k, v in data.items():
        if k not in DEFAULT_SETTINGS:
            continue
        if not re.fullmatch(r"\d{1,9}", str(v)):
            raise ValueError(f"قيمة غير صالحة: {k}")
        con.execute("INSERT INTO settings(key,value) VALUES (?,?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, str(v)))
    s = get_settings(con)
    if int(s["pct_t1"]) + int(s["pct_t2"]) != 100:
        raise ValueError("مجموع نسبتي الشطرين يجب أن يساوي 100")


# ---------------- جداول المراجع ----------------
def lookups_tree(con) -> dict:
    tree = []
    for w in con.execute("SELECT * FROM wilayas ORDER BY name"):
        dairas = []
        for d in con.execute("SELECT * FROM dairas WHERE wilaya_id=? ORDER BY name", (w["id"],)):
            communes = [dict(c) for c in con.execute(
                "SELECT id,name FROM communes WHERE daira_id=? ORDER BY name", (d["id"],))]
            dairas.append({"id": d["id"], "name": d["name"], "communes": communes})
        tree.append({"id": w["id"], "name": w["name"], "dairas": dairas})
    subs = [dict(r) for r in con.execute("SELECT id,name FROM subdivisionnaires ORDER BY name")]
    return {"wilayas": tree, "subdivisionnaires": subs, "settings": get_settings(con)}


def add_lookup(con, kind: str, name: str, parent_id=None) -> int:
    name = (name or "").strip()
    if not name:
        raise ValueError("الاسم فارغ")
    if kind == "wilaya":
        sql, args = "INSERT INTO wilayas(name) VALUES (?)", (name,)
    elif kind == "daira":
        sql, args = "INSERT INTO dairas(wilaya_id,name) VALUES (?,?)", (parent_id, name)
    elif kind == "commune":
        sql, args = "INSERT INTO communes(daira_id,name) VALUES (?,?)", (parent_id, name)
    elif kind == "subdivisionnaire":
        sql, args = "INSERT INTO subdivisionnaires(name) VALUES (?)", (name,)
    else:
        raise ValueError("نوع غير معروف")
    try:
        return con.execute(sql, args).lastrowid
    except sqlite3.IntegrityError:
        raise ValueError("العنصر موجود مسبقاً أو الأب غير صالح")


def delete_lookup(con, kind: str, item_id: int):
    table = {"wilaya": "wilayas", "daira": "dairas", "commune": "communes",
             "subdivisionnaire": "subdivisionnaires"}.get(kind)
    if not table:
        raise ValueError("نوع غير معروف")
    con.execute(f"DELETE FROM {table} WHERE id=?", (item_id,))


def commune_path(con, commune_id):
    """(wilaya, daira, commune) كنصوص — العلاقة بين البلدية والدائرة والولاية."""
    if not commune_id:
        return ("", "", "")
    r = con.execute("""SELECT w.name AS w, d.name AS d, c.name AS c FROM communes c
                       JOIN dairas d ON d.id=c.daira_id JOIN wilayas w ON w.id=d.wilaya_id
                       WHERE c.id=?""", (commune_id,)).fetchone()
    return (r["w"], r["d"], r["c"]) if r else ("", "", "")


# ---------------- المستفيدون ----------------
BEN_COLS = ("code", "nom_prenom", "adresse", "commune_id", "account_no", "bank",
            "date_decision", "building_type", "permis_no", "permis_date", "phone", "notes")

BEN_SELECT = """
SELECT b.*, c.name AS commune, d.name AS daira, w.name AS wilaya,
  (SELECT COUNT(*) FROM documents x WHERE x.beneficiary_id=b.id) AS docs_count,
  EXISTS(SELECT 1 FROM documents x WHERE x.beneficiary_id=b.id AND x.tranche IN ('t1','both')) AS t1_done,
  EXISTS(SELECT 1 FROM documents x WHERE x.beneficiary_id=b.id AND x.tranche IN ('t2','both')) AS t2_done
FROM beneficiaries b
LEFT JOIN communes c ON c.id=b.commune_id
LEFT JOIN dairas d ON d.id=c.daira_id
LEFT JOIN wilayas w ON w.id=d.wilaya_id
"""


def upsert_beneficiary(con, data: dict) -> int:
    code = re.sub(r"\s+", "", str(data.get("code", "")))
    if not re.fullmatch(r"\d{5,25}", code):
        raise ValueError("رمز المستفيد يجب أن يكون أرقاماً فقط (5 على الأقل)")
    if not str(data.get("nom_prenom", "")).strip():
        raise ValueError("الاسم واللقب إجباري")
    row = {k: data.get(k) for k in BEN_COLS}
    row["code"] = code
    for k in ("nom_prenom", "adresse", "account_no", "permis_no", "phone", "notes"):
        row[k] = (row.get(k) or "").strip()
    row["bank"] = row.get("bank") or "BADR"
    row["building_type"] = row.get("building_type") or "talia"
    row["commune_id"] = row.get("commune_id") or None
    row["permis_date"] = row.get("permis_date") or None
    if not row.get("date_decision"):
        raise ValueError("تاريخ القرار إجباري")
    ts = now()
    existing = con.execute("SELECT id FROM beneficiaries WHERE code=?", (code,)).fetchone()
    if existing:
        sets = ", ".join(f"{k}=?" for k in BEN_COLS if k != "code")
        con.execute(f"UPDATE beneficiaries SET {sets}, updated_at=? WHERE id=?",
                    [row[k] for k in BEN_COLS if k != "code"] + [ts, existing["id"]])
        return existing["id"]
    cols = ", ".join(BEN_COLS) + ", last5, created_at, updated_at"
    qs = ", ".join("?" * (len(BEN_COLS) + 3))
    return con.execute(f"INSERT INTO beneficiaries({cols}) VALUES ({qs})",
                       [row[k] for k in BEN_COLS] + [code[-5:], ts, ts]).lastrowid


def get_beneficiary(con, ben_id: int):
    r = con.execute(BEN_SELECT + " WHERE b.id=?", (ben_id,)).fetchone()
    return dict(r) if r else None


def find_by_code(con, code: str) -> list[dict]:
    """بحث بالرمز كاملاً أو آخر 5 أرقام (كما في التطبيق الأصلي)."""
    code = re.sub(r"\s+", "", code or "")
    if not code:
        return []
    rows = con.execute(BEN_SELECT + " WHERE b.code=?", (code,)).fetchall()
    if not rows and len(code) >= 5:
        rows = con.execute(BEN_SELECT + " WHERE b.last5=? OR b.code LIKE ? ORDER BY b.code",
                           (code[-5:], "%" + code)).fetchall()
    return [dict(r) for r in rows]


def search_beneficiaries(con, q="", commune_id=None, building=None, bank=None,
                         pending=None, limit=50, offset=0):
    where, args = [], []
    if q:
        like = f"%{q.strip()}%"
        where.append("(b.code LIKE ? OR b.nom_prenom LIKE ? OR b.account_no LIKE ? OR b.adresse LIKE ?)")
        args += [like] * 4
    if commune_id:
        where.append("b.commune_id=?"); args.append(commune_id)
    if building:
        where.append("b.building_type=?"); args.append(building)
    if bank:
        where.append("b.bank=?"); args.append(bank)
    if pending == "t1":
        where.append("NOT EXISTS(SELECT 1 FROM documents x WHERE x.beneficiary_id=b.id AND x.tranche IN ('t1','both'))")
    elif pending == "t2":
        where.append("NOT EXISTS(SELECT 1 FROM documents x WHERE x.beneficiary_id=b.id AND x.tranche IN ('t2','both'))")
    w = (" WHERE " + " AND ".join(where)) if where else ""
    total = con.execute(f"SELECT COUNT(*) FROM beneficiaries b{w}", args).fetchone()[0]
    rows = con.execute(BEN_SELECT + w + " ORDER BY b.updated_at DESC LIMIT ? OFFSET ?",
                       args + [limit, offset]).fetchall()
    return total, [dict(r) for r in rows]


def delete_beneficiary(con, ben_id: int) -> list[str]:
    files = [r["pdf_file"] for r in con.execute(
        "SELECT pdf_file FROM documents WHERE beneficiary_id=?", (ben_id,))]
    con.execute("DELETE FROM beneficiaries WHERE id=?", (ben_id,))
    return files


# ---------------- الوثائق ----------------
def insert_document(con, **kw) -> int:
    kw["params"] = json.dumps(kw["params"], ensure_ascii=False)
    kw["created_at"] = now()
    cols = ", ".join(kw)
    return con.execute(f"INSERT INTO documents({cols}) VALUES ({', '.join('?' * len(kw))})",
                       list(kw.values())).lastrowid


DOC_SELECT = """
SELECT d.*, b.code, b.nom_prenom, b.last5 FROM documents d
JOIN beneficiaries b ON b.id=d.beneficiary_id
"""


def search_documents(con, q="", annexe=None, tranche=None, date_from=None, date_to=None,
                     limit=50, offset=0):
    where, args = [], []
    if q:
        where.append("(b.code LIKE ? OR b.nom_prenom LIKE ? OR d.commune LIKE ?)")
        args += [f"%{q.strip()}%"] * 3
    if annexe:
        where.append("d.annexe=?"); args.append(annexe)
    if tranche:
        where.append("d.tranche=?"); args.append(tranche)
    if date_from:
        where.append("substr(d.created_at,1,10)>=?"); args.append(date_from)
    if date_to:
        where.append("substr(d.created_at,1,10)<=?"); args.append(date_to)
    w = (" WHERE " + " AND ".join(where)) if where else ""
    total = con.execute(f"SELECT COUNT(*) FROM documents d JOIN beneficiaries b ON b.id=d.beneficiary_id{w}",
                        args).fetchone()[0]
    rows = con.execute(DOC_SELECT + w + " ORDER BY d.id DESC LIMIT ? OFFSET ?", args + [limit, offset]).fetchall()
    return total, [dict(r) for r in rows]


def get_document(con, doc_id: int):
    r = con.execute(DOC_SELECT + " WHERE d.id=?", (doc_id,)).fetchone()
    return dict(r) if r else None


def delete_document(con, doc_id: int):
    r = con.execute("SELECT pdf_file FROM documents WHERE id=?", (doc_id,)).fetchone()
    con.execute("DELETE FROM documents WHERE id=?", (doc_id,))
    return r["pdf_file"] if r else None
