"""Confirmation runs of the pre-deploy registration arm (DECISIONS.md 2026-11-22).

Runs every `.ci` cell of scenarios/cells.yaml for reps 1-3, in one random order (seed from config),
with the default durations of harness/config.yaml. Runs that already have a complete manifest are
skipped, so the script can be restarted. A refused clock precheck (no run folder created) is retried
after 60 s, at most 30 times in a row; any other failure stops the script. The runs carry no session_id, so harness/analyze.py (matrix) ignores them.

    cd harness && ../.venv/bin/python confirm_ci.py
"""

from __future__ import annotations

import json
import random
import subprocess
import sys
import time

from common import ROOT, load_config, log
from run import RESULTS, all_cells, load_catalogue

REPS = (1, 2, 3)


def done(cell: str, rep: int) -> bool:
    for m in RESULTS.glob(f"{cell}.r{rep}.*/manifest.json"):
        if json.loads(m.read_text(encoding="utf-8")).get("complete"):
            return True
    return False


def main() -> None:
    cfg = load_config()
    cells = [c["id"] for c in all_cells(load_catalogue()) if c.get("register") == "ci"]
    runs = [(c, r) for c in cells for r in REPS]
    random.Random(cfg["seed"]).shuffle(runs)
    log("confirm_ci_start", runs=len(runs), order=[f"{c}:r{r}" for c, r in runs])
    for i, (cell, rep) in enumerate(runs, 1):
        if done(cell, rep):
            log("confirm_ci_skip", n=i, cell=cell, rep=rep)
            continue
        for attempt in range(1, 31):
            log("confirm_ci_run", n=i, cell=cell, rep=rep, attempt=attempt)
            before = set(RESULTS.glob(f"{cell}.r{rep}.*"))
            rc = subprocess.call([sys.executable, str(ROOT / "harness" / "run.py"), "--cell", cell, "--rep", str(rep)],
                                 cwd=ROOT / "harness")
            if rc == 0 or done(cell, rep):
                log("confirm_ci_done", n=i, cell=cell, rep=rep, rc=rc)
                break
            if set(RESULTS.glob(f"{cell}.r{rep}.*")) - before:
                # The run started (folder created) and failed: stop and leave the folder for diagnosis.
                sys.exit(f"run failed: {cell} r{rep} rc={rc}")
            log("confirm_ci_precheck_refused", n=i, cell=cell, rep=rep, rc=rc)  # refused before starting
            time.sleep(60)
        else:
            sys.exit(f"giving up on {cell} r{rep}")
    log("confirm_ci_end")


if __name__ == "__main__":
    main()
