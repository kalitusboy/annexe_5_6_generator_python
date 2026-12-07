"""تصدير Excel."""
import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import db, rules

HEAD_FILL = PatternFill("solid", fgColor="1F4E79")


def _sheet(ws, headers, rows):
    ws.sheet_view.rightToLeft = True
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = HEAD_FILL
        c.alignment = Alignment(horizontal="center")
    for r in rows:
        ws.append(r)
    for i, h in enumerate(headers, 1):
        width = max([len(str(h))] + [len(str(r[i - 1])) for r in rows[:300]]) + 3
        ws.column_dimensions[get_column_letter(i)].width = min(width, 45)
    ws.freeze_panes = "A2"


def to_xlsx(con) -> bytes:
    wb = Workbook()
    _, bens = db.search_beneficiaries(con, limit=10**6)
    _sheet(wb.active, ["الرمز", "الاسم", "العنوان", "البلدية", "الدائرة", "الولاية", "رقم الحساب", "البنك",
                       "تاريخ القرار", "نوع البناء", "رخصة البناء", "تاريخ الرخصة", "الشطر 1", "الشطر 2"],
           [[b["code"], b["nom_prenom"], b["adresse"], b["commune"], b["daira"], b["wilaya"], b["account_no"],
             b["bank"], b["date_decision"], rules.BUILDING_TYPES[b["building_type"]], b["permis_no"],
             b["permis_date"], "✔" if b["t1_done"] else "", "✔" if b["t2_done"] else ""] for b in bens])
    wb.active.title = "المستفيدون"
    _, docs = db.search_documents(con, limit=10**6)
    ws = wb.create_sheet("الوثائق")
    _sheet(ws, ["#", "التاريخ", "الملحق", "الرمز", "الاسم", "الشطر", "المبلغ (DA)", "البنك", "البلدية", "المعاين"],
           [[d["id"], d["created_at"][:16].replace("T", " "), d["annexe"], d["code"], d["nom_prenom"],
             rules.TRANCHES[d["tranche"]], d["amount"], d["bank"], d["commune"], d["subdivisionnaire"]]
            for d in docs])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
