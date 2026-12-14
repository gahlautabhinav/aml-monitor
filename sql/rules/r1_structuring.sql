-- R1 structuring: sender makes repeated payments just under the reporting threshold.
-- Score: count of payments with usd_paid in [$lo, $hi) within the window [d-$w+1, d].
-- Anchor: days the sender made such a payment. Self-transfers excluded.
WITH s AS (
    SELECT tx_id, src, day FROM tx_usd
    WHERE src <> dst AND usd_paid >= $lo AND usd_paid < $hi),
anchor AS (SELECT DISTINCT src AS acct, day FROM s)
SELECT a.acct, a.day, 'R1' AS rule_id, count(*)::DOUBLE AS score, list(s.tx_id ORDER BY s.tx_id) AS evidence
FROM anchor a JOIN s ON s.src = a.acct AND s.day BETWEEN a.day - CAST($w - 1 AS INTEGER) AND a.day
GROUP BY a.acct, a.day
HAVING count(*) >= $floor
