"""Run the full pipeline on a private Kaggle kernel (more RAM than the dev laptop) and fetch the outputs.

The kernel gets `git archive HEAD` (tracked files only) embedded as base64, installs the local package
versions, checks the dataset's sha256, then runs, in order:
  build_db -> aml.eval_rules (val) -> aml.model (val) -> aml.compare --split val (dry run, no test)
  -> aml.compare (THE single test read).
Before compare it checks that the validation outputs equal the committed ones (same tuned thresholds,
same selected configs, PR-AUC within 1e-4); if not, it stops without reading test.
The Kaggle token is read from KAGGLE_API_TOKEN or ~/.kaggle/access_token and never printed.

Usage: .venv/Scripts/python scripts/kaggle_run.py <kaggle-user>/<kernel-slug> [--push-only]
Outputs land in kaggle_out/ (gitignored); copy results/ and figures/ from there.
"""
import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = "https://www.kaggle.com/api/v1"
DATASET = "ealtman2019/ibm-transactions-for-anti-money-laundering-aml"
PINS = ["duckdb==1.5.6", "lightgbm==4.7.0", "pandas==2.3.3", "numpy==2.2.6", "pyarrow==25.0.1", "psutil"]

KERNEL = r'''
import base64, hashlib, io, json, os, shutil, subprocess, sys, tarfile
from pathlib import Path

def sh(*a, **k):
    print("+", " ".join(a), flush=True)
    subprocess.run(a, check=True, **k)

sh(sys.executable, "-m", "pip", "install", "-q", *PINS)
repo = Path("/kaggle/working/repo")
shutil.rmtree(repo, ignore_errors=True)
tarfile.open(fileobj=io.BytesIO(base64.b64decode(ARCHIVE))).extractall(repo)
sh(sys.executable, "-m", "pip", "install", "-q", "--no-deps", "-e", str(repo))
src = next(Path("/kaggle/input").rglob("HI-Small_Trans.csv")).parent
raw = repo / "data" / "raw"
raw.mkdir(parents=True, exist_ok=True)
for line in (repo / "checksums.sha256").read_text().split("\n"):
    if not line.strip():
        continue
    want, name = line.split()
    (raw / name).symlink_to(src / name)
    h = hashlib.sha256()
    with open(src / name, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    assert h.hexdigest() == want, f"sha256 mismatch: {name}"
    print("sha256 ok", name, flush=True)

committed = {p: json.loads((repo / "results" / p).read_text()) for p in ("rules_val.json", "models_val.json")}
env = {**os.environ, "AML_COMMIT": COMMIT, "AML_MEMORY_LIMIT": "16GB"}  # 7-day rule evidence lists > 1 GB
py = [sys.executable]
import atexit
atexit.register(lambda: shutil.rmtree(repo / "data", ignore_errors=True))
sh(*py, str(repo / "scripts" / "build_db.py"), cwd=repo, env=env)
sh(*py, "-m", "aml.eval_rules", cwd=repo, env=env, stdout=subprocess.DEVNULL)
sh(*py, "-m", "aml.model", cwd=repo, env=env, stdout=subprocess.DEVNULL)

new = {p: json.loads((repo / "results" / p).read_text()) for p in committed}
assert new["rules_val.json"]["thresholds"] == committed["rules_val.json"]["thresholds"], "val rule thresholds differ"
assert new["rules_val.json"]["account_metrics"] == committed["rules_val.json"]["account_metrics"], "val metrics differ"
for k in ("model_a", "model_b"):
    a, b = new["models_val.json"][k], committed["models_val.json"][k]
    assert a["params"] == b["params"], f"{k}: selected config differs"
    for x, y in zip(a["tried"], b["tried"]):
        assert abs(x["val_pr_auc"] - y["val_pr_auc"]) < 1e-4, f"{k}: val PR-AUC differs {x} {y}"
print("validation outputs match the committed ones", flush=True)
print(json.dumps({k: new["models_val.json"][k]["tried"] for k in ("model_a", "model_b")}), flush=True)

print(json.dumps({k: {"txn_threshold_kaggle": new["models_val.json"][k].get("txn_threshold"),
                      "txn_threshold_committed": committed["models_val.json"][k].get("txn_threshold")}
                  for k in ("model_b",)}), flush=True)
sh(*py, "-m", "aml.compare", "--split", "val", cwd=repo, env=env)
print("validation dry run of aml.compare OK", flush=True)
sh(*py, "-m", "aml.compare", "--no-rebuild", cwd=repo, env=env)
out = Path("/kaggle/working/out")
shutil.rmtree(out, ignore_errors=True)
shutil.copytree(repo / "results", out / "results")
shutil.copytree(repo / "figures", out / "figures")
shutil.copytree(repo / "data" / "dryrun", out / "dryrun")
shutil.rmtree(repo)
'''


def _token() -> str:
    tok = os.environ.get("KAGGLE_API_TOKEN")
    return tok or (Path.home() / ".kaggle" / "access_token").read_text().strip()


def _call(path, body=None):
    req = urllib.request.Request(API + path, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {_token()}", "Content-Type": "application/json"},
                                 method="GET" if body is None else "POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        sys.exit(f"Kaggle HTTP {e.code}: {e.read()[:300]!r}")


def kernel_text() -> tuple[str, str]:
    if subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.strip():
        sys.exit("working tree not clean: commit first, the kernel runs `git archive HEAD`")
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                            text=True).stdout.strip()
    tar = subprocess.run(["git", "archive", "--format=tar.gz", "HEAD"], cwd=ROOT, capture_output=True).stdout
    return (f"ARCHIVE = {base64.b64encode(tar).decode()!r}\nCOMMIT = {commit!r}\nPINS = {PINS!r}\n" + KERNEL), commit


def main(slug: str, push_only: bool = False, rerun: bool = False) -> None:
    if (ROOT / "results" / "compare_test.json").exists() and not rerun:
        sys.exit("results/compare_test.json exists: the test split was already read. A re-run is a "
                 "post-test deviation; pass --rerun only if that is intended and logged.")
    user, name = slug.split("/")
    text, commit = kernel_text()
    res = _call("/kernels/push", {"slug": slug, "newTitle": name, "text": text, "language": "python",
                                  "kernelType": "script", "isPrivate": True, "enableGpu": False, "enableTpu": False,
                                  "enableInternet": True, "datasetDataSources": [DATASET],
                                  "competitionDataSources": [], "kernelDataSources": [], "categoryIds": []})
    if res.get("hasError"):
        sys.exit(f"push failed: {res.get('error')}")
    print(f"pushed commit {commit} as {res.get('url')} (version {res.get('versionNumber')})", flush=True)
    if push_only:
        return
    while (st := _call(f"/kernels/status?userName={user}&kernelSlug={name}"))["status"] in ("queued", "running"):
        time.sleep(60)
    print("status:", st, flush=True)
    res = _call(f"/kernels/output?userName={user}&kernelSlug={name}")
    out = ROOT / "kaggle_out"
    out.mkdir(exist_ok=True)
    log = "".join(e.get("data", "") for e in json.loads(res.get("log") or "[]"))
    (out / "log.txt").write_text(log, encoding="utf-8")
    for f in res.get("files") or []:
        dest = out / f["fileName"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(f["url"], timeout=300) as r:
            dest.write_bytes(r.read())
    print(f"outputs in {out}; log tail:\n" + log[-2000:])


if __name__ == "__main__":
    main(sys.argv[1], "--push-only" in sys.argv, "--rerun" in sys.argv)
