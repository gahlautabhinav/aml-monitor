-- Implied USD rate per currency from the dataset's own cross-currency rows (synthetic amounts,
-- so external FX would misstate them). Direct X->USD median, else inverse of USD->X median.
-- ponytail: no Euro hop; every HI-Small currency pairs with USD directly. Add the hop if a
-- currency ever lacks a USD pair (build_fx raises then).
CREATE OR REPLACE TABLE fx AS
WITH direct AS (
    SELECT cur_paid AS cur, median(amt_recv / amt_paid) AS r
    FROM tx JOIN days USING (day)
    WHERE split = 'train' AND cur_recv = 'US Dollar' AND cur_paid <> 'US Dollar' AND amt_paid > 0 GROUP BY 1),
inverse AS (
    SELECT cur_recv AS cur, 1.0 / median(amt_recv / amt_paid) AS r
    FROM tx JOIN days USING (day)
    WHERE split = 'train' AND cur_paid = 'US Dollar' AND cur_recv <> 'US Dollar' AND amt_paid > 0 AND amt_recv > 0
    GROUP BY 1),
curs AS (SELECT cur_paid AS cur FROM tx UNION SELECT cur_recv FROM tx)
SELECT c.cur,
       CASE WHEN c.cur = 'US Dollar' THEN 1.0 ELSE coalesce(d.r, i.r) END AS usd_per_unit
FROM curs c LEFT JOIN direct d USING (cur) LEFT JOIN inverse i USING (cur);

CREATE OR REPLACE VIEW tx_usd AS
SELECT t.*, t.amt_paid * fp.usd_per_unit AS usd_paid, t.amt_recv * fr.usd_per_unit AS usd_recv
FROM tx t JOIN fx fp ON fp.cur = t.cur_paid JOIN fx fr ON fr.cur = t.cur_recv;
