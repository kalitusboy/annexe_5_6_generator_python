"""منطق الملحقين (منقول حرفياً من logic_service.dart ثم جُعل قابلاً للضبط).

العلاقات:
    نوع البناء (talia / ardhi)  ──►  عنوان الأشغال لكل شطر (rubrique)
    الشطر المطلوب (t1 / t2 / both) ──►  المبلغ + علامات X + النسب
    الإعانة الكلية × (60% / 40%)    ──►  مبلغ الشطر
"""
from dataclasses import dataclass, asdict

from .french import amount_in_digits, amount_in_words

BUILDING_TYPES = {"talia": "Talia (تعلية)", "ardhi": "Ardhi (بناء أرضي)"}
TRANCHES = {"t1": "الشطر الأول", "t2": "الشطر الثاني", "both": "الشطران معاً"}
BANKS = ["BADR", "CCP", "MISE A DISPOSITION"]

# عناوين الأشغال: (بناء) -> (الشطر 1, الشطر 2)  — كما في الكود الأصلي
RUBRIQUES = {
    "talia": ("ACHEVEMENT DES POTEAUX", "ACHEVEMENT DE PLANCHER"),
    "ardhi": ("ACHEVEMENT DE PLATE-FORME", "ACHEVEMENT DES POTEAUX"),
}

DEFAULT_SETTINGS = {
    "aid_total_talia": "700000",   # ⚠️ راجع القيمة الرسمية لإعانة التعلية
    "aid_total_ardhi": "700000",
    "pct_t1": "60",
    "pct_t2": "40",
    "value_bold": "1",      # 1 = القيم المطبوعة بخط غامق
}


@dataclass
class AnnexeLogic:
    amount: int = 0
    amount_num: str = ""
    amount_txt: str = ""
    pct1_num: str = "100 %"
    pct1_txt: str = "CENT POUR CENT"
    pct2_num: str = "100 %"
    pct2_txt: str = "CENT POUR CENT"
    rubrique1: str = ""
    rubrique2: str = ""
    is_t1: bool = True
    is_t2: bool = True

    def to_dict(self):
        return asdict(self)


def compute(total: int, pct_t1: int, pct_t2: int, tranche: str, building: str) -> AnnexeLogic:
    if tranche not in TRANCHES:
        raise ValueError(f"tranche invalide: {tranche}")
    if building not in BUILDING_TYPES:
        raise ValueError(f"building invalide: {building}")
    amt1 = round(total * pct_t1 / 100)
    amt2 = round(total * pct_t2 / 100)
    lg = AnnexeLogic()

    if tranche == "t1":
        amount = amt1
        lg.pct2_num, lg.pct2_txt = "0 %", "ZERO POUR CENT"
    elif tranche == "t2":
        amount = amt2
    else:
        amount = total

    lg.amount = amount
    lg.amount_num = amount_in_digits(amount)
    lg.amount_txt = amount_in_words(amount)
    lg.rubrique1, lg.rubrique2 = RUBRIQUES[building]
    lg.is_t1 = tranche != "t2"
    lg.is_t2 = tranche != "t1"
    return lg


def pieces_jointes(tranche: str) -> list[str]:
    """الوثائق المطلوبة حسب الشطر (مذكورة في أسفل الملحق 05)."""
    p = []
    if tranche in ("t1", "both"):
        p += ["PV constat d'avancement des travaux", "Copie du permis de construire"]
    if tranche in ("t2", "both"):
        p += ["PV constat d'avancement des travaux (2ème tranche)"]
    return p
