"""Run each rule on the real DB; print runtime, peak RSS and hit counts (engineering check, not a result)."""
import os
import sys
import threading
import time

import psutil

from aml import db, fx, rules

peak = [0]


def _watch():
    p = psutil.Process(os.getpid())
    while True:
        peak[0] = max(peak[0], p.memory_info().rss)
        time.sleep(0.2)


def main(rule_ids):
    threading.Thread(target=_watch, daemon=True).start()
    con = db.connect()
    fx.build_fx(con)
    con.execute("""CREATE TABLE IF NOT EXISTS rule_hits
                   (acct VARCHAR, day DATE, rule_id VARCHAR, score DOUBLE, evidence BIGINT[])""")
    for rid in rule_ids:
        con.execute("DELETE FROM rule_hits WHERE rule_id = ?", [rid])
        sql = (rules.SQL_DIR / rules.FILES[rid]).read_text()
        peak[0] = 0
        t0 = time.time()
        (rules._run_r6 if rid == "R6" else rules._run)(con, sql, rules._params(rid))
        n = con.execute("SELECT count(*) FROM rule_hits WHERE rule_id = ?", [rid]).fetchone()[0]
        print(f"{rid}: {time.time() - t0:.0f}s peak RSS {peak[0] / 2**30:.2f} GB hits {n:,}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:] or rules.RULE_IDS)
