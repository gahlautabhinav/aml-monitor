"""Tiny synthetic dataset in the three AMLworld file formats, with planted patterns.

Planted (all labelled 1 and listed in the patterns file):
- FAN-IN:      6 senders 004:FI1..FI6 -> 001:F1 on 2022-09-07
- CYCLE:       002:C1 -> 002:C2 -> 002:C3 -> 002:C1 on 2022-09-08
- STRUCTURING: 003:S1 sends 4 x $9,500 to 4 receivers on 2022-09-09
- STACK:       6:P1 -> 6:P2 twice, IDENTICAL rows (same minute and amount) on 2022-09-10,
               both listed -> exercises the duplicate-ordinal match
Rows are written in shuffled (not time) order, like the real CSV.
Also (labelled 0): a Rupee->USD pair, a Euro->USD pair, self-transfers,
and bank 10 spelled both '010' and '0010' (same bank: AMLworld pads bank ids inconsistently;
the accounts file stores them unpadded).
"""
import csv
import random
from pathlib import Path

TRANS_HEADER = ["Timestamp", "From Bank", "Account", "To Bank", "Account", "Amount Received",
                "Receiving Currency", "Amount Paid", "Payment Currency", "Payment Format", "Is Laundering"]
ACCT_HEADER = ["Bank Name", "Bank ID", "Account Number", "Entity ID", "Entity Name"]

BANK_COUNTRY = {"001": "US", "002": "UK", "003": "India", "004": "Portugal", "005": "US",
                "006": "Spain", "010": "Canada", "0010": "Canada", "020": "India"}


def _row(ts, fb, fa, tb, ta, amt, cur="US Dollar", fmt="ACH", label=0, amt_recv=None, cur_recv=None):
    return [ts, fb, fa, tb, ta, f"{amt_recv if amt_recv is not None else amt:.2f}", cur_recv or cur,
            f"{amt:.2f}", cur, fmt, str(label)]


def build_rows():
    rng = random.Random(0)
    background = [("020", f"B{i}") for i in range(20)]
    fmts = ["ACH", "Cheque", "Credit Card", "Cash", "Wire"]
    rows = []
    for day in range(1, 13):
        for _ in range(20):
            (fb, fa), (tb, ta) = rng.sample(background, 2)
            rows.append(_row(f"2022/09/{day:02d} {rng.randrange(24):02d}:{rng.randrange(60):02d}",
                             fb, fa, tb, ta, rng.uniform(100, 5000), fmt=rng.choice(fmts)))
    # cross-currency pairs (paid in X, received in USD) -> implied FX
    rows.append(_row("2022/09/02 10:00", "020", "B1", "020", "B2", 83000.0, cur="Indian Rupee",
                     amt_recv=1000.0, cur_recv="US Dollar"))
    rows.append(_row("2022/09/02 11:00", "020", "B3", "020", "B4", 1000.0, cur="Euro",
                     amt_recv=1100.0, cur_recv="US Dollar"))
    # self-transfers
    for d in (3, 7, 8):
        rows.append(_row(f"2022/09/{d:02d} 09:00", "005", "R1", "005", "R1", 2000.0, fmt="Reinvestment"))
    # leading-zero banks
    rows.append(_row("2022/09/04 12:00", "010", "X1", "0010", "X2", 700.0))
    rows.append(_row("2022/09/05 12:00", "0010", "X2", "010", "X1", 650.0))

    fan_in = [_row(f"2022/09/07 {h:02d}:15", "004", f"FI{h}", "001", "F1", 3000.0 + h, label=1)
              for h in range(1, 7)]
    cycle = [_row("2022/09/08 01:00", "002", "C1", "002", "C2", 5000.0, label=1),
             _row("2022/09/08 02:00", "002", "C2", "002", "C3", 4900.0, label=1),
             _row("2022/09/08 03:00", "002", "C3", "002", "C1", 4800.0, label=1)]
    struct = [_row(f"2022/09/09 {10 + i:02d}:00", "003", "S1", "020", f"B{i}", 9500.0, fmt="Cash", label=1)
              for i in range(4)]
    dup = [_row("2022/09/10 08:00", "006", "P1", "006", "P2", 1234.56, label=1) for _ in range(2)]
    rows += fan_in + cycle + struct + dup
    rng.shuffle(rows)
    attempts = [("FAN-IN", "Max 6-degree Fan-In", fan_in), ("CYCLE", "Max 3 hops", cycle),
                ("STRUCTURING", "Max 4 payments", struct), ("STACK", "Max 2 hops", dup)]
    return rows, attempts


def write_fixture(dirpath: Path) -> None:
    dirpath = Path(dirpath)
    dirpath.mkdir(parents=True, exist_ok=True)
    rows, attempts = build_rows()
    with open(dirpath / "HI-Small_Trans.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(TRANS_HEADER)
        w.writerows(rows)
    accts = sorted({(str(int(r[1])), r[2]) for r in rows} | {(str(int(r[3])), r[4]) for r in rows})
    country = {str(int(b)): c for b, c in BANK_COUNTRY.items()}
    with open(dirpath / "HI-Small_accounts.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(ACCT_HEADER)
        for i, (bank, acct) in enumerate(accts):
            name = "Bank of Springfield" if bank == "5" else f"{country[bank]} Bank #{bank}"
            w.writerow([name, bank, acct, f"E{i}", f"Corporation #{i}"])
    with open(dirpath / "HI-Small_Patterns.txt", "w", newline="") as f:
        for typ, desc, prow in attempts:
            f.write(f"BEGIN LAUNDERING ATTEMPT - {typ}:  {desc}\n")
            for r in prow:
                f.write(",".join(r) + "\n")
            f.write(f"END LAUNDERING ATTEMPT - {typ}\n\n")
