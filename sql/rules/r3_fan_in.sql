-- R3 fan-in: receiver collects from many distinct senders.
-- Score for every day d in `days`: distinct senders within [d-$w+1, d]. Self-transfers excluded.
WITH e AS (SELECT tx_id, src, dst, day FROM tx_usd WHERE src <> dst)
SELECT e.dst AS acct, d.day, 'R3' AS rule_id, count(DISTINCT e.src)::DOUBLE AS score,
       list(e.tx_id ORDER BY e.tx_id) AS evidence
FROM days d JOIN e ON e.day BETWEEN d.day - CAST($w - 1 AS INTEGER) AND d.day
GROUP BY e.dst, d.day
HAVING count(DISTINCT e.src) >= $floor
