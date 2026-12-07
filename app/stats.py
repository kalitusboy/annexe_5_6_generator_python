"""إحصائيات لوحة التحكم."""


def _rows(con, sql, args=()):
    return [dict(r) for r in con.execute(sql, args)]


def dashboard(con) -> dict:
    one = lambda sql, a=(): con.execute(sql, a).fetchone()[0]
    ben_total = one("SELECT COUNT(*) FROM beneficiaries")
    t1_done = one("""SELECT COUNT(*) FROM beneficiaries b WHERE EXISTS(
        SELECT 1 FROM documents d WHERE d.beneficiary_id=b.id AND d.annexe='05' AND d.tranche IN ('t1','both'))""")
    t2_done = one("""SELECT COUNT(*) FROM beneficiaries b WHERE EXISTS(
        SELECT 1 FROM documents d WHERE d.beneficiary_id=b.id AND d.annexe='05' AND d.tranche IN ('t2','both'))""")
    return {
        "beneficiaries": ben_total,
        "documents": one("SELECT COUNT(*) FROM documents"),
        "documents_05": one("SELECT COUNT(*) FROM documents WHERE annexe='05'"),
        "documents_06": one("SELECT COUNT(*) FROM documents WHERE annexe='06'"),
        # مبالغ طلبات الصرف (الملحق 05 فقط حتى لا يُحسب المبلغ مرتين)
        "amount_requested": one("SELECT COALESCE(SUM(amount),0) FROM documents WHERE annexe='05'"),
        "t1_requested": t1_done,
        "t2_requested": t2_done,
        # مستفيدون طُلب لهم الشطر الأول ولم يُطلب الثاني بعد
        "awaiting_t2": one("""SELECT COUNT(*) FROM beneficiaries b
            WHERE EXISTS(SELECT 1 FROM documents d WHERE d.beneficiary_id=b.id AND d.annexe='05' AND d.tranche IN ('t1','both'))
              AND NOT EXISTS(SELECT 1 FROM documents d WHERE d.beneficiary_id=b.id AND d.annexe='05' AND d.tranche IN ('t2','both'))"""),
        "without_documents": one("""SELECT COUNT(*) FROM beneficiaries b
            WHERE NOT EXISTS(SELECT 1 FROM documents d WHERE d.beneficiary_id=b.id)"""),
        "by_tranche": _rows(con, """SELECT tranche AS k, COUNT(*) AS n, COALESCE(SUM(amount),0) AS amount
            FROM documents WHERE annexe='05' GROUP BY tranche"""),
        "by_building": _rows(con, "SELECT building_type AS k, COUNT(*) AS n FROM beneficiaries GROUP BY building_type"),
        "by_bank": _rows(con, "SELECT bank AS k, COUNT(*) AS n FROM beneficiaries GROUP BY bank"),
        "by_commune": _rows(con, """SELECT COALESCE(c.name,'—') AS k, COUNT(*) AS n FROM beneficiaries b
            LEFT JOIN communes c ON c.id=b.commune_id GROUP BY k ORDER BY n DESC LIMIT 10"""),
        "by_month": _rows(con, """SELECT substr(created_at,1,7) AS k, COUNT(*) AS n,
            COALESCE(SUM(CASE WHEN annexe='05' THEN amount END),0) AS amount
            FROM documents GROUP BY k ORDER BY k DESC LIMIT 12"""),
        "by_subdivisionnaire": _rows(con, """SELECT subdivisionnaire AS k, COUNT(*) AS n FROM documents
            WHERE annexe='06' AND subdivisionnaire<>'' GROUP BY k ORDER BY n DESC"""),
    }
