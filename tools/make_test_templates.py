"""يبني قالبين تجريبيين (حقول AcroForm بنفس أسماء ومواضع الملحقين الحقيقيين)
لاختبار البرنامج عند غياب ملفات PDF الرسمية. لا تستعمله للطباعة الفعلية.
"""
import json
import sys
from pathlib import Path

from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent.parent
pdfmetrics.registerFont(TTFont("T", str(ROOT / "assets/fonts/times.ttf")))


def build(annexe: str, out: Path):
    d = json.load(open(ROOT / f"assets/data/Annexe_{annexe}_fields.json"))
    W, H = d["page"]["width_mm"] * mm, d["page"]["height_mm"] * mm
    c = canvas.Canvas(str(out), pagesize=(W, H))
    for it in d["vector_layout"][:1500]:
        if it["type"] == "line":
            (x1, y1), (x2, y2) = it["from_mm"], it["to_mm"]
            c.setLineWidth(0.5); c.line(x1*mm, H-y1*mm, x2*mm, H-y2*mm)
        elif it["type"] == "rectangle":
            r = it["rect_mm"]
            if r["width"] < 200:
                c.setLineWidth(0.4); c.rect(r["x"]*mm, H-(r["y"]+r["height"])*mm, r["width"]*mm, r["height"]*mm)
    for s in d["static_text_spans"]:
        if "ChromeSans" in s["font"] or s["font"] == "TimesNewRoman,Bold" or not s["text"].strip():
            continue
        c.setFont("T", s["font_size_pt"])
        c.drawString(s["bbox_mm"][0]*mm, H-s["bbox_mm"][3]*mm+2, s["text"])
    names = set()
    renamed = {}
    for f in d["interactive_fields"]:
        r = f["rect_mm"]; x, y = r["x"]*mm, H-(r["y"]+r["height"])*mm
        name = f["pdf_field_name"]
        if name in names:   # reportlab يمنع تكرار الأسماء؛ في القالب الحقيقي الاسم المكرر حقل واحد بعدة ودجتات
            name = f["id"]
            renamed[name] = f["pdf_field_name"]
        names.add(name)
        if f["type"] == "CheckBox":
            c.acroForm.checkbox(name=name, x=x, y=y, size=r["width"]*mm, borderWidth=1, checked=False)
        elif name == "Code_beneficiare":
            c.acroForm.textfield(name=name, x=x, y=y, width=r["width"]*mm, height=r["height"]*mm,
                                 borderWidth=0, fieldFlags="comb", maxlen=17, fontSize=15)
        elif f["type"] == "ComboBox":
            c.acroForm.textfield(name=name, x=x, y=y, width=r["width"]*mm, height=r["height"]*mm, borderWidth=0, fontSize=12)
        else:
            c.acroForm.textfield(name=name, x=x, y=y, width=r["width"]*mm, height=r["height"]*mm, borderWidth=0, fontSize=12)
    c.showPage(); c.save()
    # أعد الأسماء المكررة كما في القالب الحقيقي (ودجتات متعددة بنفس اسم الحقل)
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import TextStringObject, NameObject
    w = PdfWriter(clone_from=PdfReader(str(out)))
    for a in w.pages[0]["/Annots"]:
        a = a.get_object()
        if str(a.get("/T")) in renamed:
            a[NameObject("/T")] = TextStringObject(renamed[str(a["/T"])])
    w.write(str(out))


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "templates")
    out.mkdir(parents=True, exist_ok=True)
    for a in ("05", "06"):
        build(a, out / f"Annexe_{a}_Officiel.pdf")
        print("OK", out / f"Annexe_{a}_Officiel.pdf")
