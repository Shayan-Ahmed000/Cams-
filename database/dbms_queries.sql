-- ============================================================================
-- CAMS — Practical DBMS Queries
-- Demonstrates JOINs, GROUP BY, HAVING, subqueries, VIEWS, transactions, EXPLAIN
-- ============================================================================

USE cams_shayan;

-- ---------------------------------------------------------------------------
-- 1. INNER JOIN — Players with their branch and coach (via team roster)
-- ---------------------------------------------------------------------------
SELECT u.full_name AS player, b.name AS branch, t.name AS team, c_u.full_name AS coach
FROM players p
INNER JOIN users u ON u.user_id = p.user_id
INNER JOIN branches b ON b.branch_id = p.branch_id
LEFT JOIN team_rosters tr ON tr.player_id = p.player_id AND tr.left_date IS NULL
LEFT JOIN teams t ON t.team_id = tr.team_id
LEFT JOIN coaches c ON c.coach_id = t.coach_id
LEFT JOIN users c_u ON c_u.user_id = c.user_id
WHERE p.status = 'ACTIVE'
ORDER BY b.name, u.full_name;

-- ---------------------------------------------------------------------------
-- 2. LEFT JOIN — All branches with player counts (including zero)
-- ---------------------------------------------------------------------------
SELECT b.name AS branch, COUNT(p.player_id) AS player_count
FROM branches b
LEFT JOIN players p ON p.branch_id = b.branch_id AND p.status = 'ACTIVE'
GROUP BY b.branch_id, b.name
ORDER BY player_count DESC;

-- ---------------------------------------------------------------------------
-- 3. GROUP BY + HAVING — Branches with more than 2 active players
-- ---------------------------------------------------------------------------
SELECT b.name, COUNT(*) AS cnt
FROM players p
JOIN branches b ON b.branch_id = p.branch_id
WHERE p.status = 'ACTIVE'
GROUP BY b.branch_id, b.name
HAVING COUNT(*) > 2;

-- ---------------------------------------------------------------------------
-- 4. Aggregate functions — Fee collection summary
-- ---------------------------------------------------------------------------
SELECT
    pay.payment_method,
    COUNT(*) AS txn_count,
    SUM(pay.amount) AS total_amount,
    AVG(pay.amount) AS avg_amount,
    MIN(pay.amount) AS min_amount,
    MAX(pay.amount) AS max_amount
FROM payments pay
WHERE pay.payment_status = 'PAID'
GROUP BY pay.payment_method;

-- ---------------------------------------------------------------------------
-- 5. Non-correlated subquery — Players who have never been marked absent
-- ---------------------------------------------------------------------------
SELECT u.full_name
FROM players p
JOIN users u ON u.user_id = p.user_id
WHERE p.player_id NOT IN (
    SELECT DISTINCT player_id FROM attendance WHERE status = 'ABSENT'
);

-- ---------------------------------------------------------------------------
-- 6. Correlated subquery — Players whose fee balance > branch average due
-- ---------------------------------------------------------------------------
SELECT u.full_name, pf.amount_due - pf.amount_paid AS balance, b.name AS branch
FROM player_fees pf
JOIN players p ON p.player_id = pf.player_id
JOIN users u ON u.user_id = p.user_id
JOIN branches b ON b.branch_id = p.branch_id
WHERE (pf.amount_due - pf.amount_paid) > (
    SELECT AVG(pf2.amount_due - pf2.amount_paid)
    FROM player_fees pf2
    JOIN players p2 ON p2.player_id = pf2.player_id
    WHERE p2.branch_id = p.branch_id
)
AND pf.status IN ('PENDING', 'PARTIAL', 'OVERDUE');

-- ---------------------------------------------------------------------------
-- 7. VIEW — Active player roster with age
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_active_players AS
SELECT
    p.player_id,
    u.full_name,
    u.phone,
    b.name AS branch,
    p.player_role,
    p.date_of_birth,
    TIMESTAMPDIFF(YEAR, p.date_of_birth, CURDATE()) AS age,
    p.status
FROM players p
JOIN users u ON u.user_id = p.user_id
JOIN branches b ON b.branch_id = p.branch_id
WHERE p.status = 'ACTIVE';

SELECT * FROM v_active_players ORDER BY branch, full_name;

-- ---------------------------------------------------------------------------
-- 8. VIEW — Match scoreboard summary
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_match_summary AS
SELECT
    m.match_id,
    m.match_date,
    m.format,
    m.status,
    t1.name AS team1,
    t2.name AS team2,
    m.result_summary,
    i1.total_runs AS innings1_runs,
    i1.total_wickets AS innings1_wkts,
    i2.total_runs AS innings2_runs,
    i2.total_wickets AS innings2_wkts
FROM matches m
JOIN teams t1 ON t1.team_id = m.team1_id
JOIN teams t2 ON t2.team_id = m.team2_id
LEFT JOIN innings i1 ON i1.match_id = m.match_id AND i1.innings_number = 1
LEFT JOIN innings i2 ON i2.match_id = m.match_id AND i2.innings_number = 2;

-- ---------------------------------------------------------------------------
-- 9. ACID Transaction — Cash confirmation + fee update
-- ---------------------------------------------------------------------------
-- START TRANSACTION;
--   UPDATE payments SET payment_status = 'PAID', paid_at = NOW(), confirmed_by = 9
--   WHERE payment_id = 1 AND payment_status = 'PENDING';
--   UPDATE player_fees SET amount_paid = amount_paid + 8000, status = 'PAID'
--   WHERE player_fee_id = 1;
--   INSERT INTO audit_logs (user_id, action, entity_type, entity_id)
--   VALUES (9, 'CASH_CONFIRMED', 'payment', 1);
-- COMMIT;
-- -- On error: ROLLBACK;

-- ---------------------------------------------------------------------------
-- 10. EXPLAIN — Query optimization analysis
-- ---------------------------------------------------------------------------
EXPLAIN SELECT u.full_name, b.name, SUM(pay.amount) AS total_paid
FROM payments pay
JOIN players p ON p.player_id = pay.player_id
JOIN users u ON u.user_id = p.user_id
JOIN branches b ON b.branch_id = p.branch_id
WHERE pay.payment_status = 'PAID'
  AND p.branch_id = 1
GROUP BY u.full_name, b.name
ORDER BY total_paid DESC;

-- Check index usage on ground booking overlap query
EXPLAIN SELECT booking_id FROM ground_bookings
WHERE ground_id = 1
  AND booking_date = '2025-12-06'
  AND status IN ('PENDING', 'CONFIRMED')
  AND start_time < '18:00:00'
  AND end_time > '16:00:00';
