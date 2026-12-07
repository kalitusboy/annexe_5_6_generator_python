"""خادم HTTP محلي بلا تبعيات (مكتبة بايثون القياسية فقط). واجهة JSON + ملفات static."""
import json
import mimetypes
import re
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from . import config, db, documents, exporter, rules, stats
from .pdf_engine import describe_template, inspect_template

mimetypes.add_type("text/javascript", ".mjs")
ROUTES = []


def route(method, pattern):
    def deco(fn):
        ROUTES.append((method, re.compile("^" + pattern + "$"), fn))
        return fn
    return deco


class ApiError(Exception):
    def __init__(self, msg, status=400):
        super().__init__(msg)
        self.status = status


def _int(q, key, default=None):
    v = q.get(key, [None])[0]
    return int(v) if v not in (None, "") else default


def _str(q, key, default=""):
    return q.get(key, [default])[0] or default


# ---------------- مراجع وإعدادات ----------------
@route("GET", r"/api/lookups")
def r_lookups(h, q, m):
    with db.session() as con:
        return db.lookups_tree(con)


@route("POST", r"/api/lookups/(wilaya|daira|commune|subdivisionnaire)")
def r_lookup_add(h, q, m):
    b = h.json()
    with db.session() as con:
        return {"id": db.add_lookup(con, m.group(1), b.get("name"), b.get("parent_id"))}


@route("DELETE", r"/api/lookups/(wilaya|daira|commune|subdivisionnaire)/(\d+)")
def r_lookup_del(h, q, m):
    with db.session() as con:
        db.delete_lookup(con, m.group(1), int(m.group(2)))
    return {"ok": True}


@route("PUT", r"/api/settings")
def r_settings(h, q, m):
    with db.session() as con:
        db.put_settings(con, h.json())
        return db.get_settings(con)


@route("GET", r"/api/meta")
def r_meta(h, q, m):
    return {"building_types": rules.BUILDING_TYPES, "tranches": rules.TRANCHES, "banks": rules.BANKS}


@route("GET", r"/api/health")
def r_health(h, q, m):
    out = {}
    for a, p in config.TEMPLATES.items():
        info = {"path": str(p), "exists": p.exists()}
        if p.exists():
            ws = inspect_template(p)
            info["fields"] = len(ws)
            info["field_names"] = sorted({w.name for w in ws})
        out[a] = info
    return out


# ---------------- القوالب (للمحرر المرئي) ----------------
def _tpl(a):
    p = config.TEMPLATES[a]
    if not p.exists():
        raise ApiError(f"القالب غير موجود: {p}", 404)
    return p


@route("GET", r"/api/templates/(05|06)/pdf")
def r_tpl_pdf(h, q, m):
    p = _tpl(m.group(1))
    return ("pdf", p.read_bytes(), p.name, False)


@route("GET", r"/api/templates/(05|06)/fields")
def r_tpl_fields(h, q, m):
    with db.session() as con:
        bold = db.get_settings(con)["value_bold"] == "1"
    d = describe_template(_tpl(m.group(1)), bold)
    d["bold"] = bold
    return d


# ---------------- المنطق ----------------
@route("POST", r"/api/logic/preview")
def r_preview(h, q, m):
    b = h.json()
    with db.session() as con:
        s = db.get_settings(con)
        building, tranche = b.get("building_type", "talia"), b.get("tranche", "t1")
        lg = rules.compute(int(s[f"aid_total_{building}"]), int(s["pct_t1"]), int(s["pct_t2"]), tranche, building)
        return {"logic": lg.to_dict(), "pieces": rules.pieces_jointes(tranche)}


# ---------------- المستفيدون ----------------
@route("GET", r"/api/beneficiaries")
def r_ben_list(h, q, m):
    with db.session() as con:
        total, rows = db.search_beneficiaries(
            con, _str(q, "q"), _int(q, "commune_id"), _str(q, "building") or None,
            _str(q, "bank") or None, _str(q, "pending") or None,
            limit=min(_int(q, "limit", 50), 500), offset=_int(q, "offset", 0))
        return {"total": total, "items": rows}


@route("GET", r"/api/beneficiaries/lookup")
def r_ben_lookup(h, q, m):
    with db.session() as con:
        return {"matches": db.find_by_code(con, _str(q, "code"))}


@route("GET", r"/api/beneficiaries/(\d+)")
def r_ben_get(h, q, m):
    with db.session() as con:
        b = db.get_beneficiary(con, int(m.group(1)))
        if not b:
            raise ApiError("غير موجود", 404)
        _, docs = db.search_documents(con, q=b["code"], limit=200)
        b["documents"] = [d for d in docs if d["beneficiary_id"] == b["id"]]
        return b


@route("POST", r"/api/beneficiaries")
def r_ben_save(h, q, m):
    with db.session() as con:
        return {"id": db.upsert_beneficiary(con, h.json())}


@route("DELETE", r"/api/beneficiaries/(\d+)")
def r_ben_del(h, q, m):
    with db.session() as con:
        files = db.delete_beneficiary(con, int(m.group(1)))
    for f in files:
        (config.PDF_DIR / f).unlink(missing_ok=True)
    return {"ok": True}


# ---------------- الوثائق ----------------
@route("POST", r"/api/documents/generate")
def r_generate(h, q, m):
    b = h.json()
    with db.session() as con:
        res = documents.generate(con, b.get("beneficiary", {}), b.get("options", {}), b.get("annexes", []))
    return {"documents": res}


@route("GET", r"/api/documents")
def r_docs(h, q, m):
    with db.session() as con:
        total, rows = db.search_documents(
            con, _str(q, "q"), _str(q, "annexe") or None, _str(q, "tranche") or None,
            _str(q, "from") or None, _str(q, "to") or None,
            limit=min(_int(q, "limit", 50), 500), offset=_int(q, "offset", 0))
        for r in rows:
            r.pop("params", None)
        return {"total": total, "items": rows}


@route("GET", r"/api/documents/merged")
def r_merged(h, q, m):
    ids = [int(x) for x in _str(q, "ids").split(",") if x.strip().isdigit()]
    if not ids:
        raise ApiError("ids فارغة")
    with db.session() as con:
        data = documents.merged(con, ids)
    return ("pdf", data, "annexes.pdf", False)


@route("GET", r"/api/documents/(\d+)/pdf")
def r_pdf(h, q, m):
    with db.session() as con:
        data, name = documents.pdf_bytes(con, int(m.group(1)))
    return ("pdf", data, name, _str(q, "download") == "1")


@route("DELETE", r"/api/documents/(\d+)")
def r_doc_del(h, q, m):
    with db.session() as con:
        f = db.delete_document(con, int(m.group(1)))
    if f:
        (config.PDF_DIR / f).unlink(missing_ok=True)
    return {"ok": True}


# ---------------- إحصائيات وتصدير ----------------
@route("GET", r"/api/stats")
def r_stats(h, q, m):
    with db.session() as con:
        return stats.dashboard(con)


@route("GET", r"/api/export\.xlsx")
def r_export(h, q, m):
    with db.session() as con:
        data = exporter.to_xlsx(con)
    return ("xlsx", data, "habitat_rural.xlsx", True)


# ---------------- المعالج ----------------
class Handler(BaseHTTPRequestHandler):
    server_version = "HabitatRural/3.0"

    def log_message(self, fmt, *a):
        if "--quiet" not in sys.argv:
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % a))

    def json(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 2_000_000:
            raise ApiError("الطلب كبير جداً", 413)
        return json.loads(self.rfile.read(n) or b"{}")

    def _send(self, status, body: bytes, ctype, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _dispatch(self, method):
        u = urlparse(self.path)
        path, q = unquote(u.path), parse_qs(u.query)
        if path.startswith("/api/"):
            # حماية بسيطة من طلبات المواقع الأخرى (CSRF) على الخادم المحلي
            origin = self.headers.get("Origin")
            if origin and urlparse(origin).netloc != self.headers.get("Host"):
                return self._send(403, b'{"error":"forbidden"}', "application/json")
            for mth, rx, fn in ROUTES:
                mt = rx.match(path)
                if mth == method and mt:
                    try:
                        res = fn(self, q, mt)
                        if isinstance(res, tuple):
                            kind, data, name, download = res
                            ctype = "application/pdf" if kind == "pdf" else \
                                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                            disp = ("attachment" if download else "inline") + f'; filename="{name}"'
                            return self._send(200, data, ctype, {"Content-Disposition": disp})
                        return self._send(200, json.dumps(res, ensure_ascii=False).encode(), "application/json")
                    except ApiError as e:
                        return self._send(e.status, json.dumps({"error": str(e)}, ensure_ascii=False).encode(),
                                          "application/json")
                    except (ValueError, KeyError, FileNotFoundError, json.JSONDecodeError) as e:
                        return self._send(400, json.dumps({"error": str(e)}, ensure_ascii=False).encode(),
                                          "application/json")
                    except Exception as e:
                        traceback.print_exc()
                        return self._send(500, json.dumps({"error": f"خطأ داخلي: {e}"}, ensure_ascii=False).encode(),
                                          "application/json")
            return self._send(404, b'{"error":"not found"}', "application/json")
        if method != "GET":
            return self._send(405, b"", "text/plain")
        rel = "index.html" if path in ("/", "") else path.lstrip("/")
        f = (config.STATIC_DIR / rel).resolve()
        if config.STATIC_DIR.resolve() not in f.parents or not f.is_file():
            return self._send(404, b"not found", "text/plain")
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        self._send(200, f.read_bytes(), ctype)

    do_GET = lambda self: self._dispatch("GET")
    do_POST = lambda self: self._dispatch("POST")
    do_PUT = lambda self: self._dispatch("PUT")
    do_DELETE = lambda self: self._dispatch("DELETE")


def make_server(host=None, port=None) -> ThreadingHTTPServer:
    db.init_db()
    return ThreadingHTTPServer((host or config.HOST, port if port is not None else config.PORT), Handler)
