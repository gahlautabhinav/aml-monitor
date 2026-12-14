-- R1 structuring: sender makes repeated payments just under the reporting threshold.
-- Score for every day d in `days`: count of payments with usd_paid in [$lo, $hi) within the window
-- [d-$w+1, d] (PREREGISTRATION.md 4: window score, no same-day activity condition). Self-transfers excluded.
WITH s AS (
    SELECT tx_id, src, day FROM tx_usd
    WHERE src <> dst AND usd_paid >= $lo AND usd_paid < $hi)
SELECT s.src AS acct, d.day, 'R1' AS rule_id, count(*)::DOUBLE AS score, list(s.tx_id ORDER BY s.tx_id) AS evidence
FROM days d JOIN s ON s.day BETWEEN d.day - CAST($w - 1 AS INTEGER) AND d.day
GROUP BY s.src, d.day
HAVING count(*) >= $floor
