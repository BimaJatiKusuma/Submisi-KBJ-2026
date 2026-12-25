"""Full matrix (CLAUDE.md section 8, step 9): 86 cells x 3 reps = 258 runs in one random order
(seed from config.yaml), run in sessions that can stop and resume at any point.

A run counts as done when a results folder holds a manifest with "complete": true and a session_id;
runs from before the matrix (step 5, pilot) have none and are not counted. Every session takes the
next runs of the same global order, so session effects spread over all cells (DECISIONS.md 2026-11-10).

Usage:
    .venv/bin/python harness/matrix.py --status
    .venv/bin/python harness/matrix.py --hours 10      # one session; stops before overrunning
    touch results/STOP                                  # stop after the run in progress
Ctrl-C once: stop after the run in progress. Twice: abort that run too (its folder stays incomplete
and the run is repeated in the next session).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from common import ROOT, load_config, now_ms
from run import RESULTS, all_cells, load_catalogue

REPS = (1, 2, 3)
MAX_CONSECUTIVE_FAILURES = 3
PRECHECK_REFUSED = "host clock unstable"
# A refused clock precheck creates no run folder and is not a failure: wait and try again, and end
# the session only if the host clock stays unstable this long.
PRECHECK_RETRY_S = int(os.environ.get("KBJ_PRECHECK_RETRY_S") or 60)
PRECHECK_GIVE_UP_S = 30 * 60
# Self-test only (harness/matrix_selftest.sh): a stand-in for run.py that writes a manifest and waits.
RUN_SCRIPT = Path(os.environ.get("KBJ_RUN_SCRIPT") or ROOT / "harness" / "run.py")


def plan(cfg: dict) -> list[tuple[str, int, dict]]:
    # Explicit extra cells (baseline checks, pre-deploy registration arm) are not part of the 86.
    cells = [c for c in all_cells(load_catalogue()) if c["group"] != "baseline" and not c.get("extra")]
    runs = [(c["id"], rep, c) for c in cells for rep in REPS]
    random.Random(cfg["seed"]).shuffle(runs)
    return runs


def estimate_s(cfg: dict, cell: dict, durations: dict) -> float:
    """Expected wall time of one run, from the pilot: precheck + ~20 s reset + warm-up + observe +
    ~5 s snapshot; a retry cell holds its partition, so its drain always runs to the limit."""
    drain = durations["drain_max"] if cell.get("error_policy") == "retry" else 5
    return cfg["guards"]["precheck_s"] + 20 + durations["warmup"] + durations["observe"] + 5 + drain


def scan(results: Path) -> dict[tuple[str, int], list[dict]]:
    """Every run folder with a manifest, by (cell, rep)."""
    found: dict[tuple[str, int], list[dict]] = {}
    for m in results.glob("*/manifest.json"):
        try:
            man = json.loads(m.read_text(encoding="utf-8"))
        except ValueError:
            continue
        found.setdefault((man["cell"], man["rep"]), []).append({
            "dir": m.parent.name, "complete": bool(man.get("complete")), "session_id": man.get("session_id"),
            "run_class": (man.get("oracle") or {}).get("run_class"), "error": man.get("error")})
    return found


def is_done(entries: list[dict]) -> bool:
    return any(e["complete"] and e["session_id"] for e in entries)


def status(cfg: dict, runs: list, durations: dict) -> None:
    found = scan(RESULTS)
    done = [r for r in runs if is_done(found.get((r[0], r[1]), []))]
    todo = [r for r in runs if not is_done(found.get((r[0], r[1]), []))]
    left_s = sum(estimate_s(cfg, c, durations) for _, _, c in todo)
    sessions: dict[str, int] = {}
    incomplete, ignored = [], 0
    for (cell, rep), entries in found.items():
        for e in entries:
            if e["session_id"] is None:
                ignored += 1
            elif e["complete"]:
                sessions[e["session_id"]] = sessions.get(e["session_id"], 0) + 1
            else:
                incomplete.append(f"{e['dir']}  ({e['error'] or 'no error recorded'})")
    print(f"runs: {len(runs)}   done: {len(done)}   left: {len(todo)}   est. left: {left_s / 3600:.1f} h")
    print(f"complete runs per session: {sessions or '-'}")
    print(f"folders without session_id (step 5 / pilot / dry runs, not counted): {ignored}")
    if incomplete:
        print(f"incomplete matrix folders ({len(incomplete)}), repeated in a later session:")
        for line in incomplete:
            print(f"  {line}")
    if todo:
        print(f"next: {todo[0][0]} r{todo[0][1]}")


def main() -> None:
    cfg = load_config()
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true", help="print progress and exit")
    ap.add_argument("--hours", type=float, help="session length; no run is started that would end later")
    ap.add_argument("--max-runs", type=int, help="stop after this many runs in this session")
    ap.add_argument("--dur", action="append", default=[], metavar="NAME=SECONDS",
                    help="passed to run.py (dry run of the runner only, not for the matrix)")
    ap.add_argument("--no-preflight", action="store_true")
    args = ap.parse_args()

    durations = dict(cfg["durations_s"])
    for o in args.dur:
        name, value = o.split("=", 1)
        durations[name] = float(value)
    runs = plan(cfg)
    if args.status:
        status(cfg, runs, durations)
        return

    session = f"s{datetime.now():%Y%m%d-%H%M%S}"
    mdir = RESULTS / "matrix"
    (mdir / "logs").mkdir(parents=True, exist_ok=True)
    session_log = open(mdir / f"session-{session}.log", "a", encoding="utf-8")
    tsv = mdir / "runs.tsv"
    if not tsv.exists():
        tsv.write_text("session\torder\tcell\trep\trc\tdir\tcomplete\trun_class\tseconds\n", encoding="utf-8")

    def say(msg: str) -> None:
        line = f"{datetime.now():%Y-%m-%d %H:%M:%S} [{session}] {msg}"
        print(line, flush=True)
        session_log.write(line + "\n")
        session_log.flush()

    stop = {"requested": None, "child": None}

    def on_signal(signum, _frame) -> None:
        if stop["requested"] is None:
            stop["requested"] = signal.Signals(signum).name
            say(f"{stop['requested']}: stopping after the run in progress (Ctrl-C again to abort it)")
        elif stop["child"] and stop["child"].poll() is None:
            say("second signal: aborting the run in progress")
            os.killpg(stop["child"].pid, signal.SIGINT)

    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)

    if not args.no_preflight:
        say("preflight")
        if subprocess.run(["bash", str(ROOT / "infra" / "preflight.sh")]).returncode != 0:
            say("preflight failed: session not started")
            sys.exit(2)

    deadline = time.monotonic() + args.hours * 3600 if args.hours else None
    stop_file = RESULTS / "STOP"
    started, failures, refused_since = 0, 0, None
    say(f"session start: hours={args.hours} max_runs={args.max_runs} results={RESULTS}")
    while True:
        found = scan(RESULTS)
        todo = [(i, r) for i, r in enumerate(runs, 1) if not is_done(found.get((r[0], r[1]), []))]
        if not todo:
            say("matrix complete: every run has a complete manifest")
            break
        order, (cell_id, rep, cell) = todo[0]
        est = estimate_s(cfg, cell, durations)
        if stop["requested"]:
            break
        if stop_file.exists():
            stop_file.unlink()
            say("STOP file found and removed: session ends")
            break
        if args.max_runs is not None and started >= args.max_runs:
            say(f"max runs reached ({started})")
            break
        if deadline is not None and time.monotonic() + est > deadline:
            say(f"session time used up (next run needs ~{est / 60:.0f} min)")
            break

        started += 1
        say(f"[{order}/{len(runs)}] start {cell_id} r{rep} (~{est / 60:.0f} min, {len(todo)} left)")
        before = {e["dir"] for e in found.get((cell_id, rep), [])}
        t0 = now_ms()
        log_path = mdir / "logs" / f"{order:03d}-{cell_id}.r{rep}.{session}.log"
        with open(log_path, "w", encoding="utf-8") as lf:
            # Own session: a Ctrl-C in the terminal reaches matrix.py only, not the run in progress.
            child = subprocess.Popen(
                [sys.executable, str(RUN_SCRIPT), "--cell", cell_id, "--rep", str(rep)]
                + [a for o in args.dur for a in ("--dur", o)],
                cwd=ROOT / "harness", stdout=lf, stderr=subprocess.STDOUT, start_new_session=True,
                env={**os.environ, "KBJ_SESSION_ID": session, "KBJ_RESULTS_DIR": str(RESULTS)})
            stop["child"] = child
            while child.poll() is None:
                try:
                    child.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    pass
            stop["child"] = None
        rc = child.returncode
        new = [e for e in scan(RESULTS).get((cell_id, rep), []) if e["dir"] not in before]
        entry = new[-1] if new else {"dir": "", "complete": False, "run_class": None}
        seconds = round((now_ms() - t0) / 1000)
        with open(tsv, "a", encoding="utf-8") as f:
            f.write("\t".join(str(x) for x in [session, order, cell_id, rep, rc, entry["dir"], entry["complete"],
                                                entry["run_class"] or "", seconds]) + "\n")
        say(f"[{order}/{len(runs)}] end {cell_id} r{rep}: rc={rc} complete={entry['complete']} "
            f"class={entry['run_class']} {seconds} s")

        if rc == 0 and entry["complete"]:
            failures, refused_since = 0, None
            continue
        tail = log_path.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-1:] or [""]
        if not new and PRECHECK_REFUSED in tail[0]:
            started -= 1
            refused_since = refused_since or time.monotonic()
            waited = time.monotonic() - refused_since
            if waited >= PRECHECK_GIVE_UP_S:
                say(f"host clock unstable for {waited / 60:.0f} min: session stops ({tail[0][:200]})")
                sys.exit(1)
            say(f"clock precheck refused the run ({tail[0][:120]}): retry in {PRECHECK_RETRY_S} s")
            for _ in range(PRECHECK_RETRY_S):
                if stop["requested"]:
                    break
                time.sleep(1)
            continue
        failures += 1
        say(f"run failed ({failures} in a row): {tail[0][:300]}")
        if failures >= MAX_CONSECUTIVE_FAILURES:
            say(f"{failures} failures in a row: session stops, check {log_path}")
            sys.exit(1)

    say(f"session end: {started} run(s) started")
    session_log.close()


if __name__ == "__main__":
    main()
