"""إعدادات المشروع (المسارات + الخط)."""
import os
import sys
from pathlib import Path

# عند التشغيل كـ exe (PyInstaller) تكون الملفات المرفقة في sys._MEIPASS
if getattr(sys, "frozen", False):
    BUNDLE_DIR = Path(sys._MEIPASS)                 # ملفات للقراءة فقط (static, assets)
    USER_DIR = Path(sys.executable).resolve().parent  # بيانات المستخدم بجانب الـ exe
else:
    BUNDLE_DIR = Path(__file__).resolve().parent.parent
    USER_DIR = BUNDLE_DIR

STATIC_DIR = BUNDLE_DIR / "app" / "static"
ASSETS_DIR = BUNDLE_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
FIELDS_JSON = {"05": ASSETS_DIR / "data" / "Annexe_05_fields.json",
               "06": ASSETS_DIR / "data" / "Annexe_06_fields.json"}

# قوالب PDF الرسمية: يضعها المستخدم هنا (بجانب البرنامج حتى يسهل استبدالها)
TEMPLATES_DIR = Path(os.environ.get("HR_TEMPLATES_DIR", USER_DIR / "templates"))
TEMPLATES = {"05": TEMPLATES_DIR / "Annexe_05_Officiel.pdf",
             "06": TEMPLATES_DIR / "Annexe_06_Officiel.pdf"}

DATA_DIR = Path(os.environ.get("HR_DATA_DIR", USER_DIR / "data"))
DB_PATH = DATA_DIR / "habitat_rural.db"
PDF_DIR = DATA_DIR / "pdfs"

# خط القيم المكتوبة فوق النموذج. غيّره هنا فقط ليتغير في كل الملاحق.
VALUE_FONT_REGULAR = FONTS_DIR / "times.ttf"
# الغامق: إن وضعت timesbd.ttf (Times New Roman Bold من C:\Windows\Fonts) في assets/fonts يُستعمل،
# وإلا يُستعمل Liberation Serif Bold المطابق له في المقاسات.
_bold_candidates = [FONTS_DIR / "timesbd.ttf", FONTS_DIR / "LiberationSerif-Bold.ttf"]
VALUE_FONT_BOLD = next((f for f in _bold_candidates if f.exists()), _bold_candidates[-1])

HOST = os.environ.get("HR_HOST", "127.0.0.1")
PORT = int(os.environ.get("HR_PORT", "8765"))

for d in (DATA_DIR, PDF_DIR):
    d.mkdir(parents=True, exist_ok=True)
