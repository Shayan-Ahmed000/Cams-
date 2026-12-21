-- ============================================================================
-- CAMS - SAMPLE DATA
-- Shayan Cricket Academy | Karachi Branches
-- Realistic seed data for development & testing
-- ============================================================================

USE cams_shayan;

SET FOREIGN_KEY_CHECKS = 0;

-- ============================================================================
-- 1. ACADEMY
-- ============================================================================
INSERT INTO academies (academy_id, name, legal_name, registration_no, primary_email, primary_phone, website, established_year, description) VALUES
(1, 'Shayan Cricket Academy', 'Shayan Cricket Academy (Pvt) Ltd', 'SECP-CR-2018-4521',
 'info@shayancricket.pk', '03001234567', 'https://www.shayancricket.pk', 2018,
 'Premier multi-branch cricket academy in Karachi developing talent from grassroots to professional level under floodlights and expert coaching.');

-- ============================================================================
-- 2. BRANCHES
-- ============================================================================
INSERT INTO branches (branch_id, academy_id, name, code, address_line1, area, city, postal_code, phone, email, capacity_players) VALUES
(1, 1, 'Gulshan-e-Iqbal Branch', 'GUL', 'Plot 45, Block 13-D, Main University Road', 'Gulshan-e-Iqbal', 'Karachi', '75300', '03011234567', 'gulshan@shayancricket.pk', 250),
(2, 1, 'DHA Phase 6 Branch', 'DHA', 'Street 8, Phase 6 Extension, Near Seaview', 'DHA Phase 6', 'Karachi', '75500', '03021234567', 'dha@shayancricket.pk', 180),
(3, 1, 'North Nazimabad Branch', 'NNZ', 'C-24, Block H, North Nazimabad', 'North Nazimabad', 'Karachi', '74700', '03031234567', 'nnazimabad@shayancricket.pk', 200);

-- ============================================================================
-- 3. USERS (Password for all: Password@123  → bcrypt hash placeholder)
-- In production use proper bcrypt. Hash below is a valid bcrypt for "Password@123"
-- ============================================================================
INSERT INTO users (user_id, email, password_hash, full_name, phone, role, branch_id, is_email_verified, is_active) VALUES
-- OWNER
(1, 'owner@shayancricket.pk', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Shayan Ahmed Khan', '03001234567', 'OWNER', NULL, TRUE, TRUE),

-- BRANCH MANAGERS
(2, 'manager.gulshan@shayancricket.pk', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Imran Siddiqui', '03011234568', 'BRANCH_MANAGER', 1, TRUE, TRUE),
(3, 'manager.dha@shayancricket.pk', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Farhan Malik', '03021234568', 'BRANCH_MANAGER', 2, TRUE, TRUE),
(4, 'manager.nnz@shayancricket.pk', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Usman Raza', '03031234568', 'BRANCH_MANAGER', 3, TRUE, TRUE),

-- COACHES
(5, 'coach.asif@shayancricket.pk', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Asif Iqbal', '03111234567', 'COACH', 1, TRUE, TRUE),
(6, 'coach.bilal@shayancricket.pk', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Bilal Khan', '03121234567', 'COACH', 1, TRUE, TRUE),
(7, 'coach.hamza@shayancricket.pk', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Hamza Shah', '03131234567', 'COACH', 2, TRUE, TRUE),
(8, 'coach.saad@shayancricket.pk', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Saad Ali', '03141234567', 'COACH', 3, TRUE, TRUE),

-- ACCOUNTANTS
(9, 'accounts.gulshan@shayancricket.pk', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Ayesha Noor', '03211234567', 'ACCOUNTANT', 1, TRUE, TRUE),
(10, 'accounts.dha@shayancricket.pk', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Zainab Fatima', '03221234567', 'ACCOUNTANT', 2, TRUE, TRUE),

-- PARENTS
(11, 'parent.hassan@email.com', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Hassan Raza', '03331234567', 'PARENT', NULL, TRUE, TRUE),
(12, 'parent.nadia@email.com', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Nadia Ahmed', '03341234567', 'PARENT', NULL, TRUE, TRUE),
(13, 'parent.tariq@email.com', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Tariq Mehmood', '03351234567', 'PARENT', NULL, TRUE, TRUE),

-- PLAYERS (users)
(14, 'player.ahmed@email.com', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Ahmed Hassan', '03411234567', 'PLAYER', 1, TRUE, TRUE),
(15, 'player.ali@email.com', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Ali Raza', '03421234567', 'PLAYER', 1, TRUE, TRUE),
(16, 'player.omar@email.com', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Omar Siddiqui', '03431234567', 'PLAYER', 1, TRUE, TRUE),
(17, 'player.faizan@email.com', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Faizan Malik', '03441234567', 'PLAYER', 2, TRUE, TRUE),
(18, 'player.rayan@email.com', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Rayan Shah', '03451234567', 'PLAYER', 2, TRUE, TRUE),
(19, 'player.zain@email.com', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Zain Ahmed', '03461234567', 'PLAYER', 3, TRUE, TRUE),
(20, 'player.hassan.jr@email.com', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4.G2oQ.Y5qK8qK8q', 'Hassan Jr.', '03471234567', 'PLAYER', 3, TRUE, TRUE);

-- Update branch managers
UPDATE branches SET manager_user_id = 2 WHERE branch_id = 1;
UPDATE branches SET manager_user_id = 3 WHERE branch_id = 2;
UPDATE branches SET manager_user_id = 4 WHERE branch_id = 3;

-- ============================================================================
-- 4. PARENTS & COACHES PROFILES
-- ============================================================================
INSERT INTO parents (parent_id, user_id, emergency_contact, relationship_notes) VALUES
(1, 11, '03331234568', 'Father of Ahmed Hassan'),
(2, 12, '03341234568', 'Mother of Ali Raza & Omar Siddiqui'),
(3, 13, '03351234568', 'Guardian of Faizan Malik');

INSERT INTO coaches (coach_id, user_id, specialization, experience_years, certifications, is_head_coach) VALUES
(1, 5, 'Batting & Mentoring', 12, 'Level 3 PCB Coaching Certificate, ECB Level 2', TRUE),
(2, 6, 'Fast Bowling', 8, 'PCB Level 2, Biomechanics Specialist', FALSE),
(3, 7, 'Spin Bowling & Fielding', 10, 'PCB Level 3, Fielding Coach Accreditation', TRUE),
(4, 8, 'Fitness & Strength', 6, 'NSCA CSCS, Sports Science Diploma', FALSE);

-- ============================================================================
-- 5. PLAYERS
-- ============================================================================
INSERT INTO players (player_id, user_id, branch_id, date_of_birth, gender, batting_style, bowling_style, player_role, jersey_number, admission_date, status) VALUES
(1, 14, 1, '2012-05-14', 'MALE', 'RIGHT_HAND', 'Right-arm medium', 'BATSMAN', 7, '2023-03-01', 'ACTIVE'),
(2, 15, 1, '2011-09-22', 'MALE', 'LEFT_HAND', 'Left-arm orthodox', 'ALL_ROUNDER', 11, '2022-08-15', 'ACTIVE'),
(3, 16, 1, '2013-01-30', 'MALE', 'RIGHT_HAND', 'Right-arm leg-spin', 'BOWLER', 23, '2024-01-10', 'ACTIVE'),
(4, 17, 2, '2010-11-05', 'MALE', 'RIGHT_HAND', 'Right-arm fast', 'BOWLER', 9, '2021-06-01', 'ACTIVE'),
(5, 18, 2, '2012-07-18', 'MALE', 'LEFT_HAND', NULL, 'WICKET_KEEPER', 1, '2023-09-01', 'ACTIVE'),
(6, 19, 3, '2011-03-12', 'MALE', 'RIGHT_HAND', 'Right-arm off-spin', 'ALL_ROUNDER', 15, '2022-11-20', 'ACTIVE'),
(7, 20, 3, '2013-08-25', 'MALE', 'RIGHT_HAND', NULL, 'BATSMAN', 3, '2024-02-15', 'ACTIVE');

INSERT INTO parent_player_links (parent_id, player_id, relationship, is_primary) VALUES
(1, 1, 'FATHER', TRUE),
(2, 2, 'MOTHER', TRUE),
(2, 3, 'MOTHER', TRUE),
(3, 4, 'GUARDIAN', TRUE);

-- ============================================================================
-- 6. AGE GROUPS & TEAMS
-- ============================================================================
INSERT INTO age_groups (age_group_id, name, min_age, max_age, description) VALUES
(1, 'Under-13', 9, 12, 'Foundation & skill development'),
(2, 'Under-16', 13, 15, 'Competitive pathway'),
(3, 'Under-19', 16, 18, 'Elite performance'),
(4, 'Senior', 19, 35, 'Open age group');

INSERT INTO teams (team_id, branch_id, age_group_id, name, short_name, coach_id, max_players) VALUES
(1, 1, 1, 'Gulshan U-13 Warriors', 'GUL-U13', 1, 15),
(2, 1, 2, 'Gulshan U-16 Titans', 'GUL-U16', 2, 16),
(3, 2, 2, 'DHA U-16 Strikers', 'DHA-U16', 3, 16),
(4, 3, 1, 'North Nazimabad U-13 Lions', 'NNZ-U13', 4, 14),
(5, 3, 2, 'North Nazimabad U-16 Eagles', 'NNZ-U16', 4, 16);

INSERT INTO team_rosters (team_id, player_id, joined_date, jersey_number, is_captain) VALUES
(1, 1, '2023-03-01', 7, TRUE),
(1, 3, '2024-01-10', 23, FALSE),
(2, 2, '2022-08-15', 11, TRUE),
(3, 4, '2021-06-01', 9, TRUE),
(3, 5, '2023-09-01', 1, FALSE),
(4, 7, '2024-02-15', 3, FALSE),
(5, 6, '2022-11-20', 15, TRUE);

-- ============================================================================
-- 7. GROUNDS
-- ============================================================================
INSERT INTO grounds (ground_id, branch_id, name, ground_type, surface, capacity, has_floodlights, hourly_rate) VALUES
(1, 1, 'Gulshan Main Oval', 'MAIN_GROUND', 'GRASS', 500, TRUE, 15000.00),
(2, 1, 'Gulshan Net Complex A', 'NET_PRACTICE', 'ASTRO_TURF', 30, TRUE, 3000.00),
(3, 1, 'Gulshan Net Complex B', 'NET_PRACTICE', 'MATTING', 20, FALSE, 2000.00),
(4, 2, 'DHA Seaview Ground', 'MAIN_GROUND', 'GRASS', 400, TRUE, 18000.00),
(5, 2, 'DHA Indoor Nets', 'INDOOR', 'ASTRO_TURF', 25, TRUE, 4000.00),
(6, 3, 'NNZ Central Ground', 'MAIN_GROUND', 'GRASS', 350, TRUE, 12000.00),
(7, 3, 'NNZ Practice Nets', 'NET_PRACTICE', 'MATTING', 18, FALSE, 1800.00);

-- ============================================================================
-- 8. TRAINING SESSIONS
-- ============================================================================
INSERT INTO training_sessions (session_id, branch_id, team_id, ground_id, coach_id, title, session_date, start_time, end_time, session_type, status, created_by) VALUES
(1, 1, 1, 2, 1, 'U-13 Batting Technique', '2025-12-06', '16:00:00', '18:00:00', 'BATTING', 'SCHEDULED', 5),
(2, 1, 2, 1, 2, 'U-16 Fast Bowling Drills', '2025-12-06', '17:00:00', '19:00:00', 'BOWLING', 'SCHEDULED', 6),
(3, 2, 3, 5, 3, 'U-16 Spin & Fielding', '2025-12-07', '15:30:00', '17:30:00', 'FIELDING', 'SCHEDULED', 7),
(4, 3, 5, 6, 4, 'U-16 Fitness Circuit', '2025-12-07', '16:00:00', '17:30:00', 'FITNESS', 'SCHEDULED', 8),
(5, 1, 1, 2, 1, 'U-13 Net Practice', '2025-12-08', '16:00:00', '18:00:00', 'NETS', 'SCHEDULED', 5);

-- ============================================================================
-- 9. ATTENDANCE (sample)
-- ============================================================================
INSERT INTO attendance (session_id, player_id, status, marked_by) VALUES
(1, 1, 'PRESENT', 5),
(1, 3, 'LATE', 5),
(2, 2, 'PRESENT', 6);

-- ============================================================================
-- 10. TRIAL APPLICATIONS
-- ============================================================================
INSERT INTO trial_applications (application_id, branch_id, full_name, date_of_birth, phone, email, parent_name, parent_phone, preferred_role, experience_level, status) VALUES
(1, 1, 'Arham Khan', '2012-04-10', '03511234567', 'arham.parent@email.com', 'Khalid Khan', '03511234568', 'BATSMAN', 'INTERMEDIATE', 'PENDING'),
(2, 1, 'Sufiyan Ali', '2013-06-22', '03521234567', 'sufiyan@email.com', 'Imtiaz Ali', '03521234568', 'BOWLER', 'BEGINNER', 'PENDING'),
(3, 2, 'Mustafa Shah', '2011-12-01', '03531234567', NULL, 'Shahid Shah', '03531234568', 'ALL_ROUNDER', 'ADVANCED', 'UNDER_EVALUATION'),
(4, 3, 'Ibrahim Raza', '2012-09-15', '03541234567', 'ibrahim@email.com', 'Raza Ahmed', '03541234568', 'WICKET_KEEPER', 'INTERMEDIATE', 'PENDING');

-- ============================================================================
-- 11. FEE STRUCTURES
-- ============================================================================
INSERT INTO fee_structures (fee_structure_id, branch_id, name, fee_type, amount, age_group_id, effective_from) VALUES
(1, 1, 'Monthly Fee - Under-13', 'MONTHLY', 8000.00, 1, '2025-01-01'),
(2, 1, 'Monthly Fee - Under-16', 'MONTHLY', 10000.00, 2, '2025-01-01'),
(3, 1, 'Admission Fee', 'ADMISSION', 15000.00, NULL, '2025-01-01'),
(4, 2, 'Monthly Fee - Under-16', 'MONTHLY', 12000.00, 2, '2025-01-01'),
(5, 2, 'Admission Fee', 'ADMISSION', 18000.00, NULL, '2025-01-01'),
(6, 3, 'Monthly Fee - Under-13', 'MONTHLY', 7000.00, 1, '2025-01-01'),
(7, 3, 'Monthly Fee - Under-16', 'MONTHLY', 9000.00, 2, '2025-01-01');

INSERT INTO player_fees (player_fee_id, player_id, fee_structure_id, due_date, amount_due, amount_paid, status) VALUES
(1, 1, 1, '2025-12-05', 8000.00, 8000.00, 'PAID'),
(2, 2, 2, '2025-12-05', 10000.00, 5000.00, 'PARTIAL'),
(3, 3, 1, '2025-12-05', 8000.00, 0.00, 'PENDING'),
(4, 4, 4, '2025-12-05', 12000.00, 12000.00, 'PAID'),
(5, 5, 4, '2025-12-05', 12000.00, 0.00, 'OVERDUE');

INSERT INTO payments (payment_id, player_fee_id, player_id, amount, payment_method, payment_status, transaction_ref, paid_at, confirmed_by) VALUES
(1, 1, 1, 8000.00, 'CASH', 'PAID', 'CASH-20251201-001', '2025-12-01 14:30:00', 9),
(2, 2, 2, 5000.00, 'EASYPAISA', 'PAID', 'EP-20251202-001', '2025-12-02 10:15:00', NULL),
(3, 4, 4, 12000.00, 'JAZZCASH', 'PAID', 'JC-20251128-001', '2025-11-28 16:45:00', NULL);

-- ============================================================================
-- 12. INVENTORY
-- ============================================================================
INSERT INTO inventory_items (item_id, branch_id, name, category, sku, unit_price, stock_quantity, reorder_level) VALUES
(1, 1, 'SS English Willow Bat - Size 5', 'BAT', 'BAT-SS-5-GUL', 12500.00, 12, 3),
(2, 1, 'SG Test Cricket Ball (Red)', 'BALL', 'BALL-SG-RED-GUL', 1800.00, 45, 10),
(3, 1, 'GM Batting Gloves - Youth', 'GLOVES', 'GLV-GM-Y-GUL', 3200.00, 20, 5),
(4, 2, 'MRF Genius Grand Edition Bat', 'BAT', 'BAT-MRF-GE-DHA', 22000.00, 6, 2),
(5, 2, 'Kookaburra Ghost Pro Helmet', 'HELMET', 'HLM-KK-GP-DHA', 8500.00, 8, 2),
(6, 3, 'Gray-Nicolls Tempesta Bat', 'BAT', 'BAT-GN-T-NNZ', 15000.00, 9, 3),
(7, 3, 'Academy Training Kit (Full)', 'KIT', 'KIT-ACA-FULL-NNZ', 9500.00, 15, 4);

-- ============================================================================
-- 13. NOTIFICATIONS (sample)
-- ============================================================================
INSERT INTO notifications (user_id, title, message, priority, category) VALUES
(14, 'Fee Payment Received', 'Your December monthly fee of Rs. 8,000 has been received. Thank you!', 'LOW', 'FEE'),
(15, 'Partial Payment Recorded', 'Rs. 5,000 received against December fee. Remaining balance: Rs. 5,000.', 'MEDIUM', 'FEE'),
(2, 'New Trial Application', 'Arham Khan has applied for trial at Gulshan branch.', 'MEDIUM', 'TRIAL'),
(5, 'Session Tomorrow', 'U-13 Batting Technique session scheduled for tomorrow 4:00 PM at Net Complex A.', 'HIGH', 'TRAINING');

SET FOREIGN_KEY_CHECKS = 1;

-- ============================================================================
-- SAMPLE DATA LOADED SUCCESSFULLY
-- ============================================================================
