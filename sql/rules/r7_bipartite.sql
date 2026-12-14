-- R7 bipartite burst: senders that share >= 2 receivers with other senders in [d-$w+1, d].
-- Receivers with more than $hub_cap distinct senders in the window are ignored.
-- ponytail: hub cap bounds the receiver self-join (sum of deg^2); raise it if hubs matter.
-- Score: number of other senders sharing >= 2 receivers. Anchor: days the account sent.
-- Evidence: the sender's window payments to those shared receivers. Self-transfers excluded.
WITH e AS (SELECT tx_id, src, dst, day FROM tx_usd WHERE src <> dst),
d AS (SELECT DISTINCT day AS d FROM e),
we AS (SELECT DISTINCT d.d, e.src, e.dst FROM d JOIN e ON e.day BETWEEN d.d - CAST($w - 1 AS INTEGER) AND d.d),
rdeg AS (SELECT d, dst FROM we GROUP BY d, dst HAVING count(*) BETWEEN 2 AND $hub_cap),
we2 AS (SELECT we.* FROM we JOIN rdeg USING (d, dst)),
shared AS (SELECT a.d, a.src AS s, b.src AS s2, a.dst AS r
           FROM we2 a JOIN we2 b ON a.d = b.d AND a.dst = b.dst AND a.src <> b.src),
pairs AS (SELECT d, s, s2 FROM shared GROUP BY d, s, s2 HAVING count(*) >= 2),
anchor AS (SELECT DISTINCT src AS s, day AS d FROM e),
sc AS (SELECT p.d, p.s, count(*) AS score FROM pairs p JOIN anchor USING (d, s)
       GROUP BY p.d, p.s HAVING count(*) >= $floor),
recv AS (SELECT DISTINCT sh.d, sh.s, sh.r FROM shared sh JOIN pairs p USING (d, s, s2) JOIN sc USING (d, s))
SELECT sc.s AS acct, sc.d AS day, 'R7' AS rule_id, any_value(sc.score)::DOUBLE AS score,
       list(DISTINCT e.tx_id ORDER BY e.tx_id) AS evidence
FROM sc JOIN recv USING (d, s)
JOIN e ON e.src = sc.s AND e.dst = recv.r AND e.day BETWEEN sc.d - CAST($w - 1 AS INTEGER) AND sc.d
GROUP BY sc.s, sc.d
