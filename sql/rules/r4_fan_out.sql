-- R4 fan-out: sender pays many distinct receivers.
-- Score for every day d in `days`: distinct receivers within [d-$w+1, d]. Self-transfers excluded.
WITH e AS (SELECT tx_id, src, dst, day FROM tx_usd WHERE src <> dst)
SELECT e.src AS acct, d.day, 'R4' AS rule_id, count(DISTINCT e.dst)::DOUBLE AS score,
       list(e.tx_id ORDER BY e.tx_id) AS evidence
FROM days d JOIN e ON e.day BETWEEN d.day - CAST($w - 1 AS INTEGER) AND d.day
GROUP BY e.src, d.day
HAVING count(DISTINCT e.dst) >= $floor
