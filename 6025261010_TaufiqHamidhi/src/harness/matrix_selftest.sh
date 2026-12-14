#!/usr/bin/env bash
# Self-test of harness/matrix.py session handling without load: run.py is replaced by a stub that
# writes a manifest like run.py does and sleeps. Checks: completed runs are skipped on resume, STOP
# ends a session after the run in progress, Ctrl-C once waits for the run, Ctrl-C twice aborts it
# (incomplete folder, repeated next session), a refused clock precheck is retried and not counted,
# runs follow the global plan and carry the session_id.
set -uo pipefail
cd "$(dirname "$0")"
T=$(mktemp -d)
export KBJ_RESULTS_DIR=$T/results KBJ_RUN_SCRIPT=$T/stub_run.py KBJ_PRECHECK_RETRY_S=1 STUB_SLEEP=8
mkdir -p "$KBJ_RESULTS_DIR"
cat > "$KBJ_RUN_SCRIPT" <<'PY'
import argparse, json, os, sys, time
from datetime import datetime
from pathlib import Path
ap = argparse.ArgumentParser(); ap.add_argument("--cell"); ap.add_argument("--rep", type=int)
ap.add_argument("--dur", action="append", default=[]); a = ap.parse_args()
res = Path(os.environ["KBJ_RESULTS_DIR"])
flag = res / "REFUSE_ONCE"
if flag.exists():
    flag.unlink(); sys.exit("host clock unstable: drift 900 ms over 45 s")
out = res / f"{a.cell}.r{a.rep}.{datetime.now():%Y%m%d-%H%M%S%f}"; out.mkdir()
m = {"run_id": out.name, "cell": a.cell, "rep": a.rep, "session_id": os.environ.get("KBJ_SESSION_ID"),
     "complete": False}
(out / "manifest.json").write_text(json.dumps(m))
try:
    time.sleep(float(os.environ["STUB_SLEEP"]))
except KeyboardInterrupt:
    m["error"] = "KeyboardInterrupt"; (out / "manifest.json").write_text(json.dumps(m)); raise
m["complete"] = True; m["oracle"] = {"run_class": "stub"}; (out / "manifest.json").write_text(json.dumps(m))
PY
PY=../.venv/bin/python
M="$PY matrix.py --no-preflight"
fails=0
check() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; fails=$((fails + 1)); fi; }
done_n() { $M --status | sed -n 's/.*done: \([0-9]*\).*/\1/p'; }

$M --max-runs 2 > "$T/a.log"
check "A: two runs complete" '[ "$(done_n)" = 2 ]'

$M --max-runs 5 > "$T/b.log" & P=$!; sleep 5; touch "$KBJ_RESULTS_DIR/STOP"; wait $P
check "B: STOP ends the session after the run in progress" '[ "$(done_n)" = 3 ] && [ ! -e "$KBJ_RESULTS_DIR/STOP" ]'

$M --max-runs 5 > "$T/c.log" & P=$!; sleep 5; kill -INT $P; wait $P
check "C: one Ctrl-C waits for the run in progress" '[ "$(done_n)" = 4 ]'

$M --max-runs 5 > "$T/d.log" & P=$!; sleep 5; kill -INT $P; sleep 1; kill -INT $P; wait $P
check "D: two Ctrl-C abort the run, its folder stays incomplete" \
  '[ "$(done_n)" = 4 ] && $M --status | grep -q "incomplete matrix folders (1)"'
ABORTED=$(grep -h " start " "$T/d.log" | tail -1 | sed 's/.* start \(.*\) (~.*/\1/')

touch "$KBJ_RESULTS_DIR/REFUSE_ONCE"
$M --max-runs 1 > "$T/e.log"
check "E: refused precheck retried, not counted; the aborted run is repeated first" \
  'grep -q "clock precheck refused" "$T/e.log" && [ "$(done_n)" = 5 ] && grep -q "end $ABORTED: rc=0 complete=True" "$T/e.log"'

check "F: runs follow the global plan and carry the session_id" '$PY - <<"EOF"
import json, os, sys
from pathlib import Path
sys.path.insert(0, ".")
from common import load_config
from matrix import plan
res = Path(os.environ["KBJ_RESULTS_DIR"])
done = [l.split("\t") for l in (res / "matrix" / "runs.tsv").read_text().splitlines()[1:] if l.split("\t")[6] == "True"]
expected = [(c, r) for c, r, _ in plan(load_config())[:5]]
assert [(d[2], int(d[3])) for d in done] == expected, (done, expected)
for m in res.glob("*/manifest.json"):
    assert json.loads(m.read_text())["session_id"], m
EOF'

echo "--- session E log"; cat "$T/e.log"
echo "failures: $fails  (scratch: $T)"
exit $fails
