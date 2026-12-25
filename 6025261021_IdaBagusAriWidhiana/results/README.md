# Benchmark Results Summary (N = 540 Runs)

This directory contains the empirical datasets and figures collected from 540 factorial benchmark runs (`3 Protocols × 3 Network Profiles × 2 Query Complexities × 3 Concurrency Tiers × 10 Replications`).

## Overall Aggregated Performance

| Protocol | Mean Latency (ms) | P95 Latency (ms) | Mean Throughput (RPS) | Data Rate (MB/s) | Success Rate (%) | Error Rate (%) | Mean CPU (%) | Mean RAM (MiB) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **REST** | 4,508.06 | 6,598.32 | **344.64** | **11.13** | 81.61 | 18.39 | **14.88** | **61.91** |
| **GraphQL** | 4,477.12 | 7,353.54 | 106.55 | 3.20 | **98.69** | **1.31** | 38.10 | 69.49 |
| **gRPC** | **2,256.21** | **3,574.53** | 256.82 | 4.24 | 87.92 | 12.08 | 20.62 | 64.91 |

## Key Findings

1. **Latency & Throughput:** gRPC achieves the lowest overall mean latency (`2,256.21 ms`, ~50% faster than REST and GraphQL) and retains the most stable throughput under `Medium` and `Poor` network profiles. REST leads peak throughput in ideal `Baseline` LAN conditions (`2,066.30 RPS`), but degrades sharply under packet loss.
2. **Wire Payload Size:** Protocol Buffers reduces payload size by **56.30%** in Flat queries (`10.40 KB` vs `23.80 KB`) and **56.81%** in Nested queries (`36.80 KB` vs `85.20 KB`) compared to JSON.
3. **Reliability & Resource Overhead:** Under `Poor` Nested 1,000-request stress, REST success rate drops to `25.74%`. GraphQL achieves the highest overall success rate (`98.69%`) due to natural pacing, but requires the highest server compute (`38.10%` mean CPU; peak RAM `301.0 MiB`).
4. **Statistical Significance:** Two-Way ANOVA confirms highly significant effects of Protocol ($p < 0.001$), Network ($p < 0.001$), and their Interaction ($p = 0.006$) on latency and CPU usage. Post-Hoc Tukey HSD confirms gRPC is significantly faster than both REST and GraphQL ($p < 0.001$), whereas REST and GraphQL do not differ significantly in overall mean latency ($p = 0.999$).

## Included Files

- `benchmark_raw_07-11-2026.csv` — Raw metrics for all 540 runs.
- `benchmark_aggregated_07-11-2026.csv` — Aggregated mean, standard deviation, and CV% per scenario.
- `benchmark_aggregated_with_std_07-11-2026.csv` — Full aggregated statistics with standard deviations across all metrics.
- `figures/` — High-resolution (300 DPI) comparison figures (`fig_latency.png`, `fig_throughput.png`, `fig_payload.png`, `fig_success_rate.png`, `fig_cpu_usage.png`, `fig_consistency.png`).

