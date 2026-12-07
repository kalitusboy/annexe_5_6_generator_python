"""ربط البيانات بحقول الملحقين وتوليد ملفات PDF (منقول من pdf_generator.dart)."""
import json
import re
from datetime import date
from pathlib import Path

from . import config, db, rules
from .pdf_engine import fill_pdf, merge_pdfs, has_arabic


def fmt_date(iso: str | None) -> str:
    if not iso:
        return ""
    y, m, d = iso[:10].split("-")
    return f"{d}/{m}/{y}"


def _check_date(label: str, v):
    if v and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        raise ValueError(f"تاريخ غير صالح: {label}")


def build_logic(con, ben: dict, tranche: str) -> rules.AnnexeLogic:
    s = db.get_settings(con)
    total = int(s[f"aid_total_{ben['building_type']}"])
    return rules.compute(total, int(s["pct_t1"]), int(s["pct_t2"]), tranche, ben["building_type"])


def values_05(ben, logic, opt):
    vals = {
        "Code_beneficiare": ben["code"],
        "nom_prenom_prenom_pere_benificiare": ben["nom_prenom"],
        "adresse_beneficiare": ben["adresse"],
        "Dernier_cinq_chiffre_code_beneficiare": ben["code"][-5:],
        "date_decision": fmt_date(ben["date_decision"]),
        "date_demande": fmt_date(opt.get("date_demande")),
        "Commune": opt["commune"],
        "Montant_en_chiffre": logic.amount_num,
        "MONTANT_EN_LETTRE": logic.amount_txt,
        "Numero_ccp": ben["account_no"],
    }
    checks = {"Premiere_TRANCHE": logic.is_t1, "Deuxième_TRANCHE": logic.is_t2}
    return vals, checks


def values_06(ben, logic, opt):
    vals = {
        "Wilaya": opt["wilaya"], "Daira": opt["daira"], "Commune": opt["commune"],
        "Nom_subdivisionnaire": opt.get("subdivisionnaire", ""),
        "nom_prenom_prenom_pere_benificiare": ben["nom_prenom"],
        "adresse_beneficiare": ben["adresse"],
        "Dernier_cinq_chiffre_code_beneficiare": ben["code"][-5:],
        "date_decision": fmt_date(ben["date_decision"]),
        "Date_visite": fmt_date(opt.get("date_visite")),
        "date_elaboration_de_pv": fmt_date(opt.get("date_pv")),
        "Numero_permis_de_construire": ben["permis_no"],
        "Date_permis_de_construire": fmt_date(ben["permis_date"]),
        "Type_de_travaux_1_tranche": logic.rubrique1,
        "Type_de_travaux_2_tranche": logic.rubrique2,
        "Pourcentage_de_travaux_1_tranche_en_chiffre": logic.pct1_num,
        "Pourcentage_de_travaux_2_tranche_en_chiffre": logic.pct2_num,
        "Pourcentage_de_travaux_1_tranche_en_lettre": logic.pct1_txt,
        "Pourcentage_de_travaux_2_tranche_en_lettre": logic.pct2_txt,
        "Observation_1_tranche": opt.get("observation1", ""),
        "Observation_2_tranche": opt.get("observation2", ""),
        "Observation_complimentaire": opt.get("observation_comp", ""),
    }
    checks = {"Premiere_tranche": logic.is_t1, "Deuxième_tranche": logic.is_t2}
    return vals, checks


def _bank_whiteout(annexe: str, bank: str, page_h_pt: float):
    """الملحق 05 يطبع كلمة BADR ثابتة؛ إن اختار المستخدم بنكاً آخر نستبدلها."""
    if annexe != "05" or bank == "BADR":
        return None
    d = json.load(open(config.FIELDS_JSON["05"], encoding="utf-8"))
    mm = 72 / 25.4
    for s in d["static_text_spans"]:
        if s["text"].strip() == "BADR":
            x0, y0, x1, y1 = s["bbox_mm"]
            rect = (x0 * mm - 1, page_h_pt - y1 * mm - 1, x1 * mm + 1, page_h_pt - y0 * mm + 1)
            return [(rect, bank, 12)]
    return None


def render(annexe: str, ben: dict, logic, opt: dict, bold: bool = True) -> tuple[bytes, list[str]]:
    tpl = config.TEMPLATES[annexe]
    if not tpl.exists():
        raise FileNotFoundError(f"ضع القالب الرسمي هنا: {tpl}")
    vals, checks = (values_05 if annexe == "05" else values_06)(ben, logic, opt)
    for k, v in vals.items():
        if has_arabic(str(v)):
            raise ValueError(f"الحقل «{k}» يحتوي حروفاً عربية؛ النموذج يطبع بالحروف اللاتينية فقط")
    from pypdf import PdfReader
    page_h = float(PdfReader(str(tpl)).pages[0].mediabox.height)
    return fill_pdf(tpl, vals, checks, _bank_whiteout(annexe, ben["bank"], page_h), bold=bold)


def generate(con, ben_data: dict, options: dict, annexes: list[str]) -> list[dict]:
    """يحفظ المستفيد، ثم يولّد الملاحق المطلوبة ويسجلها في قاعدة البيانات."""
    tranche = options.get("tranche", "t1")
    for k in ("date_demande", "date_visite", "date_pv"):
        _check_date(k, options.get(k))
    _check_date("permis_date", ben_data.get("permis_date"))
    annexes = [a for a in annexes if a in ("05", "06")]
    if not annexes:
        raise ValueError("اختر ملحقاً واحداً على الأقل")
    if "06" in annexes and not (ben_data.get("permis_no") or "").strip():
        raise ValueError("رقم رخصة البناء إجباري للملحق 06")
    if "05" in annexes and not (ben_data.get("account_no") or "").strip():
        raise ValueError("رقم الحساب إجباري للملحق 05")

    ben_id = db.upsert_beneficiary(con, ben_data)
    ben = db.get_beneficiary(con, ben_id)
    wilaya, daira, commune = db.commune_path(con, ben["commune_id"])
    # أسماء الولاية/الدائرة/البلدية تُطبع بالحروف الكبيرة كما في النموذج المملوء الأصلي
    opt = dict(options, wilaya=wilaya.upper(), daira=daira.upper(), commune=commune.upper())
    if not commune:
        raise ValueError("اختر البلدية")
    logic = build_logic(con, ben, tranche)
    bold = db.get_settings(con)["value_bold"] == "1"

    results = []
    for a in annexes:
        pdf, warns = render(a, ben, logic, opt, bold)
        stamp = date.today().strftime("%Y%m%d")
        safe = re.sub(r"[^A-Za-z0-9_-]+", "_", ben["nom_prenom"]).strip("_")[:40] or "benef"
        doc_id = db.insert_document(
            con, beneficiary_id=ben_id, annexe=a, tranche=tranche, building_type=ben["building_type"],
            bank=ben["bank"], amount=logic.amount,
            doc_date=opt.get("date_demande") if a == "05" else opt.get("date_pv"),
            wilaya=wilaya, daira=daira, commune=commune,
            subdivisionnaire=opt.get("subdivisionnaire", "") if a == "06" else "",
            params={"options": options, "logic": logic.to_dict(), "beneficiary": {
                k: ben[k] for k in ("code", "nom_prenom", "adresse", "account_no", "bank",
                                    "date_decision", "building_type", "permis_no", "permis_date")}},
            pdf_file="pending")
        fname = f"{doc_id:06d}_A{a}_{safe}_{stamp}.pdf"
        (config.PDF_DIR / fname).write_bytes(pdf)
        con.execute("UPDATE documents SET pdf_file=? WHERE id=?", (fname, doc_id))
        results.append({"id": doc_id, "annexe": a, "file": fname, "warnings": warns,
                        "amount": logic.amount})
    return results


def pdf_bytes(con, doc_id: int) -> tuple[bytes, str]:
    d = db.get_document(con, doc_id)
    if not d:
        raise KeyError("وثيقة غير موجودة")
    p = config.PDF_DIR / d["pdf_file"]
    if not p.exists():
        raise FileNotFoundError("ملف PDF محذوف من القرص")
    return p.read_bytes(), d["pdf_file"]


def merged(con, ids: list[int]) -> bytes:
    return merge_pdfs([pdf_bytes(con, i)[0] for i in ids])
