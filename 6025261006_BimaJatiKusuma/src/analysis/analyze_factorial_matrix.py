#!/usr/bin/env python3
"""
5-Way Factorial Statistical Analysis Suite (2x2 + 1 Design)
Computes rigorous parametric & non-parametric statistics across all 5 campaigns (175 raw trials):
- Campaign 0: Smoketest
- Campaign 1: Batch Ablation (LAN & WAN)
- Campaign 2: Factorial LAN Baseline (B=500, N=3)
- Campaign 3: WAN Spectrum (4G LTE, 3G Degraded, Satellite LEO; B=500, N=3)
- Campaign 4: Workload Robustness (default, random, reverse; B=500, N=2)

Performs:
- Within-transport serialization isolation (MQTT_JSON vs MQTT_PROTO, REST_JSON vs REST_PROTO)
- Across-transport framing isolation (MQTT_PROTO vs REST_PROTO vs GRPC_PROTO via One-Way ANOVA)
- Pooled JSON vs Protobuf Welch's t-test, Mann-Whitney U, Cliff's delta
- 100ms high-frequency percentile profiling (p50, p95, p99 CPU & RAM)
Exports results to <output-dir>/factorial_statistical_analysis.json and prints summary tables.
"""

import argparse
import json
import math
import os
import sys

import numpy as np
import pandas as pd
from scipy import stats

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from paths import DEFAULT_OUTPUT_DIR, resolve_data_file, resolve_timeseries_file

PROTO_ORDER = ["MQTT_JSON", "MQTT_PROTO", "REST_JSON", "REST_PROTO", "GRPC_PROTO"]
SYNCED_BEFORE_P3_DEFAULT = 90850.0
P3_WINDOW_S = 120.0


def cliffs_delta(x, y):
    if len(x) == 0 or len(y) == 0:
        return 0.0
    gt = sum(1 for xi in x for yi in y if xi > yi)
    lt = sum(1 for xi in x for yi in y if xi < yi)
    return (gt - lt) / float(len(x) * len(y))


def compare_two_groups(x, y):
    x = [float(v) for v in x]
    y = [float(v) for v in y]
    mx = float(np.mean(x))
    my = float(np.mean(y))
    sx = float(np.std(x, ddof=1)) if len(x) > 1 else 0.0
    sy = float(np.std(y, ddof=1)) if len(y) > 1 else 0.0
    diff_pct = ((my - mx) / mx * 100.0) if mx != 0 else 0.0
    if len(x) >= 2 and len(y) >= 2 and (sx > 0 or sy > 0):
        t_stat, p_val = stats.ttest_ind(x, y, equal_var=False)
        u_stat, u_p = stats.mannwhitneyu(x, y, alternative="two-sided")
    else:
        t_stat, p_val, u_stat, u_p = 0.0, 1.0, 0.0, 1.0
    delta = cliffs_delta(y, x)
    return {
        "group_a_mean": round(mx, 4),
        "group_a_sd": round(sx, 4),
        "group_b_mean": round(my, 4),
        "group_b_sd": round(sy, 4),
        "diff_b_vs_a_pct": round(diff_pct, 2),
        "welch_t": None if math.isnan(float(t_stat)) else round(float(t_stat), 4),
        "welch_p": None if math.isnan(float(p_val)) else float(f"{float(p_val):.6g}"),
        "mannwhitney_p": None if math.isnan(float(u_p)) else float(f"{float(u_p):.6g}"),
        "cliffs_delta": round(float(delta), 4),
    }


def analyze_regime(raw_csv_path, regime_name, is_wan_120s=False):
    if not raw_csv_path or not os.path.exists(raw_csv_path):
        return None
    df = pd.read_csv(raw_csv_path)

    # Compute effective Phase-3 sync throughput accurately when capped at 120s
    eff_rates = []
    for _, r in df.iterrows():
        if bool(r["recovered_within_phase3"]):
            eff_rates.append(float(r["drain_throughput_rows_per_s"]))
        elif is_wan_120s:
            eff_rates.append(max(0.0, float(r["total_synced_rows"]) - SYNCED_BEFORE_P3_DEFAULT) / P3_WINDOW_S)
        else:
            eff_rates.append(float(r["drain_throughput_rows_per_s"]))
    df["effective_p3_sync_rate"] = eff_rates

    per_proto = {}
    for p in PROTO_ORDER:
        sub = df[df["protocol"] == p]
        if sub.empty:
            continue
        rec_rate = float(sub["recovered_within_phase3"].mean() * 100.0)
        lat_m = float(sub["recovery_latency_s"].mean())
        lat_s = float(sub["recovery_latency_s"].std(ddof=1)) if len(sub) > 1 else 0.0
        cv_lat = (lat_s / lat_m * 100.0) if lat_m > 0 else 0.0
        io_ms = (sub["avg_sql_read_ms"] + sub["avg_sql_update_ms"]).mean()
        tot_ms = sub["avg_batch_total_ms"].mean()
        net_ms = sub["avg_network_rtt_ms"].mean()
        ser_ms = sub["avg_serialize_ms"].mean()
        pay_mb = sub["total_payload_mb"].mean()
        wire_mb = sub["total_wire_mb"].mean()
        per_proto[p] = {
            "trials": int(len(sub)),
            "recovery_success_pct": round(rec_rate, 1),
            "recovery_latency_s": {"mean": round(lat_m, 4), "sd": round(lat_s, 4), "cv_pct": round(cv_lat, 2)},
            "csv_drain_throughput_rps": {
                "mean": round(float(sub["drain_throughput_rows_per_s"].mean()), 2),
                "sd": round(float(sub["drain_throughput_rows_per_s"].std(ddof=1)) if len(sub) > 1 else 0.0, 2),
            },
            "effective_p3_sync_rate_rps": {
                "mean": round(float(sub["effective_p3_sync_rate"].mean()), 2),
                "sd": round(float(sub["effective_p3_sync_rate"].std(ddof=1)) if len(sub) > 1 else 0.0, 2),
            },
            "final_pending_rows_mean": round(float(sub["final_pending_rows"].mean()), 1),
            "total_wire_mb_mean": round(float(wire_mb), 3),
            "total_payload_mb_mean": round(float(pay_mb), 3),
            "goodput_pct": round(float(pay_mb / wire_mb * 100.0) if wire_mb > 0 else 0.0, 2),
            "bytes_per_row_wire_mean": round(float(sub["bytes_per_row_wire"].mean()), 2),
            "avg_cpu_drain_pct_mean": round(float(sub["avg_cpu_drain_pct"].mean()), 2),
            "peak_cpu_pct_mean": round(float(sub["peak_cpu_pct"].mean()), 2),
            "peak_ram_mb_mean": round(float(sub["peak_ram_mb"].mean()), 3),
            "micro_latency_ms": {
                "sql_read": round(float(sub["avg_sql_read_ms"].mean()), 3),
                "serialize": round(float(ser_ms), 3),
                "network_rtt": round(float(net_ms), 3),
                "sql_update": round(float(sub["avg_sql_update_ms"].mean()), 3),
                "batch_total": round(float(tot_ms), 3),
                "io_share_pct": round(float(io_ms / tot_ms * 100.0) if tot_ms > 0 else 0.0, 2),
                "net_share_pct": round(float(net_ms / tot_ms * 100.0) if tot_ms > 0 else 0.0, 2),
            },
        }

    # Factorial pairwise & pooled tests
    comparisons = {}
    pairs = [
        ("MQTT_JSON_vs_MQTT_PROTO", "MQTT_JSON", "MQTT_PROTO"),
        ("REST_JSON_vs_REST_PROTO", "REST_JSON", "REST_PROTO"),
        ("MQTT_JSON_vs_GRPC_PROTO", "MQTT_JSON", "GRPC_PROTO"),
        ("MQTT_PROTO_vs_GRPC_PROTO", "MQTT_PROTO", "GRPC_PROTO"),
        ("REST_PROTO_vs_GRPC_PROTO", "REST_PROTO", "GRPC_PROTO"),
    ]
    for cname, pa, pb in pairs:
        sa = df[df["protocol"] == pa]
        sb = df[df["protocol"] == pb]
        if not sa.empty and not sb.empty:
            comparisons[cname] = {
                "recovery_latency_s": compare_two_groups(sa["recovery_latency_s"], sb["recovery_latency_s"]),
                "effective_p3_sync_rate": compare_two_groups(sa["effective_p3_sync_rate"], sb["effective_p3_sync_rate"]),
                "total_wire_mb": compare_two_groups(sa["total_wire_mb"], sb["total_wire_mb"]),
                "avg_serialize_ms": compare_two_groups(sa["avg_serialize_ms"], sb["avg_serialize_ms"]),
                "avg_network_rtt_ms": compare_two_groups(sa["avg_network_rtt_ms"], sb["avg_network_rtt_ms"]),
            }

    # Pooled JSON vs Protobuf comparison
    s_json = df[df["protocol"].isin(["MQTT_JSON", "REST_JSON"])]
    s_proto = df[df["protocol"].isin(["MQTT_PROTO", "REST_PROTO", "GRPC_PROTO"])]
    if not s_json.empty and not s_proto.empty:
        comparisons["POOLED_JSON_vs_PROTOBUF"] = {
            "recovery_latency_s": compare_two_groups(s_json["recovery_latency_s"], s_proto["recovery_latency_s"]),
            "effective_p3_sync_rate": compare_two_groups(s_json["effective_p3_sync_rate"], s_proto["effective_p3_sync_rate"]),
            "bytes_per_row_wire": compare_two_groups(s_json["bytes_per_row_wire"], s_proto["bytes_per_row_wire"]),
        }

    # 3-Way ANOVA across Protobuf Transports (MQTT_PROTO vs REST_PROTO vs GRPC_PROTO)
    g_m = df[df["protocol"] == "MQTT_PROTO"]["effective_p3_sync_rate"].values
    g_r = df[df["protocol"] == "REST_PROTO"]["effective_p3_sync_rate"].values
    g_g = df[df["protocol"] == "GRPC_PROTO"]["effective_p3_sync_rate"].values
    if len(g_m) >= 2 and len(g_r) >= 2 and len(g_g) >= 2:
        f_tp, p_tp = stats.f_oneway(g_m, g_r, g_g)
        l_m = df[df["protocol"] == "MQTT_PROTO"]["recovery_latency_s"].values
        l_r = df[df["protocol"] == "REST_PROTO"]["recovery_latency_s"].values
        l_g = df[df["protocol"] == "GRPC_PROTO"]["recovery_latency_s"].values
        f_lt, p_lt = stats.f_oneway(l_m, l_r, l_g)
        comparisons["PROTOBUF_TRANSPORTS_ANOVA"] = {
            "throughput_F": None if math.isnan(float(f_tp)) else round(float(f_tp), 4),
            "throughput_p": None if math.isnan(float(p_tp)) else float(f"{float(p_tp):.6g}"),
            "latency_F": None if math.isnan(float(f_lt)) else round(float(f_lt), 4),
            "latency_p": None if math.isnan(float(p_lt)) else float(f"{float(p_lt):.6g}"),
        }

    return {"regime": regime_name, "total_trials": int(len(df)), "protocols": per_proto, "comparisons": comparisons}


def analyze_100ms_timeseries(data_dir=None):
    """Computes p50/p95/p99 CPU & RAM stats across preserved 5-way timeseries logs."""
    out = {}
    for label, pattern_fmt in [
        ("workload_reverse_4g_t1", "timeseries_{p}_b500_reverse_t1.csv"),
        ("workload_default_4g_t1", "timeseries_{p}_b500_default_t1.csv"),
        ("wan_satellite_t3", "timeseries_{p}_b500_default_t3.csv"),
    ]:
        res_p = {}
        for p in PROTO_ORDER:
            path = resolve_timeseries_file(pattern_fmt.format(p=p), data_dir=data_dir)
            if not path:
                continue
            ts = pd.read_csv(path)
            p1 = ts[ts["phase"] == "PHASE1_NORMAL"]
            p3 = ts[ts["phase"] == "PHASE3_RECOVERY"]
            res_p[p] = {
                "samples_p3": int(len(p3)),
                "p1_cpu_mean": round(float(p1["cpu_pct"].mean()), 2) if len(p1) else 0.0,
                "p3_cpu_mean": round(float(p3["cpu_pct"].mean()), 2) if len(p3) else 0.0,
                "p3_cpu_p50_p95_p99": [round(float(v), 2) for v in np.percentile(p3["cpu_pct"], [50, 95, 99])] if len(p3) else [],
                "p3_ram_p50_p95_p99": [round(float(v), 2) for v in np.percentile(p3["ram_mb"], [50, 95, 99])] if len(p3) else [],
                "peak_cgroup_mem_mb": round(float(ts["cgroup_mem_mb"].max()), 2),
            }
        if res_p:
            out[label] = res_p
    return out


def main():
    parser = argparse.ArgumentParser(description="5-Way Factorial Statistical Analysis Suite")
    parser.add_argument("--data-dir", type=str, default=None, help="Directory containing raw_results_*.csv and timeseries/")
    parser.add_argument("--output-dir", type=str, default=DEFAULT_OUTPUT_DIR, help="Output directory for statistical JSON")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)
    report = {
        "total_matrix_runs_verified": 0,
        "campaigns": {},
    }

    # Campaign 0: Smoketest
    c0_path = resolve_data_file("raw_results_smoketest_matrix.csv", data_dir=args.data_dir)
    c0 = analyze_regime(c0_path, "Smoketest (LAN, B=500)")
    if c0:
        report["campaigns"]["smoketest"] = c0
        report["total_matrix_runs_verified"] += c0["total_trials"]

    # Campaign 1: Batch Ablation (LAN & WAN)
    batch_report = {}
    for link_tag, fname in [
        ("LAN", "raw_results_matrix_batch_sensitivity_lan.csv"),
        ("WAN_4G", "raw_results_matrix_batch_sensitivity_wan.csv"),
    ]:
        path = resolve_data_file(fname, data_dir=args.data_dir)
        if path and os.path.exists(path):
            df_b = pd.read_csv(path)
            report["total_matrix_runs_verified"] += int(len(df_b))
            by_b = {}
            for b in sorted(df_b["batch_size"].unique()):
                sub_b = df_b[df_b["batch_size"] == b]
                p_stats = {}
                for p in PROTO_ORDER:
                    sp = sub_b[sub_b["protocol"] == p]
                    p_stats[p] = {
                        "recovery_latency_s_mean": round(float(sp["recovery_latency_s"].mean()), 4),
                        "drain_throughput_rps_mean": round(float(sp["drain_throughput_rows_per_s"].mean()), 1),
                        "peak_cpu_pct_mean": round(float(sp["peak_cpu_pct"].mean()), 2),
                        "avg_cpu_drain_pct_mean": round(float(sp["avg_cpu_drain_pct"].mean()), 2),
                        "total_wire_mb_mean": round(float(sp["total_wire_mb"].mean()), 3),
                    }
                by_b[str(int(b))] = p_stats
            batch_report[link_tag] = {"total_trials": int(len(df_b)), "by_batch_size": by_b}
    report["campaigns"]["batch_ablation"] = batch_report

    # Campaign 2: Factorial LAN Main
    c2_path = resolve_data_file("raw_results_matrix_lan_main.csv", data_dir=args.data_dir)
    c2 = analyze_regime(c2_path, "LAN Main (Uncapped, B=500, N=3)")
    if c2:
        report["campaigns"]["baseline_lan"] = c2
        report["total_matrix_runs_verified"] += c2["total_trials"]

    # Campaign 3: WAN Spectrum
    wan_rep = {}
    for tag, fname in [
        ("4G_LTE", "raw_results_matrix_wan_4g.csv"),
        ("3G_DEGRADED", "raw_results_matrix_wan_3g.csv"),
        ("SATELLITE_LEO", "raw_results_matrix_wan_sat.csv"),
    ]:
        rpath = resolve_data_file(fname, data_dir=args.data_dir)
        cw = analyze_regime(rpath, f"WAN {tag} (B=500, N=3)", is_wan_120s=True)
        if cw:
            wan_rep[tag] = cw
            report["total_matrix_runs_verified"] += cw["total_trials"]
    report["campaigns"]["wan_spectrum"] = wan_rep

    # Campaign 4: Workload Robustness
    rob_path = resolve_data_file("raw_results_matrix_workload_robustness.csv", data_dir=args.data_dir)
    if rob_path and os.path.exists(rob_path):
        df_r = pd.read_csv(rob_path)
        report["total_matrix_runs_verified"] += int(len(df_r))
        by_seq = {}
        for seq in ["default", "random", "reverse"]:
            sub_s = df_r[df_r["sequence_order"] == seq]
            seq_stats = {}
            for p in PROTO_ORDER:
                sp = sub_s[sub_s["protocol"] == p]
                seq_stats[p] = {
                    "backlog_mean": round(float(sp["backlog_at_recovery_start"].mean()), 0),
                    "recovery_latency_s_mean": round(float(sp["recovery_latency_s"].mean()), 4),
                    "recovery_latency_s_sd": round(float(sp["recovery_latency_s"].std(ddof=1)), 4),
                    "drain_throughput_rps_mean": round(float(sp["drain_throughput_rows_per_s"].mean()), 1),
                    "drain_throughput_rps_sd": round(float(sp["drain_throughput_rows_per_s"].std(ddof=1)), 1),
                    "bytes_per_row_wire_mean": round(float(sp["bytes_per_row_wire"].mean()), 2),
                    "peak_ram_mb_mean": round(float(sp["peak_ram_mb"].mean()), 3),
                }
            s_j = sub_s[sub_s["protocol"].isin(["MQTT_JSON", "REST_JSON"])]
            s_p = sub_s[sub_s["protocol"].isin(["MQTT_PROTO", "REST_PROTO", "GRPC_PROTO"])]
            by_seq[seq] = {
                "protocols": seq_stats,
                "pooled_json_vs_proto_throughput": compare_two_groups(
                    s_j["drain_throughput_rows_per_s"], s_p["drain_throughput_rows_per_s"]
                ),
            }
        # One-way ANOVA checking if Protobuf throughput varies significantly across sequence orders
        proto_rows = df_r[df_r["protocol"].isin(["MQTT_PROTO", "REST_PROTO", "GRPC_PROTO"])]
        f_seq, p_seq = stats.f_oneway(
            proto_rows[proto_rows["sequence_order"] == "default"]["drain_throughput_rows_per_s"],
            proto_rows[proto_rows["sequence_order"] == "random"]["drain_throughput_rows_per_s"],
            proto_rows[proto_rows["sequence_order"] == "reverse"]["drain_throughput_rows_per_s"],
        )
        report["campaigns"]["workload_robustness"] = {
            "total_trials": int(len(df_r)),
            "by_sequence_order": by_seq,
            "protobuf_sequence_invariance_anova": {"F": round(float(f_seq), 4), "p": float(f"{float(p_seq):.6g}")},
        }

    report["timeseries_100ms_percentiles"] = analyze_100ms_timeseries(data_dir=args.data_dir)

    out_json = os.path.join(args.output_dir, "factorial_statistical_analysis.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"[stats] Saved comprehensive 5-way factorial statistical report to {out_json}")
    print(f"[stats] Total verified matrix runs analyzed: {report['total_matrix_runs_verified']} / 175")

    # Print key highlights
    if "baseline_lan" in report["campaigns"]:
        lan_c = report["campaigns"]["baseline_lan"]["comparisons"]
        print("\n--- LAN Main Key Comparisons ---")
        for k in ["MQTT_JSON_vs_MQTT_PROTO", "REST_JSON_vs_REST_PROTO", "POOLED_JSON_vs_PROTOBUF"]:
            c = lan_c[k]
            print(
                f"{k}: Lat diff={c['recovery_latency_s']['diff_b_vs_a_pct']}% "
                f"(p={c['recovery_latency_s']['welch_p']}), "
                f"Wire diff={c.get('total_wire_mb', {}).get('diff_b_vs_a_pct', 'N/A')}%"
            )
        print("Protobuf Transports ANOVA (LAN):", lan_c.get("PROTOBUF_TRANSPORTS_ANOVA"))

    if "4G_LTE" in report["campaigns"].get("wan_spectrum", {}):
        w4 = report["campaigns"]["wan_spectrum"]["4G_LTE"]["comparisons"]
        print("\n--- WAN 4G LTE Key Comparisons ---")
        for k in ["MQTT_JSON_vs_MQTT_PROTO", "REST_JSON_vs_REST_PROTO", "POOLED_JSON_vs_PROTOBUF"]:
            c = w4[k]
            print(
                f"{k}: Lat diff={c['recovery_latency_s']['diff_b_vs_a_pct']}% "
                f"(p={c['recovery_latency_s']['welch_p']}), "
                f"Tput diff={c['effective_p3_sync_rate']['diff_b_vs_a_pct']}% "
                f"(p={c['effective_p3_sync_rate']['welch_p']})"
            )
        print("Protobuf Transports ANOVA (4G):", w4.get("PROTOBUF_TRANSPORTS_ANOVA"))

    if "workload_robustness" in report["campaigns"]:
        print("\n--- Workload Robustness Sequence Invariance ANOVA (Protobuf across default/random/reverse) ---")
        print(report["campaigns"]["workload_robustness"]["protobuf_sequence_invariance_anova"])


if __name__ == "__main__":
    main()
