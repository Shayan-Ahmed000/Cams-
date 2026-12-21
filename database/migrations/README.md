# CAMS database migrations

`database.sql` always describes the **latest** schema (for new installs). Existing databases are upgraded with the numbered
files in this folder, applied in order by `python scripts/migrate.py` (see `docs/DEPLOYMENT.md`).

* `NNN_name.sql` - plain SQL statements separated by `;` (no triggers / DELIMITER blocks), or
  `NNN_name.py` - a Python file with `def upgrade(cur):` for conditional / data-dependent changes.
* Every applied file is recorded in table `schema_migrations` with a checksum; an applied file that was edited later is reported.
* Take a backup first (`mysqldump -u USER -p DB > backup.sql`). `migrate.py up` refuses to run without `--i-have-a-backup`.
* Rule for contributors: change `database.sql` **and** the demo snapshot **and** add a migration. `tests/test_round7_db.py` fails when
  `database.sql` and the snapshot drift apart, or when `database.sql` has no matching migration baseline.

Baseline: a database created from the v4 `database.sql` already contains everything up to `001`; run `python scripts/migrate.py baseline`
once to record that (older databases run `up` instead - 001 is idempotent).
