# Comparative Study of Offline-First Edge Telemetry Recovery Across MQTT, gRPC, and HTTP REST

## Author Information

- **Full Name:** Bima Jati Kusuma
- **NRP:** 6025261006
- **Institution:** Department of Informatics Engineering (Network-Based Computing Laboratory), Institut Teknologi Sepuluh Nopember (ITS), Surabaya, Indonesia
- **Email:** 6025261006@student.its.ac.id

---

## Abstract

Smart-camera edge gateways often run object detection and tracking locally and send only compact metadata to the cloud. When the network drops, a constrained gateway (`1.0 vCPU`, `512 MB RAM`) must save hundreds of thousands of tracking records to disk and upload them once the connection returns. Previous protocol studies rarely test persistent offline queues or measure gateway CPU and memory across different batch sizes. They also often compare MQTT with JSON directly against gRPC with Protobuf, making it hard to separate transport overhead from data encoding. We build a Go telemetry daemon with a local SQLite write-ahead logging (WAL) queue that sends fixed-size batches and waits for an acknowledgement before marking records as synced. We evaluate it across 175 runs using 25 FPS MOT20 tracking data in two stages. First, we test batch sizes $B$ from 100 to 2000 records on LAN and 4G LTE links. Raising $B$ from 100 to 500 cuts 4G Protobuf recovery time by 78.5%–81.0%, but $B = 2000$ pushes LAN peak CPU to 99.97% and 4G peak CPU up to 50.9%. Memory stays below 26 MB in every run, so we set $B = 500$ as the baseline. Next, at $B = 500$, we compare five protocol setups (MQTT v5 and HTTP/1.1 REST with JSON or Protobuf, plus gRPC with Protobuf) across LAN, 4G LTE, degraded 3G, and Low Earth Orbit (LEO) satellite links. On LAN, SQLite disk I/O takes up to 81.54% of each batch cycle, so all three Protobuf protocols finish in nearly the same time (12.80–13.25 s). On slower WAN links, payload format matters much more than transport choice. Using Protobuf instead of JSON cuts 4G recovery time by 48.74% and clears 3G backlogs within 120 s when JSON misses the target. Over LEO satellite links, Protobuf keeps the queue draining ($\rho < 1$, 82.27% higher sync rate), while JSON queues keep growing ($\rho > 1$).

---

## Keywords

Edge–Cloud Continuum, offline-first architecture, batch payload calibration, CPU/memory profiling, MQTT v5, gRPC, HTTP REST, Protocol Buffers vs. JSON, recovery latency, SQLite WAL, MOT20.

---

## License Scope

This repository uses a dual-license structure documented in [`LICENSE`](LICENSE):

- **Source Code (`src/`):** Licensed under the **MIT License** (Open Source Software, OSI-approved).
- **Research Paper, Figures, Tables, and Documentation (`paper/`, `results/`, `README.md`, `datasets.md`):** Licensed under the **Creative Commons Attribution 4.0 International License (CC BY 4.0)**.
- **External Dataset (`MOT20`):** Not redistributed in this repository; download links and attribution are documented in [`datasets.md`](datasets.md) and remain governed by the original MOTChallenge terms.

---

## Directory Structure

```text
6025261006_BimaJatiKusuma/
├── README.md          # Author metadata, abstract, keywords, license scope, replication & dependency versions
├── LICENSE            # Dual license covering source code (MIT) and paper/artifacts (CC BY 4.0)
├── datasets.md        # Official MOT20 dataset URLs, sequence breakdown, and download setup
├── paper/             # Raw manuscript files (article.tex, article.bib, article.docx), article.pdf, and 300 DPI PNG figures
├── src/               # Containerized testbed (Docker Compose), Go services, Python data generator, unified controller (main.py), and analysis/
│   ├── main.py        # Single unified entry point for all campaigns, custom runs, statistical analysis, and figure generation
│   ├── analysis/      # Modular statistical analysis (analyze_factorial_matrix.py) and 300 DPI plotting scripts (plot_*.py)
│   └── ...            # docker-compose.yml, experiment_matrix.json, requirements.txt, and containerized service folders
└── results/           # Empirical findings summary (README.md), 300 DPI figures, Excel tables, summary/raw CSVs, 100 ms logs, and statistical JSON
```

---

## Reproducibility & Dependency Management (Docker)

All runtime testbed services (`mqtt-broker`, `cloud-grpc-server`, `toxiproxy`, `data-generator`, and `edge-daemon`) are containerized with **Docker** and orchestrated via [`src/docker-compose.yml`](src/docker-compose.yml) for deterministic replication.

### 1. Prepare the MOT20 Annotations Dataset
Download the MOT20 ground-truth labels as described in [`datasets.md`](datasets.md) and extract them into `src/MOT20Labels/`:

```bash
cd src
curl -LO https://motchallenge.net/data/MOT20Labels.zip
unzip MOT20Labels.zip -d .
# Expected structure: src/MOT20Labels/train/MOT20-{01,02,03,05}/gt/gt.txt
```

### 2. Install Host Analysis & Plotting Dependencies (Optional for Orchestration, Required for Plotting/Stats)
The experiment orchestrator (`src/main.py`) relies only on the Python standard library and Docker CLI when running campaigns. To regenerate statistical reports and 300 DPI figures (`--analyze` / `--plot` or scripts under `src/analysis/`), install the host Python packages:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r src/requirements.txt
```

### 3. Hardware CPU Affinity Note (`cpuset`)
The original experiments ran on Ubuntu Linux over a 13th Gen Intel Core i7-13650HX (20 logical threads) with kernel boot isolation (`isolcpus=14,16 nohz_full=14,16 rcu_nocbs=14,16`) and explicit `cpuset` pinning in `src/docker-compose.yml` (`cpuset: "2"`, `"4"`, `"6"`, `"14"`, `"16"`). If replicating on a host with fewer CPU threads, update or comment out the `cpuset` lines in `src/docker-compose.yml` before running.

### 4. Run Experimental Campaigns (Single Entry Point: `src/main.py`)

All campaigns, custom single-scenario runs, statistical analysis, and figure generation are controlled from **`src/main.py`**:

```bash
cd src

# List all configured campaigns and dry-run preview
python3 main.py --list
python3 main.py --dry-run

# Campaign 0: 5-run end-to-end smoketest (~2 min)
sudo python3 main.py --campaign smoketest

# Individual campaigns (C1–C4) or full 175-run suite
sudo python3 main.py --campaign batch_ablation
sudo python3 main.py --campaign baseline_lan
sudo python3 main.py --campaign wan_spectrum
sudo python3 main.py --campaign workload_robustness

# Or run the entire research pipeline (all campaigns + statistical analysis + all 300 DPI figures) in one command:
sudo python3 main.py --campaign all --analyze --plot
```

### 5. Regenerate Statistical Analysis and Figures
All statistical analysis and plotting scripts live inside `src/analysis/` and automatically locate either fresh outputs in `src/results/data/` or the archived benchmark data in `results/data/` (no manual file copying required):

```bash
cd src

# Run statistical analysis and regenerate all 300 DPI figures via main.py
python3 main.py --analyze --plot

# Or run individual scripts directly inside src/analysis/
python3 analysis/analyze_factorial_matrix.py
python3 analysis/plot_architecture_fig1.py
python3 analysis/plot_batch_ablation.py
python3 analysis/plot_factorial_matrix.py
python3 analysis/plot_wan_spectrum.py
python3 analysis/plot_workload_robustness.py
```

---

## Software, Libraries, Frameworks, and Language Versions

In addition to Docker-based dependency management (`src/docker-compose.yml` and service `Dockerfile`s), the exact programming languages, frameworks, libraries, and container images used in this study are listed below:

### Containerized Services & Dependency Management
| Component | Image / Version | Purpose |
| :--- | :--- | :--- |
| **Docker Engine** | v24+ (verified on v29.8.2) | Container isolation (`cpus: 1.0`, `mem_limit: 512m`, `cpuset`) |
| **Docker Compose** | v2+ (verified on v5.6.0) | Five-container testbed & named SQLite WAL volume orchestration |
| **Eclipse Mosquitto** | `eclipse-mosquitto:2` | MQTT v5 QoS 1 message broker (`:1883`) |
| **Shopify Toxiproxy** | `ghcr.io/shopify/toxiproxy:2.9.0` | Layer-4 chaos engineering (100% blackout, 4G/3G/Satellite shaping) |
| **Debian Base Runtime** | `debian:bookworm-slim` | Minimal runtime image for compiled Go binaries |

### Edge Daemon & Cloud Ingestion Server (Go)
| Package / Tool | Version | Purpose |
| :--- | :--- | :--- |
| **Go Compiler / Toolchain** | `golang:1.23-bookworm` (`go 1.22` module target) | `edge-daemon` and `cloud-grpc-server` builds |
| **Protocol Buffers Compiler (`protoc`)** | Debian Bookworm `protobuf-compiler` (proto3) | Compiles `src/proto/telemetry.proto` |
| `google.golang.org/protobuf/cmd/protoc-gen-go` | `v1.34.2` | Go Protobuf code generator |
| `google.golang.org/grpc/cmd/protoc-gen-go-grpc` | `v1.5.1` | Go gRPC service stub generator |
| `github.com/eclipse/paho.golang` | `v0.21.0` | MQTT v5 QoS 1 client driver (`edge-daemon`) |
| `google.golang.org/grpc` | `v1.65.0` | gRPC bidirectional streaming over HTTP/2 |
| `google.golang.org/protobuf` | `v1.34.2` | Binary Protocol Buffers marshaling/unmarshaling |
| `modernc.org/sqlite` | `v1.31.1` | Pure-Go SQLite3 driver with WAL persistence (`CGO_ENABLED=0`) |

### Data Generator, Orchestrator, Statistical Analysis & Plotting (Python)
| Package / Runtime | Version | Purpose |
| :--- | :--- | :--- |
| **Container Python (`data-generator`)** | `python:3.12-slim` (stdlib `sqlite3`, `csv`) | 25 FPS deterministic MOT20 frame-synchronous WAL injector |
| **Host Python** | `Python 3.10.11` (compatible with Python 3.10+) | Unified controller (`src/main.py`), statistical analysis & plotting (`src/analysis/`) |
| `numpy` | `2.2.6` | Numerical aggregation and percentile calculations |
| `pandas` | `2.3.3` | Tabular CSV ingestion and campaign summarization |
| `matplotlib` | `3.10.9` | Publication-grade 300 DPI figure generation |
| `scipy` | `1.15.3` | Welch's *t*-test, Mann–Whitney *U*, and One-Way ANOVA |

### Experimental Host Environment
- **Operating System:** Ubuntu Linux (cgroups v2, kernel boot isolation `isolcpus=14,16 nohz_full=14,16 rcu_nocbs=14,16`, CPU governor `performance`)
- **Processor:** 13th Gen Intel Core i7-13650HX (Raptor Cove P-Cores for Cloud/Proxy tiers; isolated Gracemont E-Cores for Edge tier)
