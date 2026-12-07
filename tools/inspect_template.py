"""يفحص قالبي PDF الرسميين ويقارن أسماء حقولهما بما يتوقعه البرنامج.

    python -m tools.inspect_template
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config                          # noqa: E402
from app.documents import values_05, values_06  # noqa: E402
from app.pdf_engine import inspect_template, norm  # noqa: E402
from app import rules                            # noqa: E402


class _Dummy(dict):
    def __missing__(self, k): return "x"


def expected(annexe):
    lg = rules.compute(700000, 60, 40, "t1", "talia")
    ben = _Dummy(code="1" * 17, nom_prenom="x", adresse="x", account_no="x", bank="BADR",
                 date_decision="2025-01-01", permis_no="x", permis_date="2025-01-01")
    opt = _Dummy(commune="x", wilaya="x", daira="x")
    vals, checks = (values_05 if annexe == "05" else values_06)(ben, lg, opt)
    return {norm(k) for k in list(vals) + list(checks)}


ok = True
for a, p in config.TEMPLATES.items():
    print(f"\n== الملحق {a}: {p}")
    if not p.exists():
        print("   ✘ الملف غير موجود"); ok = False; continue
    ws = inspect_template(p)
    names = {norm(w.name) for w in ws}
    print(f"   {len(ws)} ودجت ({len(names)} حقلاً بأسماء مختلفة)")
    for w in ws:
        flags = [f for f, c in (("comb", w.is_comb), ("multiline", w.is_multiline)) if c]
        print(f"   - {w.name:48s} {w.ftype:5s} {w.w:6.1f}x{w.h:5.1f}pt  DA={w.da_size:<4} Q={w.quad} {' '.join(flags)}")
    missing = expected(a) - names
    extra = names - expected(a)
    if missing:
        ok = False; print("   ✘ حقول يتوقعها البرنامج وغير موجودة في القالب:", sorted(missing))
    if extra:
        print("   ℹ حقول في القالب لا يملؤها البرنامج:", sorted(extra))
print("\n" + ("✔ كل شيء متطابق" if ok else "✘ يوجد اختلاف — راجع الأسماء أعلاه"))
sys.exit(0 if ok else 1)
