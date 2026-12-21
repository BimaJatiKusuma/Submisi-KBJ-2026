#!/usr/bin/env python3
"""
run_all.py — End-to-end reproduction orchestrator for the HPC Multi-Output
Quantile Prediction research pipeline.

By default runs Stage 2 (Job Grouping) -> Stage 3 (Multi-Output Quantile Prediction)
-> Stage 4 (Evaluation & Ablation Study), starting from the pre-extracted dataset
in results/01_data_extraction/final-telemetry-fitures.csv.

Usage:
    python3 run_all.py                          # Full reproduction (Stages 2, 3, 4)
    python3 run_all.py --stages 3 4             # Run specific stages only
    python3 run_all.py --skip-slow-clustering   # Skip Hierarchical & HDBSCAN grid-search
"""

import os
import sys
import time
import argparse
import subprocess

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SRC_DIR, ".."))
RESULTS_DIR = os.path.join(REPO_ROOT, "results")


def run_step(description, cmd):
    print("\n" + "=" * 78)
    print(f"[RUN] {description}")
    print(f"      Command: {' '.join(cmd)}")
    print("=" * 78)
    t0 = time.time()
    result = subprocess.run(cmd, cwd=SRC_DIR)
    elapsed = time.time() - t0
    if result.returncode != 0:
        print(f"\n[FAIL] {description} failed with exit code {result.returncode} ({elapsed:.1f}s)")
        sys.exit(result.returncode)
    print(f"[DONE] {description} finished in {elapsed:.1f}s")


def main():
    parser = argparse.ArgumentParser(description="End-to-End Research Reproduction Orchestrator")
    parser.add_argument(
        "--stages",
        nargs="+",
        type=int,
        choices=[2, 3, 4],
        default=[2, 3, 4],
        help="Stages to execute (default: 2 3 4). Stage 1 requires raw MIT SuperCloud data; see src/01_data_extraction/README.md."
    )
    parser.add_argument(
        "--skip-slow-clustering",
        action="store_true",
        help="In Stage 2, skip K-Means/Hierarchical/HDBSCAN benchmark sweeps and run only evaluate_clusters.py."
    )
    args = parser.parse_args()

    py = sys.executable
    stage1_csv = os.path.join(RESULTS_DIR, "01_data_extraction", "final-telemetry-fitures.csv")
    if 2 in args.stages and not os.path.exists(stage1_csv):
        print(f"[ERROR] Missing Stage 1 dataset: {stage1_csv}")
        print("        Please follow src/01_data_extraction/README.md to generate it from MIT SuperCloud raw data.")
        sys.exit(1)

    total_t0 = time.time()

    if 2 in args.stages:
        if not args.skip_slow_clustering:
            run_step("Stage 2.1 — K-Means Clustering Sweep", [py, os.path.join(SRC_DIR, "02_job_grouping", "run_kmeans.py")])
            run_step("Stage 2.2 — Agglomerative Hierarchical Clustering Sweep", [py, os.path.join(SRC_DIR, "02_job_grouping", "run_hierarchical.py")])
            run_step("Stage 2.3 — HDBSCAN Density-Based Clustering Sweep", [py, os.path.join(SRC_DIR, "02_job_grouping", "run_hdbscan.py")])
        run_step("Stage 2.4 — Cluster Evaluation, Selection & Comparison Table", [py, os.path.join(SRC_DIR, "02_job_grouping", "evaluate_clusters.py")])

    if 3 in args.stages:
        run_step("Stage 3 — Multi-Output Quantile Prediction (11 GBDT Models)", [py, os.path.join(SRC_DIR, "03_multi_output_prediction", "run_experiments.py")])

    if 4 in args.stages:
        run_step("Stage 4 — Evaluation, Statistical Tests, Ablation & Figures", [py, os.path.join(SRC_DIR, "04_evaluation_and_ablation", "run_evaluation.py")])

    total_elapsed = time.time() - total_t0
    print("\n" + "=" * 78)
    print(f"ALL SELECTED STAGES ({args.stages}) COMPLETED SUCCESSFULLY in {total_elapsed:.1f}s!")
    print(f"Outputs saved under: {RESULTS_DIR}")
    print("=" * 78)


if __name__ == "__main__":
    main()
