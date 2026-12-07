"""محرك الطباعة: يكتب القيم فوق ملف PDF الأصلي دون إعادة رسمه.

الفكرة:
  1) نقرأ حقول الفورم (Widgets) من القالب الأصلي: الاسم، المستطيل، حجم الخط /DA،
     المحاذاة /Q، حقل الخانات (comb) و/MaxLen.
  2) نرسم القيم بخط واحد مضمَّن (reportlab) في طبقة شفافة بنفس مقاس الصفحة.
  3) ندمج الطبقة فوق الصفحة الأصلية ونحذف حقول الفورم (flatten).
النتيجة: الصفحة الأصلية كما هي بايت-ببايت (خطوطها وجداولها) + القيم فقط.
"""
from __future__ import annotations

import io
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, NameObject
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.lib.utils import simpleSplit

from . import config

ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")

# قيم افتراضية تُطبَّق فقط إذا لم يحدد القالب نفسه شيئاً (مفاتيح بحروف صغيرة).
FIELD_STYLE: dict[str, dict] = {
    "code_beneficiare": {"comb": 17, "size": 15, "align": "left"},
    "montant_en_lettre": {"size": 12, "align": "center"},
    "montant_en_chiffre": {"size": 14, "align": "center"},
    # الحقل في القالب الأصلي يغطي العنوان والسطرين المنقّطين معاً؛ نكتب فوق السطرين المنقّطين.
    # (خط الأساس من أعلى الحقل بالنقاط، البداية من يسار الحقل، العرض المتاح) — مقاسة من Annexe_06_fields.json
    "observation_complimentaire": {"multiline": True, "size": 12,
                                   "lines": [(18.8, 4.8, 517.0), (34.1, 4.8, 364.0)]},
    "observation_1_tranche": {"multiline": True, "size": 10},
    "observation_2_tranche": {"multiline": True, "size": 10},
}
DEFAULT_SIZE = 12.0
MIN_SIZE = 6.0
PAD = 2.0   # هامش داخل الحقل بالنقاط

_fonts_ready = False


def _register_fonts():
    global _fonts_ready
    if _fonts_ready:
        return
    reg, bold = config.VALUE_FONT_REGULAR, config.VALUE_FONT_BOLD
    pdfmetrics.registerFont(TTFont("HR-Regular", str(reg)))
    pdfmetrics.registerFont(TTFont("HR-Bold", str(bold if bold.exists() else reg)))
    _fonts_ready = True


def norm(name: str) -> str:
    return unicodedata.normalize("NFC", name or "").casefold()


@dataclass
class Widget:
    name: str
    rect: tuple[float, float, float, float]   # x0,y0,x1,y1 بإحداثيات PDF (أصل الإحداثيات أسفل اليسار)
    ftype: str                                # /Tx أو /Btn أو /Ch
    flags: int = 0
    maxlen: int | None = None
    quad: int = 0                             # 0 يسار، 1 وسط، 2 يمين
    da_size: float = 0.0

    @property
    def w(self): return self.rect[2] - self.rect[0]
    @property
    def h(self): return self.rect[3] - self.rect[1]
    @property
    def is_comb(self): return bool(self.flags & (1 << 24)) and bool(self.maxlen)
    @property
    def is_multiline(self): return bool(self.flags & (1 << 12))


def _inherited(annot, key):
    """يقرأ خاصية الحقل من الودجت أو من آبائه (Parent)."""
    obj = annot
    while obj is not None:
        if key in obj:
            return obj[key]
        obj = obj.get("/Parent")
        obj = obj.get_object() if obj is not None else None
    return None


def _full_name(annot) -> str:
    parts = []
    obj = annot
    while obj is not None:
        if "/T" in obj:
            parts.append(str(obj["/T"]))
        obj = obj.get("/Parent")
        obj = obj.get_object() if obj is not None else None
    return ".".join(reversed(parts))


def read_widgets(page) -> list[Widget]:
    out = []
    for ref in page.get("/Annots", []) or []:
        a = ref.get_object()
        if a.get("/Subtype") != "/Widget":
            continue
        name = _full_name(a)
        if not name:
            continue
        r = [float(x) for x in a["/Rect"]]
        rect = (min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3]))
        ft = str(_inherited(a, "/FT") or "")
        ff = int(_inherited(a, "/Ff") or 0)
        ml = _inherited(a, "/MaxLen")
        q = int(_inherited(a, "/Q") or 0)
        da = str(_inherited(a, "/DA") or "")
        m = re.search(r"([\d.]+)\s+Tf", da)
        out.append(Widget(name, rect, ft, ff, int(ml) if ml else None, q,
                          float(m.group(1)) if m else 0.0))
    return out


def has_arabic(text: str) -> bool:
    return bool(ARABIC_RE.search(text or ""))


def _style_for(w: Widget, bold: bool = True) -> dict:
    s = dict(FIELD_STYLE.get(norm(w.name), {}))
    size = s.get("size") or w.da_size or DEFAULT_SIZE      # حجم القالب أولاً إن وُجد
    if w.da_size:
        size = w.da_size
    comb = w.maxlen if w.is_comb else s.get("comb")
    align = {0: "left", 1: "center", 2: "right"}[w.quad] if w.quad else s.get("align", "left")
    if "align" in s and not w.quad:
        align = s["align"]
    return {"size": float(size), "comb": comb, "align": align,
            "bold": bool(s.get("bold", bold)), "multiline": w.is_multiline or bool(s.get("multiline"))}


def _fit_single(text: str, font: str, size: float, max_w: float) -> float:
    while size > MIN_SIZE and pdfmetrics.stringWidth(text, font, size) > max_w:
        size -= 0.25
    return size


def _wrap_variable(text: str, font: str, size: float, widths: list[float]):
    """يقسّم النص على أسطر بعروض مختلفة؛ يعيد None إن لم يتسع."""
    words, lines, cur = text.split(), [], ""
    for wd in words:
        trial = (cur + " " + wd).strip()
        if len(lines) < len(widths) and pdfmetrics.stringWidth(trial, font, size) <= widths[len(lines)]:
            cur = trial
        else:
            if not cur or len(lines) + 1 >= len(widths):
                return None
            lines.append(cur)
            cur = wd
            if pdfmetrics.stringWidth(cur, font, size) > widths[len(lines)]:
                return None
    if cur:
        lines.append(cur)
    return lines if len(lines) <= len(widths) else None


def _draw_text(c: canvas.Canvas, w: Widget, text: str, bold: bool = True) -> str | None:
    st = _style_for(w, bold)
    font = "HR-Bold" if st["bold"] else "HR-Regular"
    x0, y0, x1, y1 = w.rect
    max_w = w.w - 2 * PAD
    size = st["size"]
    cap = 0.66   # ارتفاع الحرف الكبير/الرقم نسبةً إلى حجم الخط (Times)

    c.setFillColorRGB(0, 0, 0)

    if st["comb"]:                                   # خانات متساوية (مثل رمز المستفيد 17 خانة)
        cell = w.w / st["comb"]
        size = min(size, cell * 1.3)
        base = (y0 + y1) / 2 - cap * size / 2
        for i, ch in enumerate(text[: st["comb"]]):
            cx = x0 + cell * (i + 0.5)
            c.setFont(font, size)
            c.drawCentredString(cx, base, ch)
        return

    spec = FIELD_STYLE.get(norm(w.name), {}).get("lines")
    if spec:                                          # أسطر ثابتة المواضع (فوق الخطوط المنقّطة)
        widths = [lw - PAD for (_, _, lw) in spec]
        lines = None
        while size >= MIN_SIZE and not (lines := _wrap_variable(text, font, size, widths)):
            size -= 0.5
        if not lines:
            return f"{w.name}: النص طويل جداً ولم يُطبع"
        c.setFont(font, size)
        for ln, (base_off, left, _) in zip(lines, spec):
            c.drawString(x0 + left, y1 - base_off, ln)
        return None

    if st["multiline"]:
        size = min(size, 12)
        lines = simpleSplit(text, font, size, max_w)
        while (len(lines) * size * 1.15 > w.h - 1) and size > MIN_SIZE:
            size -= 0.5
            lines = simpleSplit(text, font, size, max_w)
        c.setFont(font, size)
        y = y1 - PAD - size * 0.9
        for ln in lines:
            _aligned(c, ln, x0, x1, y, st["align"])
            y -= size * 1.15
        return

    size = _fit_single(text, font, size, max_w)
    c.setFont(font, size)
    base = (y0 + y1) / 2 - cap * size / 2
    _aligned(c, text, x0, x1, base, st["align"])


def _aligned(c, text, x0, x1, y, align):
    if align == "center":
        c.drawCentredString((x0 + x1) / 2, y, text)
    elif align == "right":
        c.drawRightString(x1 - PAD, y, text)
    else:
        c.drawString(x0 + PAD, y, text)


def _draw_cross(c: canvas.Canvas, w: Widget):
    x0, y0, x1, y1 = w.rect
    m = min(w.w, w.h) * 0.18
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(1.3)
    c.line(x0 + m, y0 + m, x1 - m, y1 - m)
    c.line(x0 + m, y1 - m, x1 - m, y0 + m)


def inspect_template(path: Path) -> list[Widget]:
    return read_widgets(PdfReader(str(path)).pages[0])


def fill_pdf(template: Path, values: dict[str, str], checks: dict[str, bool],
             whiteout: list[tuple[tuple[float, float, float, float], str, float]] | None = None,
             bold: bool = True) -> tuple[bytes, list[str]]:
    """يعيد (bytes للـ PDF الناتج، قائمة تحذيرات).

    values: اسم الحقل -> نص          checks: اسم الحقل -> هل توضع علامة X
    whiteout: [(مستطيل بالنقاط، نص بديل، حجم)] لاستبدال نص مطبوع ثابت (مثل اسم البنك).
    """
    _register_fonts()
    warnings: list[str] = []
    reader = PdfReader(str(template))
    writer = PdfWriter(clone_from=reader)
    page = writer.pages[0]
    box = page.mediabox
    llx, lly = float(box.left), float(box.bottom)
    pw, ph = float(box.width), float(box.height)
    if int(page.get("/Rotate", 0) or 0) % 360:
        warnings.append("الصفحة مدارة (Rotate)؛ تحقق من الطباعة")

    widgets = read_widgets(page)
    vals = {norm(k): v for k, v in values.items()}
    chks = {norm(k): v for k, v in checks.items()}
    present = {norm(w.name) for w in widgets}
    for k in list(vals) + list(chks):
        if k not in present:
            warnings.append(f"الحقل غير موجود في القالب: {k}")

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(pw, ph))
    c.translate(-llx, -lly)

    for rect, label, size in (whiteout or []):
        x0, y0, x1, y1 = rect
        c.setFillColorRGB(1, 1, 1)
        c.rect(x0, y0, x1 - x0, y1 - y0, stroke=0, fill=1)
        c.setFillColorRGB(0, 0, 0)
        c.setFont("HR-Bold" if bold else "HR-Regular", size)
        c.drawCentredString((x0 + x1) / 2, (y0 + y1) / 2 - 0.33 * size, label)

    for w in widgets:
        key = norm(w.name)
        if w.ftype == "/Btn":
            if chks.get(key):
                _draw_cross(c, w)
        elif key in vals and vals[key] not in (None, ""):
            text = str(vals[key])
            if has_arabic(text):
                warnings.append(f"{w.name}: نص عربي غير مدعوم في هذا النموذج (لاتيني فقط)")
                continue
            warn = _draw_text(c, w, text, bold)
            if warn:
                warnings.append(warn)
    c.showPage()
    c.save()
    buf.seek(0)

    page.merge_page(PdfReader(buf).pages[0])

    # flatten: حذف ودجتات الفورم + AcroForm حتى لا يغيّر أي عارض شكل القيم
    keep = ArrayObject([a for a in (page.get("/Annots") or [])
                        if a.get_object().get("/Subtype") != "/Widget"])
    if keep:
        page[NameObject("/Annots")] = keep
    elif "/Annots" in page:
        del page["/Annots"]
    if "/AcroForm" in writer._root_object:
        del writer._root_object["/AcroForm"]

    out = io.BytesIO()
    writer.write(out)
    return out.getvalue(), warnings


def merge_pdfs(chunks: list[bytes]) -> bytes:
    w = PdfWriter()
    for b in chunks:
        for p in PdfReader(io.BytesIO(b)).pages:
            w.add_page(p)
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


def describe_template(path: Path, bold: bool = True) -> dict:
    """وصف القالب للمحرر المرئي: مقاس الصفحة ومستطيلات الحقول (أصل الإحداثيات أعلى اليسار، بالنقاط)
    مع نفس حجم الخط والمحاذاة التي ستُستعمل عند الطباعة."""
    page = PdfReader(str(path)).pages[0]
    box = page.mediabox
    llx, top = float(box.left), float(box.top)
    fields = []
    for w in read_widgets(page):
        st = _style_for(w, bold)
        x0, y0, x1, y1 = w.rect
        fields.append({"name": w.name, "type": w.ftype, "rect": [x0 - llx, top - y1, x1 - llx, top - y0],
                       "size": st["size"], "align": st["align"], "comb": st["comb"],
                       "multiline": st["multiline"],
                       "lines": FIELD_STYLE.get(norm(w.name), {}).get("lines")})
    return {"width": float(box.width), "height": float(box.height), "fields": fields}
