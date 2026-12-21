# Performance Evaluation and Comparative Analysis of REST, GraphQL, and gRPC in Microservice Architectures Under Degraded Network Conditions

- **Full Name:** Ida Bagus Ari Widhiana
- **NRP:** 6025261021
- **Course:** Network Centric Computation (KBJ) — Department of Informatics, Institut Teknologi Sepuluh Nopember (ITS)

## Abstract

Microservice architectures rely heavily on inter-service communication, where API protocol selection dictates system responsiveness, throughput, and resource utilization. Although empirical studies frequently compare Representational State Transfer (REST), GraphQL, and Google Remote Procedure Call (gRPC), existing benchmarks primarily evaluate performance in idealized local environments, neglecting real-world network impairments. This paper presents a quantitative performance benchmark comparing REST, GraphQL, and gRPC across three network profiles (*Baseline*, *Medium*, and *Poor*) emulated via Linux Traffic Control (`tc-netem`), two relational payload complexities (Flat and Nested), and three concurrency tiers with ten replications ($N = 540$ runs). Experimental results show that gRPC achieves the fastest response time (mean $2,256.21\text{ ms}$, $\sim$50\% faster than REST and GraphQL), facilitated by a $\sim$56\% wire payload reduction via binary Protocol Buffers serialization and HTTP/2 stream multiplexing. Under degraded network conditions, REST experiences severe request failure with success rates dropping to $25.74\%$, whereas GraphQL maintains transaction completion but incurs substantial CPU overhead ($38.10\%$ mean). Two-Way ANOVA confirms that protocol ($p = 2.41 \times 10^{-8}$), network ($p < 0.001$), and their interaction ($p = 0.006$) significantly affect latency and CPU utilization, providing empirical guidelines for distributed system architecture.

## Keywords

Performance Evaluation, Comparative Analysis, REST, GraphQL, gRPC, Microservice Architectures, Degraded Network Conditions.

## License Scope

- **Source Code (`src/`):** [MIT License](./LICENSE)
- **Paper, Figures, and Benchmark Results (`paper/`, `results/`):** [CC BY 4.0](./LICENSE)

## Repository Structure

```text
6025261021_IdaBagusAriWidhiana/
├── README.md        # Research overview, abstract, keywords, license scope, and environment details
├── LICENSE          # Dual License (MIT for code, CC BY 4.0 for paper & results)
├── datasets.md      # Dataset references, synthetic seed details, and benchmark result datasets
├── paper/           # Final IEEE LaTeX source (main.tex, references.bib), figures, and compiled main.pdf
├── src/             # Docker Compose, API services, tc-netem, k6 scenarios, analysis scripts (see src/README.md)
└── results/         # Aggregated CSVs (540 runs), 300 DPI figures, and summary tables (see results/README.md)
```

## Quick Start & Reproducibility

Detailed folder layout and step-by-step execution instructions are documented in [`src/README.md`](./src/README.md). Summary tables and key empirical findings are documented in [`results/README.md`](./results/README.md).

```bash
cd src
docker compose up -d --build
./benchmarks/run_experiments.sh
```

To recompile the IEEE LaTeX manuscript locally:

```bash
cd paper
./compile.sh
```

## Runtime & Dependency Versions

- **Container Runtime:** Docker Engine v26+ (`docker compose`)
- **API Runtime:** Node.js v20 LTS (`node:20-alpine`)
- **REST Service:** Express.js v4.19.2, `pg` v8.x
- **GraphQL Service:** Apollo Server v4.10.4, `dataloader` v2.2.2, `pg` v8.x
- **gRPC Service:** `@grpc/grpc-js` v1.10.8, `@grpc/proto-loader` v0.7.x, Protocol Buffers (`proto3`)
- **Database:** PostgreSQL 16 (`postgres:16-alpine`)
- **Load Generator:** Grafana k6 (`per-vu-iterations` executor)
- **Network Emulation:** Linux `iproute2` (`tc-netem`)
- **Statistical & Figure Scripts:** Python 3 (`pandas`, `numpy`, `matplotlib`, `seaborn`, `statsmodels`)
