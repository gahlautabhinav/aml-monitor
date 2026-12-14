-- R6 round-trip / cycle, for ONE window ending $d (rules.py loops over days).
-- Input: temp table w6(tx_id, src, dst, ts, day, usd_paid) = non-self edges in [$d-$w+1, $d], already
-- pruned to edges whose sender has an inbound and whose receiver has an outbound edge (no cycle can
-- pass through the others). Simple cycles of length 2..4 (distinct nodes), hop times non-decreasing,
-- closing hop on day $d. Score per member: max over its cycles of the cycle's minimum hop USD.
WITH c2 AS (
    SELECT [e1.src, e1.dst] AS members, [e1.tx_id, e2.tx_id] AS txs, least(e1.usd_paid, e2.usd_paid) AS m
    FROM w6 e1 JOIN w6 e2 ON e2.src = e1.dst AND e2.dst = e1.src AND e2.ts >= e1.ts
    WHERE e2.day = $d),
c3 AS (
    SELECT [e1.src, e1.dst, e2.dst] AS members, [e1.tx_id, e2.tx_id, e3.tx_id] AS txs,
           least(e1.usd_paid, e2.usd_paid, e3.usd_paid) AS m
    FROM w6 e1
    JOIN w6 e2 ON e2.src = e1.dst AND e2.ts >= e1.ts AND e2.dst <> e1.src
    JOIN w6 e3 ON e3.src = e2.dst AND e3.dst = e1.src AND e3.ts >= e2.ts
    WHERE e3.day = $d),
l2 AS (  -- 2-hop paths a -> b -> c, a <> c
    SELECT e1.src AS a, e2.dst AS c, e1.dst AS b, e1.tx_id AS t1, e2.tx_id AS t2, e1.ts AS ts1, e2.ts AS ts2,
           least(e1.usd_paid, e2.usd_paid) AS m
    FROM w6 e1 JOIN w6 e2 ON e2.src = e1.dst AND e2.ts >= e1.ts AND e2.dst <> e1.src),
c4 AS (  -- a -> b -> c -> x -> a, all four distinct
    SELECT [p.a, p.b, p.c, q.b] AS members, [p.t1, p.t2, q.t1, q.t2] AS txs, least(p.m, q.m) AS m
    FROM l2 p JOIN l2 q ON q.a = p.c AND q.c = p.a AND q.ts1 >= p.ts2
    JOIN w6 last ON last.tx_id = q.t2
    WHERE last.day = $d AND q.b <> p.b),
cyc AS (
    SELECT DISTINCT ON (list_sort(txs)) members, list_sort(txs) AS txs, m
    FROM (SELECT * FROM c2 UNION ALL SELECT * FROM c3 UNION ALL SELECT * FROM c4)),
mem AS (SELECT unnest(members) AS acct, txs, m FROM cyc)
SELECT acct, CAST($d AS DATE) AS day, 'R6' AS rule_id, max(m) AS score,
       list_sort(list_distinct(flatten(list(txs)))) AS evidence
FROM mem GROUP BY acct
HAVING max(m) >= $floor
