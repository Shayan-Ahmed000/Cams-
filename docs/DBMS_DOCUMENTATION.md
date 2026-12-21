# CAMS Database Management System Documentation
## Shayan Cricket Academy – Karachi Multi-Branch

**Database:** `cams_shayan`  
**Engine:** MySQL 8.0+ (InnoDB)  
**Normalization Level:** Third Normal Form (3NF)  
**Character Set:** utf8mb4 / utf8mb4_unicode_ci

---

## 1. Entity-Relationship Diagram (Mermaid)

```mermaid
erDiagram
    ACADEMIES ||--o{ BRANCHES : "has"
    BRANCHES ||--o{ USERS : "employs/hosts"
    BRANCHES ||--o{ PLAYERS : "registers"
    BRANCHES ||--o{ TEAMS : "owns"
    BRANCHES ||--o{ GROUNDS : "contains"
    BRANCHES ||--o{ TRAINING_SESSIONS : "schedules"
    BRANCHES ||--o{ TRIAL_APPLICATIONS : "receives"
    BRANCHES ||--o{ FEE_STRUCTURES : "defines"
    BRANCHES ||--o{ INVENTORY_ITEMS : "stocks"

    USERS ||--o| PARENTS : "is"
    USERS ||--o| COACHES : "is"
    USERS ||--o| PLAYERS : "is"
    USERS ||--o{ AUDIT_LOGS : "performs"
    USERS ||--o{ NOTIFICATIONS : "receives"
    USERS ||--o{ REFRESH_TOKENS : "owns"
    USERS ||--o{ PASSWORD_RESET_TOKENS : "requests"

    PARENTS ||--o{ PARENT_PLAYER_LINKS : "links"
    PLAYERS ||--o{ PARENT_PLAYER_LINKS : "linked_to"
    PLAYERS ||--o{ TEAM_ROSTERS : "member_of"
    PLAYERS ||--o{ ATTENDANCE : "marked_in"
    PLAYERS ||--o{ PLAYER_FEES : "owes"
    PLAYERS ||--o{ PAYMENTS : "makes"
    PLAYERS ||--o{ DELIVERIES : "participates"

    COACHES ||--o{ TEAMS : "coaches"
    COACHES ||--o{ TRAINING_SESSIONS : "conducts"

    AGE_GROUPS ||--o{ TEAMS : "classifies"
    TEAMS ||--o{ TEAM_ROSTERS : "has"
    TEAMS ||--o{ MATCHES : "plays"

    GROUNDS ||--o{ GROUND_BOOKINGS : "booked_as"
    GROUNDS ||--o{ TRAINING_SESSIONS : "used_for"
    GROUNDS ||--o{ MATCHES : "hosts"

    TRAINING_SESSIONS ||--o{ ATTENDANCE : "records"
    ATTENDANCE ||--o{ ATTENDANCE_AUDIT : "audited_by"

    TOURNAMENTS ||--o{ MATCHES : "contains"
    MATCHES ||--o{ INNINGS : "has"
    INNINGS ||--o{ DELIVERIES : "records"
    MATCHES ||--o{ SCORING_UNDO_LOG : "supports"

    FEE_STRUCTURES ||--o{ PLAYER_FEES : "applied_as"
    PLAYER_FEES ||--o{ PAYMENTS : "settled_by"
    PAYMENTS ||--o{ REFUNDS : "may_have"
    PAYMENTS ||--o{ EQUIPMENT_ORDERS : "pays_for"

    INVENTORY_ITEMS ||--o{ ORDER_ITEMS : "ordered_as"
    EQUIPMENT_ORDERS ||--o{ ORDER_ITEMS : "contains"
```

### Relationship Summary

| Relationship | Type | Description |
|---|---|---|
| Academy → Branches | 1:N | One academy owns multiple Karachi branches |
| Branch → Users (Managers/Coaches) | 1:N | Branch isolation enforced via `branch_id` |
| User → Player / Parent / Coach | 1:1 | Role-specific profile tables |
| Parent ↔ Player | M:N | Via `parent_player_links` |
| Team ↔ Player | M:N | Via `team_rosters` (historical) |
| Session → Attendance | 1:N | Unique constraint prevents double marking |
| Match → Innings → Deliveries | 1:N:N | Ball-by-ball scoring hierarchy |
| PlayerFee → Payments | 1:N | Supports partial payments |

---

## 2. Functional Dependencies

### Core Entities

**users**  
`user_id → email, password_hash, full_name, phone, role, branch_id, ...`

**players**  
`player_id → user_id, branch_id, date_of_birth, batting_style, player_role, ...`  
`user_id → player_id` (1:1)

**branches**  
`branch_id → academy_id, name, code, address, phone, manager_user_id, ...`

**teams**  
`team_id → branch_id, age_group_id, name, coach_id, ...`

**deliveries**  
`delivery_id → innings_id, over_number, ball_number, bowler_id, striker_id, runs_off_bat, extras_type, is_wicket, ...`

**player_fees**  
`player_fee_id → player_id, fee_structure_id, due_date, amount_due, amount_paid, status`

**payments**  
`payment_id → player_fee_id, player_id, amount, payment_method, payment_status, transaction_ref`

### Key Multi-Attribute Dependencies

- `(session_id, player_id) → attendance_id, status` (enforced UNIQUE)
- `(ground_id, booking_date, start_time, end_time)` overlap checked transactionally
- `(team_id, player_id, left_date)` unique active roster entry

---

## 3. Normalization Proof (1NF → 2NF → 3NF)

### Starting Point (Unnormalized Example)

A hypothetical single table “PlayerSessionFee” might contain:

```
player_name | phone | dob | branch_name | branch_area | session_date | session_title | fee_amount | fee_month | parent_name | parent_phone
```

This violates 1NF (repeating groups possible), 2NF (partial dependencies), and 3NF (transitive dependencies).

### Step 1 – First Normal Form (1NF)

- Atomic values only (no multi-valued attributes).
- Primary key identified for every table.
- All attributes are single-valued.

**Result:** Separate atomic tables already designed (users, players, branches, etc.). No repeating groups or arrays stored as columns.

### Step 2 – Second Normal Form (2NF)

- Full functional dependency on the entire primary key.
- No partial dependency of non-key attributes on part of a composite key.

**Example – team_rosters**  
Composite candidate key conceptually `(team_id, player_id)`.  
All non-key attributes (`joined_date`, `jersey_number`, `is_captain`) depend on the full combination, not on `team_id` or `player_id` alone.  
`left_date` allows historical records without violating uniqueness of active membership.

**Example – attendance**  
`UNIQUE(session_id, player_id)` ensures each pair is unique; status depends on the full pair.

### Step 3 – Third Normal Form (3NF)

- No transitive dependencies (non-key → non-key).

**Example – players**  
`player_id → branch_id`  
`branch_id → branch_name, area`  
→ Branch details live in `branches` table, not duplicated in `players`.

**Example – player_fees**  
`player_fee_id → fee_structure_id`  
`fee_structure_id → amount, fee_type, name`  
→ Amount and type stored in `fee_structures`; only the applied amount_due is recorded on the fee instance (allows future fee changes without rewriting history).

**Example – deliveries**  
Bowler name, team name etc. are obtained via joins to `players` and `teams`, never stored on the delivery row.

**Conclusion:** The schema is free of partial and transitive dependencies and satisfies 3NF.

---

## 4. Data Dictionary (Selected Core Tables)

### academies
| Column | Type | Constraints | Description |
|---|---|---|---|
| academy_id | INT UNSIGNED | PK, AI | Surrogate key |
| name | VARCHAR(150) | NOT NULL | Display name |
| primary_phone | VARCHAR(15) | CHECK ^03[0-9]{9}$ | Pakistani mobile |

### branches
| Column | Type | Constraints | Description |
|---|---|---|---|
| branch_id | INT UNSIGNED | PK, AI | Surrogate key |
| academy_id | INT UNSIGNED | FK → academies | Parent academy |
| code | VARCHAR(20) | UNIQUE | Short code (GUL, DHA, NNZ) |
| manager_user_id | INT UNSIGNED | FK → users | Assigned branch manager |
| phone | VARCHAR(15) | CHECK phone pattern | Contact number |

### users
| Column | Type | Constraints | Description |
|---|---|---|---|
| user_id | INT UNSIGNED | PK, AI | Surrogate key |
| email | VARCHAR(150) | UNIQUE, NOT NULL | Login identifier |
| password_hash | VARCHAR(255) | NULL allowed | bcrypt/argon2 (NULL for Google-only) |
| role | ENUM | NOT NULL | OWNER / BRANCH_MANAGER / COACH / ACCOUNTANT / PLAYER / PARENT |
| branch_id | INT UNSIGNED | FK, NULL for OWNER | Branch isolation key |
| google_sub | VARCHAR(100) | UNIQUE | Google subject ID |
| failed_login_count | TINYINT | DEFAULT 0 | Rate-limit support |
| locked_until | DATETIME | NULL | Temporary lockout |

### players
| Column | Type | Constraints | Description |
|---|---|---|---|
| player_id | INT UNSIGNED | PK, AI | Surrogate key |
| user_id | INT UNSIGNED | FK, UNIQUE | Linked user account |
| branch_id | INT UNSIGNED | FK, NOT NULL | Home branch |
| date_of_birth | DATE | CHECK ≤ CURDATE() | Age calculation source |
| player_role | ENUM | | BATSMAN / BOWLER / ALL_ROUNDER / WICKET_KEEPER |
| status | ENUM | DEFAULT ACTIVE | ACTIVE / INACTIVE / SUSPENDED / GRADUATED / TRANSFERRED |

### attendance
| Column | Type | Constraints | Description |
|---|---|---|---|
| attendance_id | INT UNSIGNED | PK, AI | Surrogate key |
| session_id | INT UNSIGNED | FK | Training session |
| player_id | INT UNSIGNED | FK | Player |
| status | ENUM | NOT NULL | PRESENT / ABSENT / LATE / LEAVE |
| — | — | UNIQUE(session_id, player_id) | Prevents double marking |

### ground_bookings
| Column | Type | Constraints | Description |
|---|---|---|---|
| booking_id | INT UNSIGNED | PK, AI | Surrogate key |
| ground_id | INT UNSIGNED | FK | Booked facility |
| booking_date | DATE | NOT NULL | Date of booking |
| start_time / end_time | TIME | CHECK start < end | Slot boundaries |
| status | ENUM | | PENDING / CONFIRMED / CANCELLED / COMPLETED |

*Overlap prevention is enforced in application transactions, not by a simple unique constraint (time ranges).*

### deliveries
| Column | Type | Constraints | Description |
|---|---|---|---|
| delivery_id | BIGINT UNSIGNED | PK, AI | Ball-by-ball record |
| innings_id | INT UNSIGNED | FK | Parent innings |
| over_number / ball_number | TINYINT | | Position in innings |
| runs_off_bat | TINYINT | DEFAULT 0 | Runs scored from bat |
| extras_type | ENUM | | NONE / WIDE / NO_BALL / BYE / LEG_BYE / PENALTY |
| is_wicket | BOOLEAN | | Wicket flag |
| wicket_type | ENUM | NULL | Dismissal method |
| is_legal_ball | BOOLEAN | DEFAULT TRUE | False for wide/no-ball |

### payments
| Column | Type | Constraints | Description |
|---|---|---|---|
| payment_id | INT UNSIGNED | PK, AI | Surrogate key |
| payment_method | ENUM | | CASH / EASYPAISA / JAZZCASH / BANK_TRANSFER / COD |
| payment_status | ENUM | | PENDING / PAID / FAILED / REFUNDED / CANCELLED |
| transaction_ref | VARCHAR(100) | UNIQUE | Internal idempotency key |
| provider_ref | VARCHAR(150) | UNIQUE (NULL allowed) | Easypaisa / JazzCash transaction id; unique so one provider payment can never be applied twice |
| confirmed_by | INT UNSIGNED | FK | Accountant who confirmed cash |

---

## 5. Important Design Decisions

1. **Branch Isolation** – Almost every operational table carries `branch_id`. Backend middleware validates that a `BRANCH_MANAGER` can only access rows matching their JWT `branch_id`.

2. **Soft Historical Data** – `team_rosters.left_date` and player `status` preserve history instead of hard deletes.

3. **Cash Workflow** – Payments start as `PENDING`; only an Accountant confirmation moves them to `PAID` and generates a receipt.

4. **COD Separation** – `equipment_orders` tracks `order_status` independently of `payment_status`. Stock is deducted only on confirmed delivery + cash collection.

5. **Scoring Integrity** – Deliveries are append-only; the undo feature uses a stack + `scoring_undo_log` with full JSON snapshot for auditability.

6. **Phone & DOB Constraints** – Database-level CHECK constraints reinforce application validation (`^03[0-9]{9}$` and `date_of_birth <= CURDATE()`).

---

## 6. Indexes & Performance Notes

- Composite indexes on `(ground_id, booking_date)`, `(branch_id, session_date)`, `(user_id, is_read)` support the most frequent queries.
- `EXPLAIN` analysis should be run on leaderboard and points-table queries after realistic data volumes.
- All foreign keys use `ON UPDATE CASCADE` and carefully chosen `ON DELETE` actions (RESTRICT for critical relationships, CASCADE for pure dependent logs).

---

**Document Version:** 1.0 (Phase 1)  
**Author:** CAMS Database Architect  
**Last Updated:** December 2025

## Appendix: email_verification_codes
Stores the one-time 6-digit codes used to verify an e-mail address (only a SHA-256 hash of the code is kept, never the code itself).
Columns: `verification_id` (PK), `user_id` (FK -> users, ON DELETE CASCADE), `code_hash` CHAR(64), `expires_at`, `attempts` (locked after 5 wrong tries),
`is_used`, `created_at`; indexes on `user_id` and `expires_at`. It is defined in `database.sql` and in the demo snapshot, and is also created with
`CREATE TABLE IF NOT EXISTS` when the API starts, so databases created from older dumps keep working.


## 7. Migrations / upgrading (no Alembic)

There is **no migration pipeline** (no Alembic / Flyway). The schema lives in `database/database.sql`; `database/cams_shayan_demo_snapshot.sql` is the same schema plus demo data.
- `database.sql` begins with `DROP DATABASE IF EXISTS cams_shayan` - **take a `mysqldump` first** if the database holds data.
- **Fresh install:** import `database.sql` (empty) and create an Owner with `backend/scripts/create_owner.py`; or import the demo snapshot for local demos only.
- **Upgrade an existing database:** (1) `mysqldump -u root -p cams_shayan > backup.sql`; (2) restore the backup into a scratch database and apply the needed `ALTER TABLE`
  there; (3) run the test-suite against a copy; (4) apply to production. The API itself only performs two additive, idempotent start-up repairs:
  `CREATE TABLE IF NOT EXISTS email_verification_codes` and adding the UNIQUE index `uq_pay_provider_ref` on `payments.provider_ref` when it is missing and no duplicate values exist.
- Schema facts checked in tests: 35 base tables, 8 triggers, UNIQUE `payments.provider_ref` (many NULLs allowed for cash payments), UNIQUE `payments.transaction_ref`.

### 7.1 Tooling (v5)
`python scripts/schema_check.py` verifies a database (tables from `database.sql`, 8 triggers, UNIQUE `provider_ref`, FKs); `--parity` proves `database.sql` and the demo snapshot are identical (columns, indexes, FKs, triggers, CHECKs).
`python scripts/migrate.py status|baseline|up --i-have-a-backup` applies numbered files from `database/migrations/` and records them in `schema_migrations` (the only table that is not part of the 35 core tables). `refresh_tokens.family_id` (CHAR(32), indexed) is the session id (migration 002); `migrate.py up --dry-run` and the destructive-statement guard protect upgrades; `scripts/reconcile_payments.py` checks payments/refunds/fees/orders for drift. Concurrency rules used by the services:
payment, fee, order, match and team rows are locked with `SELECT ... FOR UPDATE` before dependent checks; state changes use compare-and-set `UPDATE ... WHERE status = ...` and a lost race returns HTTP 409.
