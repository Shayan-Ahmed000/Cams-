-- ============================================================================
-- CRICKET ACADEMY MANAGEMENT SYSTEM (CAMS)
-- Shayan Cricket Academy - Karachi Multi-Branch
-- MySQL 8.0+ Compatible | Fully 3NF Normalized
-- ============================================================================

-- ############################################################################
-- #  WARNING - DESTRUCTIVE SCRIPT                                            #
-- #  The next statements DROP the whole `cams_shayan` database and rebuild   #
-- #  it. BACK UP FIRST if it contains data you want to keep:                 #
-- #      mysqldump -u root -p cams_shayan > cams_backup_$(date +%F).sql      #
-- #  This file creates the empty schema only (35 tables, 8 triggers).        #
-- #  There is no migration tool (Alembic) in this project: to upgrade an     #
-- #  existing database export it, re-import database.sql, then load the data #
-- #  back (see RUN_INSTRUCTIONS.md, "Upgrading").                            #
-- #  Do NOT put the demo data / `Password@123` accounts on a public server.  #
-- ############################################################################

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;
SET SQL_MODE = 'STRICT_TRANS_TABLES,NO_ENGINE_SUBSTITUTION';

-- Drop existing database if re-importing
DROP DATABASE IF EXISTS cams_shayan;
CREATE DATABASE cams_shayan CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE cams_shayan;

-- ============================================================================
-- 1. CORE ACADEMY & BRANCHES
-- ============================================================================

CREATE TABLE academies (
    academy_id          INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name                VARCHAR(150) NOT NULL,
    legal_name          VARCHAR(200),
    registration_no     VARCHAR(50) UNIQUE,
    logo_url            VARCHAR(500),
    primary_email       VARCHAR(150) NOT NULL,
    primary_phone       VARCHAR(15) NOT NULL,
    website             VARCHAR(200),
    established_year    YEAR,
    description         TEXT,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT chk_academy_phone CHECK (primary_phone REGEXP '^03[0-9]{9}$')
) ENGINE=InnoDB;

CREATE TABLE branches (
    branch_id           INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    academy_id          INT UNSIGNED NOT NULL,
    name                VARCHAR(100) NOT NULL,
    code                VARCHAR(20) NOT NULL UNIQUE,          -- e.g. GUL, DHA, NNZ
    address_line1       VARCHAR(200) NOT NULL,
    address_line2       VARCHAR(200),
    area                VARCHAR(100) NOT NULL,                 -- Gulshan-e-Iqbal, DHA Phase 6, North Nazimabad
    city                VARCHAR(50) NOT NULL DEFAULT 'Karachi',
    postal_code         VARCHAR(10),
    phone               VARCHAR(15) NOT NULL,
    email               VARCHAR(150),
    manager_user_id     INT UNSIGNED NULL,                    -- FK added later after users table
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    capacity_players    INT UNSIGNED DEFAULT 200,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_branch_academy FOREIGN KEY (academy_id) REFERENCES academies(academy_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_branch_phone CHECK (phone REGEXP '^03[0-9]{9}$'),
    INDEX idx_branch_academy (academy_id),
    INDEX idx_branch_active (is_active)
) ENGINE=InnoDB;

-- ============================================================================
-- 2. USERS, AUTHENTICATION & RBAC
-- ============================================================================

CREATE TABLE users (
    user_id             INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    email               VARCHAR(150) NOT NULL UNIQUE,
    password_hash       VARCHAR(255) NULL,                    -- NULL for Google-only accounts
    full_name           VARCHAR(120) NOT NULL,
    phone               VARCHAR(15),
    role                ENUM('OWNER','BRANCH_MANAGER','COACH','ACCOUNTANT','PLAYER','PARENT') NOT NULL,
    branch_id           INT UNSIGNED NULL,                    -- NULL for OWNER (all branches)
    google_sub          VARCHAR(100) UNIQUE,                  -- Google subject identifier
    is_email_verified   BOOLEAN NOT NULL DEFAULT FALSE,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    failed_login_count  TINYINT UNSIGNED NOT NULL DEFAULT 0,
    locked_until        DATETIME NULL,
    last_login_at       DATETIME NULL,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_user_branch FOREIGN KEY (branch_id) REFERENCES branches(branch_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT chk_user_phone CHECK (phone IS NULL OR phone REGEXP '^03[0-9]{9}$'),
    INDEX idx_user_role (role),
    INDEX idx_user_branch (branch_id),
    INDEX idx_user_active (is_active)
) ENGINE=InnoDB;

-- Add manager FK after users exist
ALTER TABLE branches
    ADD CONSTRAINT fk_branch_manager
    FOREIGN KEY (manager_user_id) REFERENCES users(user_id)
    ON DELETE SET NULL ON UPDATE CASCADE;

CREATE TABLE password_reset_tokens (
    token_id            INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id             INT UNSIGNED NOT NULL,
    token_hash          CHAR(64) NOT NULL,                    -- SHA-256 hex
    expires_at          DATETIME NOT NULL,
    is_used             BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_reset_user FOREIGN KEY (user_id) REFERENCES users(user_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    INDEX idx_reset_token (token_hash),
    INDEX idx_reset_expires (expires_at)
) ENGINE=InnoDB;

CREATE TABLE refresh_tokens (
    token_id            INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id             INT UNSIGNED NOT NULL,
    token_hash          CHAR(64) NOT NULL,
    family_id           CHAR(32) NULL,          -- one login session; access tokens carry it as `sid`
    expires_at          DATETIME NOT NULL,
    revoked_at          DATETIME NULL,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_refresh_user FOREIGN KEY (user_id) REFERENCES users(user_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    INDEX idx_refresh_hash (token_hash),
    INDEX idx_refresh_user (user_id),
    INDEX idx_refresh_family (family_id)
) ENGINE=InnoDB;

CREATE TABLE audit_logs (
    log_id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id             INT UNSIGNED NULL,
    action              VARCHAR(100) NOT NULL,                -- e.g. 'PLAYER_CREATED', 'FEE_REFUNDED'
    entity_type         VARCHAR(50),
    entity_id           INT UNSIGNED,
    branch_id           INT UNSIGNED NULL,
    old_values          JSON,
    new_values          JSON,
    ip_address          VARCHAR(45),
    user_agent          VARCHAR(300),
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_audit_user FOREIGN KEY (user_id) REFERENCES users(user_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    INDEX idx_audit_user (user_id),
    INDEX idx_audit_action (action),
    INDEX idx_audit_created (created_at)
) ENGINE=InnoDB;

-- ============================================================================
-- 3. PLAYERS, PARENTS & STAFF PROFILES
-- ============================================================================

CREATE TABLE parents (
    parent_id           INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id             INT UNSIGNED NOT NULL UNIQUE,
    emergency_contact   VARCHAR(15),
    relationship_notes  VARCHAR(200),
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_parent_user FOREIGN KEY (user_id) REFERENCES users(user_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT chk_parent_emergency CHECK (emergency_contact IS NULL OR emergency_contact REGEXP '^03[0-9]{9}$')
) ENGINE=InnoDB;

CREATE TABLE coaches (
    coach_id            INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id             INT UNSIGNED NOT NULL UNIQUE,
    specialization      VARCHAR(100),                         -- Batting, Bowling, Fielding, Fitness
    experience_years    TINYINT UNSIGNED DEFAULT 0,
    certifications      TEXT,
    bio                 TEXT,
    is_head_coach       BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_coach_user FOREIGN KEY (user_id) REFERENCES users(user_id)
        ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB;

CREATE TABLE players (
    player_id           INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id             INT UNSIGNED NOT NULL UNIQUE,
    branch_id           INT UNSIGNED NOT NULL,
    date_of_birth       DATE NOT NULL,
    gender              ENUM('MALE','FEMALE','OTHER') NOT NULL DEFAULT 'MALE',
    blood_group         VARCHAR(5),
    batting_style       ENUM('RIGHT_HAND','LEFT_HAND') DEFAULT 'RIGHT_HAND',
    bowling_style       VARCHAR(50),                          -- Right-arm fast, Left-arm spinner etc.
    player_role         ENUM('BATSMAN','BOWLER','ALL_ROUNDER','WICKET_KEEPER') DEFAULT 'BATSMAN',
    jersey_number       SMALLINT UNSIGNED,
    height_cm           SMALLINT UNSIGNED,
    weight_kg           DECIMAL(5,2),
    fitness_notes       TEXT,
    medical_notes       TEXT,
    admission_date      DATE NOT NULL,
    status              ENUM('ACTIVE','INACTIVE','SUSPENDED','GRADUATED','TRANSFERRED') NOT NULL DEFAULT 'ACTIVE',
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_player_user FOREIGN KEY (user_id) REFERENCES users(user_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_player_branch FOREIGN KEY (branch_id) REFERENCES branches(branch_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    INDEX idx_player_branch (branch_id),
    INDEX idx_player_status (status),
    INDEX idx_player_dob (date_of_birth)
) ENGINE=InnoDB;

CREATE TABLE parent_player_links (
    link_id             INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    parent_id           INT UNSIGNED NOT NULL,
    player_id           INT UNSIGNED NOT NULL,
    relationship        ENUM('FATHER','MOTHER','GUARDIAN','OTHER') NOT NULL DEFAULT 'FATHER',
    is_primary          BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_ppl_parent FOREIGN KEY (parent_id) REFERENCES parents(parent_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_ppl_player FOREIGN KEY (player_id) REFERENCES players(player_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    UNIQUE KEY uq_parent_player (parent_id, player_id)
) ENGINE=InnoDB;

CREATE TABLE player_transfers (
    transfer_id         INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    player_id           INT UNSIGNED NOT NULL,
    from_branch_id      INT UNSIGNED NOT NULL,
    to_branch_id        INT UNSIGNED NOT NULL,
    requested_by        INT UNSIGNED NOT NULL,
    approved_by         INT UNSIGNED NULL,
    reason              TEXT,
    status              ENUM('PENDING','APPROVED','REJECTED','CANCELLED') NOT NULL DEFAULT 'PENDING',
    transfer_date       DATE NULL,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_transfer_player FOREIGN KEY (player_id) REFERENCES players(player_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_transfer_from FOREIGN KEY (from_branch_id) REFERENCES branches(branch_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_transfer_to FOREIGN KEY (to_branch_id) REFERENCES branches(branch_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_transfer_requester FOREIGN KEY (requested_by) REFERENCES users(user_id)
        ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB;

-- ============================================================================
-- 4. TEAMS & AGE GROUPS
-- ============================================================================

CREATE TABLE age_groups (
    age_group_id        INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name                VARCHAR(50) NOT NULL UNIQUE,          -- Under-13, Under-16, Under-19, Senior
    min_age             TINYINT UNSIGNED NOT NULL,
    max_age             TINYINT UNSIGNED NOT NULL,
    description         VARCHAR(200),
    CONSTRAINT chk_age_range CHECK (min_age <= max_age)
) ENGINE=InnoDB;

CREATE TABLE teams (
    team_id             INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    branch_id           INT UNSIGNED NOT NULL,
    age_group_id        INT UNSIGNED NOT NULL,
    name                VARCHAR(100) NOT NULL,
    short_name          VARCHAR(20),
    coach_id            INT UNSIGNED NULL,
    max_players         TINYINT UNSIGNED DEFAULT 16,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_team_branch FOREIGN KEY (branch_id) REFERENCES branches(branch_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_team_age_group FOREIGN KEY (age_group_id) REFERENCES age_groups(age_group_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_team_coach FOREIGN KEY (coach_id) REFERENCES coaches(coach_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    UNIQUE KEY uq_team_branch_name (branch_id, name),
    INDEX idx_team_branch (branch_id)
) ENGINE=InnoDB;

CREATE TABLE team_rosters (
    roster_id           INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    team_id             INT UNSIGNED NOT NULL,
    player_id           INT UNSIGNED NOT NULL,
    joined_date         DATE NOT NULL,
    left_date           DATE NULL,
    jersey_number       SMALLINT UNSIGNED,
    is_captain          BOOLEAN NOT NULL DEFAULT FALSE,
    is_vice_captain     BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT fk_roster_team FOREIGN KEY (team_id) REFERENCES teams(team_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_roster_player FOREIGN KEY (player_id) REFERENCES players(player_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    UNIQUE KEY uq_active_roster (team_id, player_id, left_date)
) ENGINE=InnoDB;

-- ============================================================================
-- 5. GROUNDS, FACILITIES & BOOKINGS
-- ============================================================================

CREATE TABLE grounds (
    ground_id           INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    branch_id           INT UNSIGNED NOT NULL,
    name                VARCHAR(100) NOT NULL,
    ground_type         ENUM('MAIN_GROUND','NET_PRACTICE','INDOOR','TURF_PITCH') NOT NULL,
    surface             ENUM('GRASS','ASTRO_TURF','CEMENT','MATTING') DEFAULT 'GRASS',
    capacity            SMALLINT UNSIGNED,
    has_floodlights     BOOLEAN NOT NULL DEFAULT FALSE,
    is_bookable         BOOLEAN NOT NULL DEFAULT TRUE,
    hourly_rate         DECIMAL(10,2) DEFAULT 0.00,
    description         TEXT,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_ground_branch FOREIGN KEY (branch_id) REFERENCES branches(branch_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    UNIQUE KEY uq_ground_branch_name (branch_id, name),
    INDEX idx_ground_branch (branch_id)
) ENGINE=InnoDB;

CREATE TABLE ground_bookings (
    booking_id          INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    ground_id           INT UNSIGNED NOT NULL,
    branch_id           INT UNSIGNED NOT NULL,
    booked_by           INT UNSIGNED NOT NULL,                -- user_id
    booking_date        DATE NOT NULL,
    start_time          TIME NOT NULL,
    end_time            TIME NOT NULL,
    purpose             ENUM('TRAINING','MATCH','TRIAL','RENTAL','MAINTENANCE') NOT NULL,
    status              ENUM('PENDING','CONFIRMED','CANCELLED','COMPLETED') NOT NULL DEFAULT 'PENDING',
    notes               TEXT,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_booking_ground FOREIGN KEY (ground_id) REFERENCES grounds(ground_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_booking_branch FOREIGN KEY (branch_id) REFERENCES branches(branch_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_booking_user FOREIGN KEY (booked_by) REFERENCES users(user_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_booking_times CHECK (start_time < end_time),
    INDEX idx_booking_ground_date (ground_id, booking_date),
    INDEX idx_booking_status (status)
) ENGINE=InnoDB;

-- ============================================================================
-- 6. TRAINING SESSIONS & ATTENDANCE
-- ============================================================================

CREATE TABLE training_sessions (
    session_id          INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    branch_id           INT UNSIGNED NOT NULL,
    team_id             INT UNSIGNED NULL,
    ground_id           INT UNSIGNED NULL,
    coach_id            INT UNSIGNED NULL,
    title               VARCHAR(150) NOT NULL,
    session_date        DATE NOT NULL,
    start_time          TIME NOT NULL,
    end_time            TIME NOT NULL,
    session_type        ENUM('BATTING','BOWLING','FIELDING','FITNESS','MATCH_PRACTICE','THEORY','NETS') NOT NULL,
    is_recurring        BOOLEAN NOT NULL DEFAULT FALSE,
    recurrence_rule     VARCHAR(100),                         -- e.g. FREQ=WEEKLY;BYDAY=MO,WE,FR
    max_participants    TINYINT UNSIGNED DEFAULT 20,
    status              ENUM('SCHEDULED','ONGOING','COMPLETED','CANCELLED') NOT NULL DEFAULT 'SCHEDULED',
    notes               TEXT,
    created_by          INT UNSIGNED NOT NULL,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_session_branch FOREIGN KEY (branch_id) REFERENCES branches(branch_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_session_team FOREIGN KEY (team_id) REFERENCES teams(team_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT fk_session_ground FOREIGN KEY (ground_id) REFERENCES grounds(ground_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT fk_session_coach FOREIGN KEY (coach_id) REFERENCES coaches(coach_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT fk_session_creator FOREIGN KEY (created_by) REFERENCES users(user_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_session_times CHECK (start_time < end_time),
    INDEX idx_session_branch_date (branch_id, session_date),
    INDEX idx_session_status (status)
) ENGINE=InnoDB;

CREATE TABLE attendance (
    attendance_id       INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    session_id          INT UNSIGNED NOT NULL,
    player_id           INT UNSIGNED NOT NULL,
    status              ENUM('PRESENT','ABSENT','LATE','LEAVE') NOT NULL,
    marked_by           INT UNSIGNED NOT NULL,
    marked_at           TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    notes               VARCHAR(300),
    CONSTRAINT fk_att_session FOREIGN KEY (session_id) REFERENCES training_sessions(session_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_att_player FOREIGN KEY (player_id) REFERENCES players(player_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_att_marker FOREIGN KEY (marked_by) REFERENCES users(user_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    UNIQUE KEY uq_session_player (session_id, player_id)      -- Prevent duplicate attendance
) ENGINE=InnoDB;

CREATE TABLE attendance_audit (
    audit_id            INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    attendance_id       INT UNSIGNED NOT NULL,
    old_status          ENUM('PRESENT','ABSENT','LATE','LEAVE'),
    new_status          ENUM('PRESENT','ABSENT','LATE','LEAVE') NOT NULL,
    changed_by          INT UNSIGNED NOT NULL,
    change_reason       VARCHAR(300),
    changed_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_att_audit_att FOREIGN KEY (attendance_id) REFERENCES attendance(attendance_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_att_audit_user FOREIGN KEY (changed_by) REFERENCES users(user_id)
        ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB;

-- ============================================================================
-- 7. TRIALS
-- ============================================================================

CREATE TABLE trial_applications (
    application_id      INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    branch_id           INT UNSIGNED NOT NULL,
    full_name           VARCHAR(120) NOT NULL,
    date_of_birth       DATE NOT NULL,
    phone               VARCHAR(15) NOT NULL,
    email               VARCHAR(150),
    parent_name         VARCHAR(120),
    parent_phone        VARCHAR(15),
    preferred_role      ENUM('BATSMAN','BOWLER','ALL_ROUNDER','WICKET_KEEPER') DEFAULT 'BATSMAN',
    experience_level    ENUM('BEGINNER','INTERMEDIATE','ADVANCED') DEFAULT 'BEGINNER',
    previous_academy    VARCHAR(150),
    application_date    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    status              ENUM('PENDING','UNDER_EVALUATION','ACCEPTED','REJECTED','WAITLISTED','CONVERTED') NOT NULL DEFAULT 'PENDING',
    evaluation_score    DECIMAL(5,2),
    evaluator_notes     TEXT,
    evaluated_by        INT UNSIGNED NULL,
    evaluated_at        DATETIME NULL,
    converted_player_id INT UNSIGNED NULL,
    CONSTRAINT fk_trial_branch FOREIGN KEY (branch_id) REFERENCES branches(branch_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_trial_evaluator FOREIGN KEY (evaluated_by) REFERENCES users(user_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT fk_trial_player FOREIGN KEY (converted_player_id) REFERENCES players(player_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT chk_trial_phone CHECK (phone REGEXP '^03[0-9]{9}$'),
    INDEX idx_trial_status (status),
    INDEX idx_trial_branch (branch_id),
    INDEX idx_trial_date (application_date)
) ENGINE=InnoDB;

-- ============================================================================
-- 8. MATCHES, SCORING & TOURNAMENTS
-- ============================================================================

CREATE TABLE tournaments (
    tournament_id       INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name                VARCHAR(150) NOT NULL,
    format              ENUM('T10','T20','ODI','TEST') NOT NULL DEFAULT 'T20',
    tournament_type     ENUM('LEAGUE','KNOCKOUT','HYBRID') NOT NULL DEFAULT 'LEAGUE',
    start_date          DATE NOT NULL,
    end_date            DATE,
    branch_id           INT UNSIGNED NULL,                    -- NULL = inter-branch
    status              ENUM('UPCOMING','ONGOING','COMPLETED','CANCELLED') NOT NULL DEFAULT 'UPCOMING',
    description         TEXT,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_tournament_branch FOREIGN KEY (branch_id) REFERENCES branches(branch_id)
        ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB;

CREATE TABLE matches (
    match_id            INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    tournament_id       INT UNSIGNED NULL,
    branch_id           INT UNSIGNED NOT NULL,
    ground_id           INT UNSIGNED NULL,
    team1_id            INT UNSIGNED NOT NULL,
    team2_id            INT UNSIGNED NOT NULL,
    match_date          DATE NOT NULL,
    start_time          TIME,
    format              ENUM('T10','T20','ODI') NOT NULL DEFAULT 'T20',
    overs_limit         TINYINT UNSIGNED NOT NULL DEFAULT 20,
    status              ENUM('SCHEDULED','TOSS','INNINGS1','INNINGS2','COMPLETED','ABANDONED','CANCELLED') NOT NULL DEFAULT 'SCHEDULED',
    toss_winner_id      INT UNSIGNED NULL,
    toss_decision       ENUM('BAT','BOWL') NULL,
    winner_id           INT UNSIGNED NULL,
    result_summary      VARCHAR(200),                         -- e.g. "Team A won by 25 runs"
    man_of_match_id     INT UNSIGNED NULL,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_match_tournament FOREIGN KEY (tournament_id) REFERENCES tournaments(tournament_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT fk_match_branch FOREIGN KEY (branch_id) REFERENCES branches(branch_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_match_ground FOREIGN KEY (ground_id) REFERENCES grounds(ground_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT fk_match_team1 FOREIGN KEY (team1_id) REFERENCES teams(team_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_match_team2 FOREIGN KEY (team2_id) REFERENCES teams(team_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_match_toss FOREIGN KEY (toss_winner_id) REFERENCES teams(team_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT fk_match_winner FOREIGN KEY (winner_id) REFERENCES teams(team_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT fk_match_mom FOREIGN KEY (man_of_match_id) REFERENCES players(player_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    INDEX idx_match_date (match_date),
    INDEX idx_match_status (status)
) ENGINE=InnoDB;

CREATE TABLE innings (
    innings_id          INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    match_id            INT UNSIGNED NOT NULL,
    batting_team_id     INT UNSIGNED NOT NULL,
    bowling_team_id     INT UNSIGNED NOT NULL,
    innings_number      TINYINT UNSIGNED NOT NULL,            -- 1 or 2
    total_runs          SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    total_wickets       TINYINT UNSIGNED NOT NULL DEFAULT 0,
    total_overs         DECIMAL(4,1) NOT NULL DEFAULT 0.0,    -- e.g. 19.4
    extras              SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    is_completed        BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT fk_innings_match FOREIGN KEY (match_id) REFERENCES matches(match_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_innings_bat FOREIGN KEY (batting_team_id) REFERENCES teams(team_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_innings_bowl FOREIGN KEY (bowling_team_id) REFERENCES teams(team_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    UNIQUE KEY uq_match_innings (match_id, innings_number)
) ENGINE=InnoDB;

CREATE TABLE deliveries (
    delivery_id         BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    innings_id          INT UNSIGNED NOT NULL,
    over_number         TINYINT UNSIGNED NOT NULL,
    ball_number         TINYINT UNSIGNED NOT NULL,            -- 1-6 (legal balls)
    bowler_id           INT UNSIGNED NOT NULL,
    striker_id          INT UNSIGNED NOT NULL,
    non_striker_id      INT UNSIGNED NOT NULL,
    runs_off_bat        TINYINT UNSIGNED NOT NULL DEFAULT 0,
    extras_type         ENUM('NONE','WIDE','NO_BALL','BYE','LEG_BYE','PENALTY') NOT NULL DEFAULT 'NONE',
    extras_runs         TINYINT UNSIGNED NOT NULL DEFAULT 0,
    is_wicket           BOOLEAN NOT NULL DEFAULT FALSE,
    wicket_type         ENUM('BOWLED','CAUGHT','LBW','RUN_OUT','STUMPED','HIT_WICKET','OBSTRUCTING','HANDLED_BALL','TIMED_OUT','RETIRED_OUT') NULL,
    dismissed_player_id INT UNSIGNED NULL,
    fielder_id          INT UNSIGNED NULL,                    -- for catches / run-outs
    is_legal_ball       BOOLEAN NOT NULL DEFAULT TRUE,        -- False for wides/no-balls
    commentary          VARCHAR(300),
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_del_innings FOREIGN KEY (innings_id) REFERENCES innings(innings_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_del_bowler FOREIGN KEY (bowler_id) REFERENCES players(player_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_del_striker FOREIGN KEY (striker_id) REFERENCES players(player_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_del_non_striker FOREIGN KEY (non_striker_id) REFERENCES players(player_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_del_dismissed FOREIGN KEY (dismissed_player_id) REFERENCES players(player_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT fk_del_fielder FOREIGN KEY (fielder_id) REFERENCES players(player_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    INDEX idx_del_innings (innings_id),
    INDEX idx_del_over (innings_id, over_number)
) ENGINE=InnoDB;

CREATE TABLE scoring_undo_log (
    undo_id             INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    match_id            INT UNSIGNED NOT NULL,
    delivery_id         BIGINT UNSIGNED NOT NULL,
    undone_by           INT UNSIGNED NOT NULL,
    undo_reason         VARCHAR(200),
    snapshot_json       JSON NOT NULL,                        -- Full state before undo for audit
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_undo_match FOREIGN KEY (match_id) REFERENCES matches(match_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_undo_user FOREIGN KEY (undone_by) REFERENCES users(user_id)
        ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB;

-- ============================================================================
-- 9. FEES, PAYMENTS, INVENTORY
-- ============================================================================

CREATE TABLE fee_structures (
    fee_structure_id    INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    branch_id           INT UNSIGNED NOT NULL,
    name                VARCHAR(100) NOT NULL,                -- Monthly Fee U-16, Admission Fee etc.
    fee_type            ENUM('MONTHLY','ADMISSION','REGISTRATION','TOURNAMENT','EQUIPMENT','OTHER') NOT NULL,
    amount              DECIMAL(10,2) NOT NULL,
    age_group_id        INT UNSIGNED NULL,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    effective_from      DATE NOT NULL,
    effective_to        DATE NULL,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_fee_branch FOREIGN KEY (branch_id) REFERENCES branches(branch_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_fee_age_group FOREIGN KEY (age_group_id) REFERENCES age_groups(age_group_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT chk_fee_amount CHECK (amount >= 0)
) ENGINE=InnoDB;

CREATE TABLE player_fees (
    player_fee_id       INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    player_id           INT UNSIGNED NOT NULL,
    fee_structure_id    INT UNSIGNED NOT NULL,
    due_date            DATE NOT NULL,
    amount_due          DECIMAL(10,2) NOT NULL,
    amount_paid         DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    discount_amount     DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    status              ENUM('PENDING','PARTIAL','PAID','OVERDUE','WAIVED') NOT NULL DEFAULT 'PENDING',
    notes               VARCHAR(300),
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_pf_player FOREIGN KEY (player_id) REFERENCES players(player_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_pf_structure FOREIGN KEY (fee_structure_id) REFERENCES fee_structures(fee_structure_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    INDEX idx_pf_status (status),
    INDEX idx_pf_due (due_date)
) ENGINE=InnoDB;

CREATE TABLE payments (
    payment_id          INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    player_fee_id       INT UNSIGNED NULL,
    player_id           INT UNSIGNED NOT NULL,
    amount              DECIMAL(10,2) NOT NULL,
    payment_method      ENUM('CASH','EASYPAISA','JAZZCASH','BANK_TRANSFER','COD') NOT NULL,
    payment_status      ENUM('PENDING','PAID','FAILED','REFUNDED','CANCELLED') NOT NULL DEFAULT 'PENDING',
    transaction_ref     VARCHAR(100) UNIQUE,                  -- Internal unique ref
    provider_ref        VARCHAR(150) UNIQUE,                  -- Easypaisa/JazzCash transaction ID (unique; NULL for cash)
    paid_at             DATETIME NULL,
    confirmed_by        INT UNSIGNED NULL,                    -- Accountant for cash
    notes               TEXT,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_pay_fee FOREIGN KEY (player_fee_id) REFERENCES player_fees(player_fee_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT fk_pay_player FOREIGN KEY (player_id) REFERENCES players(player_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_pay_confirmer FOREIGN KEY (confirmed_by) REFERENCES users(user_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT chk_pay_amount CHECK (amount > 0),
    INDEX idx_pay_status (payment_status),
    INDEX idx_pay_method (payment_method)
) ENGINE=InnoDB;

CREATE TABLE invoices (
    invoice_id          INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    player_id           INT UNSIGNED NOT NULL,
    invoice_number      VARCHAR(30) NOT NULL UNIQUE,
    issue_date          DATE NOT NULL,
    due_date            DATE NOT NULL,
    subtotal            DECIMAL(10,2) NOT NULL,
    discount            DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    total_amount        DECIMAL(10,2) NOT NULL,
    status              ENUM('DRAFT','ISSUED','PAID','PARTIALLY_PAID','CANCELLED') NOT NULL DEFAULT 'DRAFT',
    notes               TEXT,
    created_by          INT UNSIGNED NOT NULL,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_inv_player FOREIGN KEY (player_id) REFERENCES players(player_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_inv_creator FOREIGN KEY (created_by) REFERENCES users(user_id)
        ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB;

CREATE TABLE refunds (
    refund_id           INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    payment_id          INT UNSIGNED NOT NULL,
    amount              DECIMAL(10,2) NOT NULL,
    reason              TEXT NOT NULL,
    status              ENUM('REQUESTED','APPROVED','REJECTED','PROCESSED') NOT NULL DEFAULT 'REQUESTED',
    requested_by        INT UNSIGNED NOT NULL,
    approved_by         INT UNSIGNED NULL,
    processed_at        DATETIME NULL,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_refund_payment FOREIGN KEY (payment_id) REFERENCES payments(payment_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_refund_requester FOREIGN KEY (requested_by) REFERENCES users(user_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_refund_approver FOREIGN KEY (approved_by) REFERENCES users(user_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT chk_refund_amount CHECK (amount > 0)
) ENGINE=InnoDB;

CREATE TABLE inventory_items (
    item_id             INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    branch_id           INT UNSIGNED NOT NULL,
    name                VARCHAR(100) NOT NULL,
    category            ENUM('BAT','BALL','GLOVES','PADS','HELMET','KIT','APPAREL','OTHER') NOT NULL,
    sku                 VARCHAR(50) UNIQUE,
    unit_price          DECIMAL(10,2) NOT NULL,
    stock_quantity      INT NOT NULL DEFAULT 0,
    reorder_level       INT NOT NULL DEFAULT 5,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_inv_item_branch FOREIGN KEY (branch_id) REFERENCES branches(branch_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_stock CHECK (stock_quantity >= 0),
    CONSTRAINT chk_unit_price CHECK (unit_price >= 0)
) ENGINE=InnoDB;

CREATE TABLE equipment_orders (
    order_id            INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    player_id           INT UNSIGNED NOT NULL,
    branch_id           INT UNSIGNED NOT NULL,
    order_status        ENUM('PENDING','CONFIRMED','SHIPPED','DELIVERED','CANCELLED') NOT NULL DEFAULT 'PENDING',
    payment_status      ENUM('PENDING','PAID','FAILED','REFUNDED') NOT NULL DEFAULT 'PENDING',
    total_amount        DECIMAL(10,2) NOT NULL,
    payment_method      ENUM('CASH','COD','EASYPAISA','JAZZCASH') NOT NULL DEFAULT 'COD',
    payment_id          INT UNSIGNED NULL,
    ordered_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    delivered_at        DATETIME NULL,
    notes               TEXT,
    CONSTRAINT fk_order_player FOREIGN KEY (player_id) REFERENCES players(player_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_order_branch FOREIGN KEY (branch_id) REFERENCES branches(branch_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_order_payment FOREIGN KEY (payment_id) REFERENCES payments(payment_id)
        ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB;

CREATE TABLE order_items (
    order_item_id       INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    order_id            INT UNSIGNED NOT NULL,
    item_id             INT UNSIGNED NOT NULL,
    quantity            INT UNSIGNED NOT NULL,
    unit_price          DECIMAL(10,2) NOT NULL,
    CONSTRAINT fk_oi_order FOREIGN KEY (order_id) REFERENCES equipment_orders(order_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_oi_item FOREIGN KEY (item_id) REFERENCES inventory_items(item_id)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT chk_oi_qty CHECK (quantity > 0)
) ENGINE=InnoDB;

-- ============================================================================
-- 10. NOTIFICATIONS
-- ============================================================================

-- Email OTP codes (also created at API start-up by ensure_auth_tables(); IF NOT EXISTS keeps both paths safe)
CREATE TABLE IF NOT EXISTS email_verification_codes (
    verification_id     INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id             INT UNSIGNED NOT NULL,
    code_hash           CHAR(64) NOT NULL,                    -- SHA-256 of the 6-digit OTP (never the code itself)
    expires_at          DATETIME NOT NULL,
    attempts            TINYINT UNSIGNED NOT NULL DEFAULT 0,
    is_used             BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_email_verification_user FOREIGN KEY (user_id) REFERENCES users(user_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    INDEX idx_email_verification_user (user_id),
    INDEX idx_email_verification_expiry (expires_at)
) ENGINE=InnoDB;

CREATE TABLE notifications (
    notification_id     INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id             INT UNSIGNED NOT NULL,
    title               VARCHAR(200) NOT NULL,
    message             TEXT NOT NULL,
    priority            ENUM('HIGH','MEDIUM','LOW') NOT NULL DEFAULT 'MEDIUM',
    category            VARCHAR(50),                          -- MATCH, FEE, ATTENDANCE, GENERAL
    is_read             BOOLEAN NOT NULL DEFAULT FALSE,
    related_entity_type VARCHAR(50),
    related_entity_id   INT UNSIGNED,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_notif_user FOREIGN KEY (user_id) REFERENCES users(user_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    INDEX idx_notif_user_read (user_id, is_read),
    INDEX idx_notif_priority (priority)
) ENGINE=InnoDB;


-- ----------------------------------------------------------------------------
-- DOB must not be in the future.
-- MySQL 8 forbids CURDATE() inside CHECK constraints (ERROR 3814), so this rule
-- is enforced with triggers instead (same behaviour, same error class).
-- ----------------------------------------------------------------------------
DROP TRIGGER IF EXISTS trg_players_dob_ins;
DROP TRIGGER IF EXISTS trg_players_dob_upd;
DROP TRIGGER IF EXISTS trg_trials_dob_ins;
DROP TRIGGER IF EXISTS trg_trials_dob_upd;
DELIMITER $$
CREATE TRIGGER trg_players_dob_ins BEFORE INSERT ON players FOR EACH ROW
BEGIN
    IF NEW.date_of_birth > CURDATE() THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Date of birth cannot be in the future';
    END IF;
END$$
CREATE TRIGGER trg_players_dob_upd BEFORE UPDATE ON players FOR EACH ROW
BEGIN
    IF NEW.date_of_birth > CURDATE() THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Date of birth cannot be in the future';
    END IF;
END$$
CREATE TRIGGER trg_trials_dob_ins BEFORE INSERT ON trial_applications FOR EACH ROW
BEGIN
    IF NEW.date_of_birth > CURDATE() THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Date of birth cannot be in the future';
    END IF;
END$$
CREATE TRIGGER trg_trials_dob_upd BEFORE UPDATE ON trial_applications FOR EACH ROW
BEGIN
    IF NEW.date_of_birth > CURDATE() THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Date of birth cannot be in the future';
    END IF;
END$$
DELIMITER ;


-- MySQL 8 does not allow CHECK constraints on columns used in FOREIGN KEYs with
-- ON UPDATE CASCADE (ERROR 3823), so these two rules are enforced by triggers.
DROP TRIGGER IF EXISTS trg_transfer_diff_ins;
DROP TRIGGER IF EXISTS trg_transfer_diff_upd;
DROP TRIGGER IF EXISTS trg_match_diff_ins;
DROP TRIGGER IF EXISTS trg_match_diff_upd;
DELIMITER $$
CREATE TRIGGER trg_transfer_diff_ins BEFORE INSERT ON player_transfers FOR EACH ROW
BEGIN
    IF NEW.from_branch_id = NEW.to_branch_id THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Transfer must be between two different branches';
    END IF;
END$$
CREATE TRIGGER trg_transfer_diff_upd BEFORE UPDATE ON player_transfers FOR EACH ROW
BEGIN
    IF NEW.from_branch_id = NEW.to_branch_id THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Transfer must be between two different branches';
    END IF;
END$$
CREATE TRIGGER trg_match_diff_ins BEFORE INSERT ON matches FOR EACH ROW
BEGIN
    IF NEW.team1_id = NEW.team2_id THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'A team cannot play against itself';
    END IF;
END$$
CREATE TRIGGER trg_match_diff_upd BEFORE UPDATE ON matches FOR EACH ROW
BEGIN
    IF NEW.team1_id = NEW.team2_id THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'A team cannot play against itself';
    END IF;
END$$
DELIMITER ;

SET FOREIGN_KEY_CHECKS = 1;

-- ============================================================================
-- END OF SCHEMA
-- ============================================================================
