-- R3 fan-in: receiver collects from many distinct senders.
-- Score: distinct senders within [d-$w+1, d]. Anchor: days the account received. Self-transfers excluded.
WITH e AS (SELECT tx_id, src, dst, day FROM tx_usd WHERE src <> dst),
anchor AS (SELECT DISTINCT dst AS acct, day FROM e)
SELECT a.acct, a.day, 'R3' AS rule_id, count(DISTINCT e.src)::DOUBLE AS score,
       list(e.tx_id ORDER BY e.tx_id) AS evidence
FROM anchor a JOIN e ON e.dst = a.acct AND e.day BETWEEN a.day - CAST($w - 1 AS INTEGER) AND a.day
GROUP BY a.acct, a.day
HAVING count(DISTINCT e.src) >= $floor
