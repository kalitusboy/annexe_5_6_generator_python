"""يستورد المستفيدين من قاعدة بيانات تطبيق Flutter القديم (habitat_rural_v2.db).

    python -m tools.import_flutter_db "C:\\path\\to\\habitat_rural_v2.db"
"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import db  # noqa: E402


def main(src: str):
    old = sqlite3.connect(src)
    old.row_factory = sqlite3.Row
    db.init_db()
    n = skipped = 0
    with db.session() as con:
        for r in old.execute("SELECT * FROM beneficiaires"):
            try:
                db.upsert_beneficiary(con, {
                    "code": r["code"], "nom_prenom": r["nomPrenom"], "adresse": r["adresse"],
                    "account_no": r["numeroCcp"], "date_decision": str(r["dateDecision"])[:10],
                    "bank": "BADR", "building_type": "talia"})
                n += 1
            except ValueError as e:
                skipped += 1
                print("تخطي:", r["code"], e)
    print(f"تم استيراد {n} مستفيداً، تخطي {skipped}.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
