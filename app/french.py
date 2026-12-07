"""تحويل المبلغ إلى حروف فرنسية بنفس أسلوب النموذج الرسمي (بدون شرطات).

مثال النموذج: 280000 -> "DEUX CENT QUATRE VINGT MILLE"
قاعدة الإملاء: cent / vingt يأخذان s فقط إذا كانا في نهاية الرقم كله
(deux cents dinars) ولا يأخذانها قبل mille/million (sept cent mille).
"""

_UNITS = ["", "UN", "DEUX", "TROIS", "QUATRE", "CINQ", "SIX", "SEPT", "HUIT", "NEUF",
          "DIX", "ONZE", "DOUZE", "TREIZE", "QUATORZE", "QUINZE", "SEIZE",
          "DIX SEPT", "DIX HUIT", "DIX NEUF"]
_TENS = ["", "", "VINGT", "TRENTE", "QUARANTE", "CINQUANTE", "SOIXANTE"]


def _below100(n: int, final: bool) -> str:
    if n < 20:
        return _UNITS[n]
    t, u = divmod(n, 10)
    if t in (2, 3, 4, 5, 6):
        if u == 0:
            return _TENS[t]
        return f"{_TENS[t]} ET UN" if u == 1 else f"{_TENS[t]} {_UNITS[u]}"
    if t == 7:      # 70-79 = soixante + (10..19)
        return "SOIXANTE ET ONZE" if u == 1 else f"SOIXANTE {_UNITS[10 + u]}"
    # 80-99 = quatre-vingt(s) + ...
    if t == 8:
        return ("QUATRE VINGTS" if final else "QUATRE VINGT") if u == 0 else f"QUATRE VINGT {_UNITS[u]}"
    return f"QUATRE VINGT {_UNITS[10 + u]}"      # 90-99


def _below1000(n: int, final: bool) -> str:
    h, r = divmod(n, 100)
    parts = []
    if h:
        if h == 1:
            parts.append("CENT")
        else:
            parts.append(f"{_UNITS[h]} CENTS" if (r == 0 and final) else f"{_UNITS[h]} CENT")
    if r:
        parts.append(_below100(r, final))
    return " ".join(parts)


def to_words(n: int) -> str:
    n = int(n)
    if n == 0:
        return "ZERO"
    millions, rest = divmod(n, 1_000_000)
    thousands, units = divmod(rest, 1000)
    parts = []
    if millions:
        parts.append("UN MILLION" if millions == 1
                     else f"{_below1000(millions, False)} MILLIONS")
    if thousands:
        parts.append("MILLE" if thousands == 1 else f"{_below1000(thousands, False)} MILLE")
    if units:
        parts.append(_below1000(units, True))
    return " ".join(parts)


def amount_in_words(amount: int) -> str:
    return f"{to_words(amount)} DINARS (EN LETTRES)"


def amount_in_digits(amount: float) -> str:
    """280000 -> '280.000.00' (نفس تنسيق النموذج)."""
    whole = int(amount)
    cents = int(round((amount - whole) * 100))
    return f"{whole:,}".replace(",", ".") + f".{cents:02d}"
