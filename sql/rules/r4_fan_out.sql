-- R4 fan-out: sender pays many distinct receivers.
-- Score: distinct receivers within [d-$w+1, d]. Anchor: days the account sent. Self-transfers excluded.
WITH e AS (SELECT tx_id, src, dst, day FROM tx_usd WHERE src <> dst),
anchor AS (SELECT DISTINCT src AS acct, day FROM e)
SELECT a.acct, a.day, 'R4' AS rule_id, count(DISTINCT e.dst)::DOUBLE AS score,
       list(e.tx_id ORDER BY e.tx_id) AS evidence
FROM anchor a JOIN e ON e.src = a.acct AND e.day BETWEEN a.day - CAST($w - 1 AS INTEGER) AND a.day
GROUP BY a.acct, a.day
HAVING count(DISTINCT e.dst) >= $floor
