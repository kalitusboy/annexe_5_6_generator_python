import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP = tempfile.mkdtemp()
os.environ["HR_DATA_DIR"] = TMP + "/data"
os.environ["HR_TEMPLATES_DIR"] = TMP + "/templates"

from tools.make_test_templates import build          # noqa: E402
Path(TMP + "/templates").mkdir()
build("05", Path(TMP + "/templates/Annexe_05_Officiel.pdf"))
build("06", Path(TMP + "/templates/Annexe_06_Officiel.pdf"))

from app.server import make_server                   # noqa: E402
from pypdf import PdfReader                          # noqa: E402
import io                                            # noqa: E402


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = make_server("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        shutil.rmtree(TMP, ignore_errors=True)

    def call(self, method, path, body=None, raw=False):
        req = urllib.request.Request(self.base + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                data = r.read()
                return data if raw else json.loads(data)
        except urllib.error.HTTPError as e:
            return {"_status": e.code, **json.loads(e.read())}

    def payload(self, **over):
        lk = self.call("GET", "/api/lookups")
        commune = lk["wilayas"][0]["dairas"][1]["communes"][0]["id"]
        ben = {"code": "10261531723003263", "nom_prenom": "HAMITI NASSIM /SAID", "adresse": "Ouled bahia",
               "commune_id": commune, "account_no": "10993124 19", "bank": "BADR",
               "date_decision": "2025-04-12", "building_type": "talia",
               "permis_no": "123/2025", "permis_date": "2025-05-01"}
        opt = {"tranche": "t2", "date_demande": "2026-05-27", "date_visite": "2026-05-20",
               "date_pv": "2026-05-21", "subdivisionnaire": "AMRANI AHMED",
               "observation1": "RAS", "observation2": "", "observation_comp": "Travaux conformes."}
        ben.update(over.get("ben", {})); opt.update(over.get("opt", {}))
        return {"beneficiary": ben, "options": opt, "annexes": over.get("annexes", ["05", "06"])}

    def test_full_flow(self):
        h = self.call("GET", "/api/health")
        self.assertTrue(h["05"]["exists"] and h["06"]["exists"])

        before = self.call("GET", "/api/stats")
        r = self.call("POST", "/api/documents/generate", self.payload())
        docs = r["documents"]
        self.assertEqual([d["annexe"] for d in docs], ["05", "06"])
        self.assertEqual(docs[0]["amount"], 280000)
        self.assertEqual(docs[0]["warnings"], [])

        pdf = self.call("GET", f"/api/documents/{docs[0]['id']}/pdf", raw=True)
        rd = PdfReader(io.BytesIO(pdf))
        self.assertEqual(len(rd.pages), 1)
        self.assertNotIn("/AcroForm", rd.trailer["/Root"])           # flatten
        self.assertFalse(rd.pages[0].get("/Annots"))
        txt = rd.pages[0].extract_text()
        for needle in ("HAMITI NASSIM /SAID", "280.000.00", "DEUX CENT QUATRE VINGT MILLE DINARS (EN LETTRES)",
                       "27/05/2026", "12/04/2025", "03263", "DEUX BASSINS"):
            self.assertIn(needle, txt, needle)

        # القيم المطبوعة بخط غامق (إعداد value_bold=1 افتراضياً)
        self.assertIn("Bold", " ".join(str(v.get_object().get("/BaseFont")) for v in rd.pages[0]["/Resources"]["/Font"].values()))

        merged = self.call("GET", f"/api/documents/merged?ids={docs[0]['id']},{docs[1]['id']}", raw=True)
        self.assertEqual(len(PdfReader(io.BytesIO(merged)).pages), 2)

        t06 = PdfReader(io.BytesIO(self.call("GET", f"/api/documents/{docs[1]['id']}/pdf", raw=True))).pages[0].extract_text()
        for needle in ("AMRANI AHMED", "123/2025", "ACHEVEMENT DE PLANCHER", "CHLEF", "TABLAT", "Travaux conformes."):
            self.assertIn(needle, t06, needle)

        st = self.call("GET", "/api/stats")
        self.assertEqual((st["beneficiaries"] - before["beneficiaries"], st["documents"] - before["documents"],
                          st["amount_requested"] - before["amount_requested"]), (1, 2, 280000))
        self.assertEqual(st["t2_requested"] - before["t2_requested"], 1)

        # بحث برقم القرار الكامل وبآخر 5 أرقام
        for code in ("10261531723003263", "03263"):
            self.assertEqual(len(self.call("GET", f"/api/beneficiaries/lookup?code={code}")["matches"]), 1)
        self.assertEqual(self.call("GET", "/api/beneficiaries?q=10261531723003263")["total"], 1)
        pend = self.call("GET", "/api/beneficiaries?pending=t1&q=10261531723003263")
        self.assertEqual(pend["total"], 1)   # لم يُطلب الشطر الأول بعد

        xl = self.call("GET", "/api/export.xlsx", raw=True)
        self.assertTrue(xl.startswith(b"PK"))

    def test_validation(self):
        r = self.call("POST", "/api/documents/generate", self.payload(ben={"code": "12"}))
        self.assertEqual(r["_status"], 400)
        r = self.call("POST", "/api/documents/generate", self.payload(ben={"nom_prenom": "حميتي نسيم"}))
        self.assertEqual(r["_status"], 400)
        self.assertIn("عربية", r["error"])

    def test_bank_override_and_preview(self):
        r = self.call("POST", "/api/documents/generate",
                      self.payload(ben={"code": "99999000000011111", "bank": "CCP"}, annexes=["05"]))
        pdf = self.call("GET", f"/api/documents/{r['documents'][0]['id']}/pdf", raw=True)
        self.assertIn("CCP", PdfReader(io.BytesIO(pdf)).pages[0].extract_text())
        p = self.call("POST", "/api/logic/preview", {"building_type": "ardhi", "tranche": "both"})
        self.assertEqual(p["logic"]["amount"], 700000)
        self.assertEqual(p["logic"]["rubrique1"], "ACHEVEMENT DE PLATE-FORME")


if __name__ == "__main__":
    unittest.main()
