"""refresh_tokens.family_id: one value per login session. Access tokens carry it as `sid`, so logout / password reset /
deactivation kill access tokens immediately (not only the refresh token). Idempotent."""


def upgrade(cur):
    cur.execute("SELECT COUNT(*) AS n FROM information_schema.columns WHERE table_schema = DATABASE() AND table_name = 'refresh_tokens' AND column_name = 'family_id'")
    msgs = []
    if not cur.fetchone()["n"]:
        cur.execute("ALTER TABLE refresh_tokens ADD COLUMN family_id CHAR(32) NULL AFTER token_hash")
        msgs.append("column added")
    cur.execute("UPDATE refresh_tokens SET family_id = REPLACE(UUID(), '-', '') WHERE family_id IS NULL")
    cur.execute("SELECT COUNT(*) AS n FROM information_schema.statistics WHERE table_schema = DATABASE() AND table_name = 'refresh_tokens' AND index_name = 'idx_refresh_family'")
    if not cur.fetchone()["n"]:
        cur.execute("ALTER TABLE refresh_tokens ADD INDEX idx_refresh_family (family_id)")
        msgs.append("index added")
    return ", ".join(msgs) or "already applied"
