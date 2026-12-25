"""Step 8 pilot summary: per-run metrics, memory peaks, produce latency tail."""
import collections
import glob
import json
import os
import statistics

RES = os.path.expanduser("~/kbj-testbed/results")
P = f"{RES}/pilot"


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else None


runs = [l.rstrip("\n").split("\t") for l in open(f"{P}/runs.tsv")][1:]
print("## per run")
print("cell|rep|class|labels|first_point|ttd_ms|signals|affected|rollout_ms|pods_mixed_ms|lag_max|recovery|drain_s|reset_s|precheck_drift")
rows = []
for order, cell, rep, rc, d in runs:
    r = f"{RES}/{d}"
    o = json.load(open(f"{r}/oracle.json"))
    m = json.load(open(f"{r}/manifest.json"))
    det, mv = o["detection"], o["mixed_version"]
    sig = {k: v for k, v in det["signals"].items() if v is not None}
    pre = m.get("clock_precheck", {})
    rows.append((cell, int(rep), o, m))
    print("|".join(str(x) for x in [cell, rep, o["run_class"], json.dumps(o["labels"]), det["first_point"],
                                    det["ttd_ms"], json.dumps(sig), o["affected"], mv.get("rollout_ms"),
                                    mv.get("producer_pods_mixed_ms"), o["lag"]["max"],
                                    o["recovery"], o["drain"]["seconds"], m.get("reset_s"),
                                    pre.get("drift_ms", pre)]))
    if o.get("warnings"):
        print("   warnings:", o["warnings"])

print("\n## phase durations (s) per run")
for cell, rep, o, m in rows:
    ph = m["phases"]
    keys = list(ph)
    print(cell, rep, {f"{a}->{b}": round((ph[b] - ph[a]) / 1000, 1) for a, b in zip(keys, keys[1:])})

print("\n## signal ttd stats per cell (ms)")
by = collections.defaultdict(lambda: collections.defaultdict(list))
for cell, rep, o, m in rows:
    for k, v in o["detection"]["signals"].items():
        if v is not None:
            by[cell][k].append(v)
for cell, s in by.items():
    print(cell, {k: (min(v), max(v), len(v)) for k, v in s.items()})

print("\n## memory")
peak = collections.defaultdict(float)
tot = collections.defaultdict(float)


def mib(s):
    v = s.split("/")[0].strip()
    for u, f in (("GiB", 1024), ("MiB", 1), ("KiB", 1 / 1024), ("B", 1 / 1048576)):
        if v.endswith(u):
            return float(v[: -len(u)]) * f
    return 0.0


for line in open(f"{P}/docker-stats.jsonl"):
    j = json.loads(line)
    v = mib(j["MemUsage"])
    peak[j["Name"]] = max(peak[j["Name"]], v)
    tot[j["ts"]] += v
for k, v in sorted(peak.items(), key=lambda x: -x[1]):
    print(f"  {k}: {v:.0f} MiB")
print(f"  sum containers peak: {max(tot.values()):.0f} MiB, median {statistics.median(tot.values()):.0f}")
vm = [json.loads(l) for l in open(f"{P}/vm-mem.jsonl")]
print(f"  VM total {vm[0]['mem_total_kb']/1024:.0f} MiB, min available {min(v['mem_avail_kb'] for v in vm)/1024:.0f} MiB, "
      f"max used {max(v['mem_total_kb']-v['mem_avail_kb'] for v in vm)/1024:.0f} MiB")
print(f"  swap used start {(vm[0]['swap_total_kb']-vm[0]['swap_free_kb'])/1024:.0f} MiB, "
      f"max {max(v['swap_total_kb']-v['swap_free_kb'] for v in vm)/1024:.0f} MiB, end {(vm[-1]['swap_total_kb']-vm[-1]['swap_free_kb'])/1024:.0f} MiB")

print("\n## produce latency tail")
for cell in sorted({c for c, *_ in rows}):
    pm, slow, slow_age, n_age_known = [], [], [], 0
    for c, rep, o, m in rows:
        if c != cell:
            continue
        r = f"{RES}/{o['run_id']}"
        for f in glob.glob(f"{r}/logs/producer-*.log"):
            first = None
            for line in open(f):
                try:
                    j = json.loads(line)
                except ValueError:
                    continue
                first = first or j.get("ts")
                if j.get("event") == "produced":
                    pm.append(j["produce_ms"])
                    if j["produce_ms"] >= 900:
                        slow.append(j)
                        slow_age.append(j["ts"] - first)
    print(f"{cell}: n={len(pm)} p50={pct(pm,.5)} p99={pct(pm,.99)} p999={pct(pm,.999)} max={max(pm)} "
          f">=900ms: {len(slow)} ({100*len(slow)/len(pm):.2f}%)")
    if slow:
        print("   slow produce_ms:", sorted(s["produce_ms"] for s in slow)[:5], "...", sorted(s["produce_ms"] for s in slow)[-3:])
        print("   pod age at slow (s): min", min(slow_age) / 1000, "median", statistics.median(slow_age) / 1000)
        print("   db_ms of slow:", pct([s["db_ms"] for s in slow], .5), "max", max(s["db_ms"] for s in slow))
