-- R5 high-risk corridor: USD the sender moves on day d through Bitcoin, cross-currency payments,
-- or to a counterparty in a FATF-listed country ($high_risk; empty for HI-Small by construction,
-- kept as a documented stub). Self-transfers excluded.
WITH e AS (
    SELECT t.tx_id, t.src, t.day, t.usd_paid, t.fmt, t.cur_paid, t.cur_recv, a.country AS dst_country
    FROM tx_usd t LEFT JOIN accounts a ON a.acct = t.dst
    WHERE t.src <> t.dst),
r AS (
    SELECT * FROM e
    WHERE fmt = 'Bitcoin' OR cur_paid <> cur_recv
       OR coalesce(list_contains(CAST($high_risk AS VARCHAR[]), dst_country), false))
SELECT src AS acct, day, 'R5' AS rule_id, sum(usd_paid) AS score, list(tx_id ORDER BY tx_id) AS evidence
FROM r GROUP BY src, day
HAVING sum(usd_paid) >= $floor
