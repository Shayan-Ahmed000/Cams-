"""payments.provider_ref must be UNIQUE (one provider transaction can never be applied twice). Idempotent."""


def upgrade(cur):
    cur.execute(
        "SELECT COUNT(*) AS n FROM information_schema.statistics WHERE table_schema = DATABASE() AND table_name = 'payments' "
        "AND column_name = 'provider_ref' AND non_unique = 0 AND index_name <> 'PRIMARY'"
    )
    if cur.fetchone()["n"]:
        return "already unique"
    cur.execute("UPDATE payments SET provider_ref = NULL WHERE provider_ref = ''")
    cur.execute("SELECT provider_ref, COUNT(*) AS n FROM payments WHERE provider_ref IS NOT NULL GROUP BY provider_ref HAVING n > 1")
    dup = cur.fetchall()
    if dup:
        raise RuntimeError(f"duplicate provider_ref values must be fixed manually first: {[d['provider_ref'] for d in dup][:5]}")
    cur.execute("ALTER TABLE payments ADD UNIQUE KEY uq_pay_provider_ref (provider_ref)")
    return "unique index added"
