-- Model A account-day features for ONE window of {w} days ending d (PREREGISTRATION_v1.1 section 1).
-- Rows: active account-days (account sent or received >= 1 non-self transaction on d).
-- Reads tx_usd and days only; every value uses transactions dated in [d-{w}+1, d]. Self-transfers excluded.
WITH e AS (
    SELECT tx_id, src, dst, day, ts, usd_paid, usd_recv, fmt, cur_paid <> cur_recv AS xccy
    FROM tx_usd WHERE src <> dst),
side AS (  -- one row per (account, side of a transaction)
    SELECT src AS acct, day, 1 AS is_out, usd_paid AS usd, fmt, xccy FROM e
    UNION ALL
    SELECT dst, day, 0, usd_recv, fmt, xccy FROM e),
daily AS (
    SELECT acct, day,
           sum(is_out) AS out_n, count(*) - sum(is_out) AS in_n,
           sum(usd) FILTER (is_out = 1) AS out_sum, sum(usd) FILTER (is_out = 0) AS in_sum,
           max(usd) FILTER (is_out = 1) AS out_mx, max(usd) FILTER (is_out = 0) AS in_mx,
           count(*) FILTER (fmt = 'Cash') AS cash_n, count(*) FILTER (fmt = 'Bitcoin') AS btc_n,
           count(*) FILTER (xccy) AS xccy_n, count(*) AS n
    FROM side GROUP BY acct, day),
win AS (
    SELECT acct, day,
           sum(out_n) OVER w AS out_cnt, sum(in_n) OVER w AS in_cnt,
           coalesce(sum(out_sum) OVER w, 0) AS out_usd_sum, coalesce(sum(in_sum) OVER w, 0) AS in_usd_sum,
           coalesce(max(out_mx) OVER w, 0) AS out_usd_max, coalesce(max(in_mx) OVER w, 0) AS in_usd_max,
           sum(cash_n) OVER w / sum(n) OVER w AS cash_share,
           sum(btc_n) OVER w / sum(n) OVER w AS bitcoin_share,
           sum(xccy_n) OVER w / sum(n) OVER w AS xccy_share
    FROM daily
    WINDOW w AS (PARTITION BY acct ORDER BY day RANGE BETWEEN INTERVAL {w1} DAY PRECEDING AND CURRENT ROW)),
edges AS (SELECT DISTINCT src, dst, day FROM e),
nsend AS (  -- distinct senders of every receiver, for every day d (needed for the 2-hop feature)
    SELECT ed.dst AS acct, dd.day, count(DISTINCT ed.src) AS n
    FROM days dd JOIN edges ed ON ed.day BETWEEN dd.day - {w1} AND dd.day GROUP BY 1, 2),
pairs AS (
    SELECT DISTINCT a.acct, a.day, ed.dst
    FROM daily a JOIN edges ed ON ed.src = a.acct AND ed.day BETWEEN a.day - {w1} AND a.day),
recv AS (
    SELECT p.acct, p.day, count(*) AS n_receivers, avg(ns.n) AS recv_mean_senders
    FROM pairs p JOIN nsend ns ON ns.acct = p.dst AND ns.day = p.day GROUP BY 1, 2),
gaps AS (  -- each outgoing tx with the account's latest incoming tx at or before it (same minute allowed)
    SELECT o.src AS acct, o.day AS oday, i.day AS iday, min(date_diff('minute', i.ts, o.ts)) AS g
    FROM e o ASOF JOIN (SELECT dst, ts, day FROM e) i ON o.src = i.dst AND o.ts >= i.ts
    GROUP BY 1, 2, 3),
turn AS (  -- both legs inside the window
    SELECT a.acct, a.day, min(g.g) AS t
    FROM daily a JOIN gaps g ON g.acct = a.acct AND g.oday BETWEEN a.day - {w1} AND a.day
                              AND g.iday >= a.day - {w1}
    GROUP BY 1, 2)
SELECT w.acct, w.day,
       w.out_cnt, w.in_cnt, w.out_usd_sum, w.in_usd_sum, w.out_usd_max, w.in_usd_max,
       coalesce(r.n_receivers, 0) AS n_receivers, coalesce(s.n, 0) AS n_senders,
       w.cash_share, w.bitcoin_share, w.xccy_share,
       t.t AS min_turnaround_min, r.recv_mean_senders
FROM win w
LEFT JOIN recv r USING (acct, day)
LEFT JOIN nsend s USING (acct, day)
LEFT JOIN turn t USING (acct, day)
