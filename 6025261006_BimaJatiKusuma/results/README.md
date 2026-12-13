# Research Results Summary

This directory contains the complete empirical results from **175 controlled kernel-shielded runs** (`1.0 vCPU`, `512 MB RAM` edge daemon on isolated Intel Gracemont E-Cores with MOT20 25 FPS pedestrian-tracking telemetry) organized into:

- **`figures/`** — 11 publication-resolution (300 DPI PNG) charts covering architecture, batch ablation, 100 ms CPU/RAM profiling, micro-latency decomposition, WAN spectrum regime shift, Satellite LEO queue divergence, and sequence invariance.
- **`tables/`** — 7 formatted Excel tables (`Table_I`–`Table_VII`) summarizing protocol equalization, experimental design, Stage-1 batch sensitivity, 100 ms resource profiles, Stage-2 LAN/WAN comparisons, and workload robustness.
- **`data/`** — Aggregated summary CSVs (`results_matrix_*.csv`), raw trial-level CSVs (`raw_results_matrix_*.csv`), and `data/timeseries/` containing the 15 high-resolution 100 ms telemetry logs used for microburst and queue-trajectory plots.
- **`factorial_statistical_analysis.json`** — Complete statistical report across all 175 runs (Mean ± SD, CV%, effective Phase-3 sync rates, Welch's *t*-test, Mann–Whitney *U*, Cliff's *δ*, One-Way ANOVA, and 100 ms $p_{50}/p_{95}/p_{99}$ CPU/RAM percentiles).

---

## 1. Stage 1 (RQ1): Batch Size Ablation & Edge Resource Dynamics (C1 — 80 Runs)

Sweeping batch size $B \in \{100, 500, 1000, 2000\}$ across Uncapped LAN and 4G LTE (`20 Mbps, 15 ms RTT`) reveals a clear split between **CPU saturation** and **bounded memory**:

| Protocol | LAN $B=100$ (Lat / Tput / PkCPU / PkRSS) | LAN $B=500$ | LAN $B=1000$ | LAN $B=2000$ |
| :--- | :---: | :---: | :---: | :---: |
| `MQTT_JSON` | 2.26 s / 53.5k / 94.3% / 23.6 MB | 1.76 s / 68.0k / 95.7% / 23.5 MB | 1.69 s / 70.9k / 97.3% / 23.5 MB | 1.64 s / 72.9k / 99.1% / 23.5 MB |
| `MQTT_PROTO` | 2.27 s / 53.2k / 94.4% / 23.7 MB | 1.70 s / 70.4k / 96.7% / 24.0 MB | 1.58 s / 75.7k / 98.4% / 24.3 MB | **1.54 s / 77.3k / 99.97% / 24.2 MB** |
| `REST_JSON` | 2.99 s / 40.8k / 84.3% / 23.9 MB | 2.09 s / 57.4k / 84.9% / 23.8 MB | 1.94 s / 61.8k / 86.7% / 24.0 MB | 1.88 s / 63.7k / 88.7% / 23.8 MB |
| `REST_PROTO` | 2.61 s / 46.5k / 89.6% / 24.3 MB | 1.73 s / 69.3k / 93.7% / 24.2 MB | 1.62 s / 73.9k / 96.5% / 24.4 MB | 1.59 s / 75.0k / 97.2% / 24.5 MB |
| `GRPC_PROTO` | 2.28 s / 53.0k / 94.4% / 25.4 MB | 1.75 s / 68.6k / 94.2% / 25.3 MB | 1.59 s / 75.1k / 96.9% / 25.3 MB | 1.64 s / 73.0k / 96.8% / 25.0 MB |

| Protocol | 4G LTE $B=100$ (Lat / Tput / PkCPU / PkRSS) | 4G LTE $B=500$ | 4G LTE $B=1000$ | 4G LTE $B=2000$ |
| :--- | :---: | :---: | :---: | :---: |
| `MQTT_JSON` | 37.41 s / 5.1k / 25.9% / 23.4 MB | 12.52 s / 11.3k / 37.8% / 23.3 MB | 11.47 s / 12.1k / 39.0% / 23.4 MB | 10.73 s / 12.8k / 38.0% / 23.6 MB |
| `MQTT_PROTO` | 37.30 s / 5.1k / 25.3% / 23.7 MB | 8.02 s / 16.5k / 47.6% / 23.8 MB | 5.83 s / 21.9k / 49.9% / 24.0 MB | **5.28 s / 24.0k / 50.9% / 24.1 MB** |
| `REST_JSON` | 43.21 s / 4.7k / 23.6% / 23.9 MB | 13.04 s / 10.9k / 33.1% / 23.5 MB | 11.91 s / 11.7k / 33.2% / 23.7 MB | 11.03 s / 12.5k / 34.6% / 23.7 MB |
| `REST_PROTO` | 39.64 s / 4.9k / 24.7% / 23.9 MB | 7.54 s / 17.4k / 47.7% / 24.2 MB | 5.81 s / 22.0k / 48.7% / 24.4 MB | 5.30 s / 23.9k / 49.4% / 24.3 MB |
| `GRPC_PROTO` | 37.64 s / 5.1k / 25.9% / 25.1 MB | **7.53 s / 17.4k / 48.6% / 24.9 MB** | **5.79 s / 22.0k / 50.6% / 25.0 MB** | 5.28 s / 24.0k / 50.5% / 25.0 MB |

**Key Explanation:**
- Increasing $B = 100 \to 500$ amortizes 4G RTT waits and cuts Protobuf recovery latency by **78.5%–81.0%**.
- Pushing to $B = 2000$ saturates the single edge core on LAN (**99.97% CPU**) and lifts 4G reconnection bursts to **50.9% CPU** with diminishing returns (and a slight gRPC regression on LAN).
- Daemon RSS memory remains flat **below 26 MB (<5.1% of the 512 MB limit)** across all 175 runs because `LIMIT B` polling decouples heap allocation ($\mathcal{O}(B)$) from disk backlog depth. Thus, **$B = 500$** ($B \in [500, 1000]$) is selected as the calibrated Stage-2 baseline.

![Stage-1 Batch Ablation](figures/fig_batch_ablation_5way.png)
![100ms CPU, RAM, and Backlog Dynamics](figures/fig_workload_100ms_cpu_ram_5way.png)

---

## 2. Stage 2 (RQ2): Uncapped LAN vs. 4G LTE Protocol Comparison (C2 & C3A — $B=500, N=3$)

| Protocol | Recovery Latency (s) | Throughput (rows/s) | Wire Vol. (MB) | Dominant Share | Peak CPU / RSS |
| :--- | :---: | :---: | :---: | :---: | :---: |
| ***Uncapped LAN (C2: 1.558M rows / ~804.7k backlog)*** | | | | | |
| `MQTT_JSON` | $13.167 \pm 0.325$ | $64{,}387 \pm 1{,}525$ | 234.41 | 78.35% I/O | 97.17% / 24.09 MB |
| **`MQTT_PROTO`** | **$12.804 \pm 0.281$** | **$66{,}115 \pm 1{,}373$** | 97.16 | **81.54% I/O** | 96.92% / 24.85 MB |
| `REST_JSON` | $15.528 \pm 0.313$ | $55{,}091 \pm 1{,}057$ | 236.65 | 69.03% I/O | 85.39% / 24.50 MB |
| `REST_PROTO` | $13.249 \pm 0.037$ | $63{,}988 \pm 173$ | 99.88 | 78.45% I/O | 94.73% / 25.22 MB |
| `GRPC_PROTO` | $13.115 \pm 0.345$ | $64{,}629 \pm 1{,}602$ | **97.13** | 80.02% I/O | 94.33% / 25.95 MB |
| ***4G LTE WAN (C3A: 1.022M rows / ~292.9k backlog)*** | | | | | |
| `MQTT_JSON` | $40.365 \pm 0.473$ | $10{,}662 \pm 85$ | 152.76 | 73.67% Net | 38.47% / 23.12 MB |
| `MQTT_PROTO` | $21.301 \pm 0.104$ | $17{,}151 \pm 65$ | 63.87 | 70.35% Net | 48.47% / 23.77 MB |
| `REST_JSON` | $43.232 \pm 0.033$ | $10{,}179 \pm 7$ | 153.86 | 75.65% Net | 34.12% / 23.23 MB |
| `REST_PROTO` | $22.189 \pm 0.676$ | $16{,}613 \pm 402$ | 65.03 | 70.76% Net | 47.44% / 24.10 MB |
| **`GRPC_PROTO`** | **$20.784 \pm 0.075$** | **$17{,}492 \pm 50$** | **63.52** | 72.06% Net | 48.38% / 24.94 MB |

**Key Explanation:**
- **Uncapped LAN (I/O-Bound):** SQLite WAL reads and ACK commits account for **69.03%–81.54%** of each batch cycle. All three Protobuf transports (`MQTT_PROTO`, `REST_PROTO`, `GRPC_PROTO`) finish within **12.80–13.25 s** (statistically indistinguishable, ANOVA $p = 0.1759$) despite ~58% wire compression.
- **4G LTE WAN (Network-Bound):** Network transit rises to **70.35%–75.65%** of batch time. Swapping JSON to Protobuf within identical transports cuts recovery latency by **47.23%** (MQTT) and **48.67%** (REST)—a pooled **48.74%** reduction ($p = 5.42 \times 10^{-8}$)—accounting for ~95% of gRPC's apparent speedup, while HTTP/2 `GRPC_PROTO` edges out `MQTT_PROTO` and `REST_PROTO` by only **2.0%–5.3%** in throughput.

![Micro-Latency Decomposition: LAN vs 4G LTE](figures/fig_factorial_decomposition.png)

---

## 3. Stage 2 (RQ2): Degraded 3G & Satellite LEO Queue Stability (C3B — $B=500, N=3, 120\text{ s}$ Window)

| Protocol | Eff. P3 Rate (rows/s) | 120 s Recovery Status | Stability $\rho = \bar{\lambda}_{P3}/\mu$ | Peak CPU / RSS |
| :--- | :---: | :--- | :---: | :---: |
| ***Degraded 3G (10 Mbps, 30 ms RTT)*** | | | | |
| `MQTT_JSON` | $6{,}929 \pm 24$ | Missed SLA ($99{,}260 \pm 2{,}869$ pending) | 0.767 | 28.25% / 22.63 MB |
| **`MQTT_PROTO`** | **$10{,}672 \pm 101$** | **Recovered in 40.302 s (0 pending)** | < 1 | 37.52% / 23.69 MB |
| `REST_JSON` | $6{,}780 \pm 23$ | Missed SLA ($117{,}114 \pm 2{,}812$ pending) | 0.784 | 27.01% / 23.08 MB |
| `REST_PROTO` | $10{,}624 \pm 16$ | **Recovered in 40.568 s (0 pending)** | < 1 | 38.19% / 23.73 MB |
| `GRPC_PROTO` | $10{,}620 \pm 50$ | **Recovered in 40.593 s (0 pending)** | < 1 | 37.09% / 24.74 MB |
| ***Satellite LEO (5 Mbps, 60 ms RTT)*** | | | | |
| `MQTT_JSON` | $3{,}812 \pm 1$ | Unstable ($473{,}218 \pm 72$ pending) | **1.394 > 1** | 20.73% / 22.23 MB |
| **`MQTT_PROTO`** | **$6{,}930 \pm 19$** | Draining ($99{,}031 \pm 2{,}290$ pending) | **0.767 < 1** | 29.85% / 23.22 MB |
| `REST_JSON` | $3{,}762 \pm 9$ | Unstable ($479{,}197 \pm 1{,}032$ pending) | **1.413 > 1** | 19.43% / 22.65 MB |
| `REST_PROTO` | $6{,}874 \pm 6$ | Draining ($105{,}802 \pm 764$ pending) | **0.773 < 1** | 29.54% / 23.43 MB |
| `GRPC_PROTO` | $6{,}905 \pm 19$ | Draining ($102{,}051 \pm 2{,}257$ pending) | **0.770 < 1** | 29.93% / 24.39 MB |

**Key Explanation:**
- **Degraded 3G:** All three Protobuf stacks achieve full recovery in **40.30–40.59 s** (transport parity, ANOVA $p = 0.5953$), whereas every JSON trial misses the 120 s SLA with 99k–117k pending rows remaining.
- **Satellite LEO:** Against live 25 FPS arrivals ($\bar{\lambda}_{P3} \approx 5{,}314\text{ rows/s}$), JSON crosses the instability threshold (**$\rho \in [1.394, 1.413] > 1$**), inflating the initial ~293k backlog by **+62%** to >473k rows. Protobuf maintains stable drainage (**$\rho \in [0.767, 0.773] < 1$**, **+82.27%** effective sync rate, $p = 4.07 \times 10^{-21}$) and shrinks the queue by 64%–66%.

![WAN Spectrum Regime Shift](figures/fig_wan_spectrum_regime_shift.png)
![Satellite LEO 100ms Queue Dynamics](figures/fig_wan_sat_queue_dynamics_100ms.png)

---

## 4. Workload-Order Invariance Verification (C4 — 4G LTE, $B=500, N=2$, 30 Runs)

| Arrival Sequence | Outage Backlog | Protobuf Drain Rate (rows/s) | Protobuf vs. JSON Gain |
| :--- | :---: | :---: | :---: |
| `default` | ~116.1k | 17.26k–17.54k | +57.18% |
| `random` | ~256.1k | 17.88k–18.37k | +56.97% |
| `reverse` (246 targets/frame start) | ~343.7k | 17.42k–17.68k | +44.99% |

**Key Explanation:** Protobuf drain throughput remains statistically invariant across crowd-density permutations (ANOVA $F = 1.6221, p = 0.2303$), preserving a 45%–57% advantage over JSON while keeping daemon RSS below **24.65 MB**.

![Workload Order Robustness](figures/fig_workload_robustness_5way.png)

---

## 5. Additional Supporting Figures

The `figures/` subfolder also includes supplementary LAN factorial charts generated by `src/analysis/plot_factorial_matrix.py` and the system architecture diagram from `src/analysis/plot_architecture_fig1.py`:
- `figures/fig1_decoupled_architecture.png` — Five-container hardware-isolated testbed architecture.
- `figures/fig_factorial_drain_rate.png` — LAN drain throughput comparison across the 5 protocol configurations.
- `figures/fig_factorial_goodput.png` — Wire bytes per row and application goodput ratio comparison.
- `figures/fig_factorial_resource_tradeoff.png` — Wire payload volume vs. edge CPU utilization trade-off.
- `figures/fig_factorial_time_to_consistency.png` — Post-outage time-to-consistency comparison.
