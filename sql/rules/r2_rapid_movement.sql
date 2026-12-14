-- R2 rapid movement (pass-through): money in, then most of it out within $hours.
-- Pair: inbound i (usd_recv >= $min_usd) and outbound o from the same account with
-- i.ts <= o.ts <= i.ts + $hours and $ratio <= o.usd_paid / i.usd_recv <= 1.0. Minute ties allowed.
-- Score: number of pairs whose outbound leg falls on day d. Self-transfers excluded.
WITH e AS (SELECT tx_id, src, dst, ts, day, usd_paid, usd_recv FROM tx_usd WHERE src <> dst),
i AS (SELECT dst AS acct, tx_id, ts, usd_recv FROM e WHERE usd_recv >= $min_usd),
o AS (SELECT src AS acct, tx_id, ts, day, usd_paid FROM e),
p AS (
    SELECT o.acct, o.day, i.tx_id AS in_id, o.tx_id AS out_id
    FROM i JOIN o
      ON o.acct = i.acct
     AND o.ts >= i.ts AND o.ts <= i.ts + to_hours(CAST($hours AS BIGINT))
     AND o.usd_paid >= $ratio * i.usd_recv AND o.usd_paid <= i.usd_recv)
SELECT acct, day, 'R2' AS rule_id, count(*)::DOUBLE AS score,
       list_sort(list_distinct(flatten(list([in_id, out_id])))) AS evidence
FROM p GROUP BY acct, day
HAVING count(*) >= $floor
