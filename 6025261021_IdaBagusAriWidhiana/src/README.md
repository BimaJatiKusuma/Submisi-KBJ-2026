# Source Code & Experimental Testbed (`src/`)

This directory contains the complete containerized microservice implementations (REST, GraphQL, gRPC), PostgreSQL 16 relational dataset schema/seed, Linux `tc-netem` network emulation scripts, Grafana k6 load testing scenarios, and Python statistical/charting scripts.

## Folder Structure

```text
src/
├── docker-compose.yml              # Container orchestration & strict CPU/RAM quotas
├── dataset/
│   ├── schema.sql                  # PostgreSQL relational schema (lecturers & formal_educations)
│   ├── seed.sql                    # Pre-generated seed data (2,500 lecturers + 7,500 educations)
│   └── generate_seed.js            # Synthetic SISTER-like dataset generator
├── projects/
│   ├── rest/                       # REST API (Node.js v20, Express.js, HTTP/1.1, JSON, port 8080)
│   ├── graphql/                    # GraphQL API (Node.js v20, Apollo Server + DataLoader, port 8081)
│   ├── grpc/                       # gRPC API (Node.js v20, @grpc/grpc-js, HTTP/2, Proto3, port 50051 + HTTP gateway 50052)
│   └── proto/
│       └── sister.proto            # Shared Protocol Buffers v3 service definition
├── network-sim/
│   └── apply_netem.sh              # Linux kernel tc-netem script (baseline, medium, poor, reset, status)
├── benchmarks/
│   ├── run_experiments.sh          # Automated 540-run factorial benchmark runner + docker stats sampler
│   └── scenarios/
│       ├── rest.js                 # k6 workload script for REST (flat & nested)
│       ├── graphql.js              # k6 workload script for GraphQL (flat & nested)
│       └── grpc.js                 # k6 workload script for gRPC (flat & nested)
└── analysis/
    ├── parse_results.py            # Aggregates raw k6 JSON & docker stats CSV into summary tables
    ├── generate_charts.py          # Generates exploratory comparison charts
    └── generate_vector_figures.py  # Generates IEEE publication figures (PDF & 300 DPI PNG)
```

## Prerequisites

- **Docker Engine v26+** with Docker Compose (`docker compose`)
- **Grafana k6** (`brew install k6` or https://k6.io/docs/get-started/installation/)
- **Python 3.10+** (for aggregation & figure generation):
  ```bash
  pip install pandas numpy matplotlib seaborn statsmodels
  ```
- *(Optional)* **Node.js v20 LTS** if regenerating `dataset/seed.sql` locally.

## How to Run the Project

Run all commands below from inside the `src/` directory:

```bash
cd src
```

### 1. Build and Start All Containers

Docker Compose automatically initializes PostgreSQL 16 with `dataset/schema.sql` and `dataset/seed.sql`, then starts the three API containers (`kbj-rest`, `kbj-graphql`, `kbj-grpc`) with strict resource limits (`1.0 vCPU`, `512 MiB RAM` each; `2.0 vCPU`, `1,024 MiB RAM` for `kbj-postgres`):

```bash
docker compose up -d --build
```

Verify all containers are healthy and running:

```bash
docker compose ps
```

### 2. Quick Endpoint Verification

- **REST API (Port 8080):**
  ```bash
  curl "http://localhost:8080/health"
  curl "http://localhost:8080/api/v1/lecturers?limit=5&offset=0"
  curl "http://localhost:8080/api/v1/lecturers-nested?limit=2&offset=0"
  ```
- **GraphQL API (Port 8081):**
  ```bash
  curl "http://localhost:8081/health"
  # Interactive Apollo Sandbox UI available at http://localhost:8081/
  ```
- **gRPC API (Port 50051 native RPC, Port 50052 HTTP browser gateway):**
  ```bash
  curl "http://localhost:50052/api/v1/lecturers?limit=5&offset=0"
  ```

### 3. Apply Network Emulation Profiles (`tc-netem`)

Each API container is provisioned with `NET_ADMIN` capability and `iproute2` so kernel-level impairments can be applied directly on `eth0`:

```bash
./network-sim/apply_netem.sh baseline   # 0 ms delay, 0% loss, unlimited bandwidth
./network-sim/apply_netem.sh medium     # 30 ms delay, 0.5% loss, 20 Mbps
./network-sim/apply_netem.sh poor       # 50 ms delay, 2.0% loss, 10 Mbps
./network-sim/apply_netem.sh status     # Inspect active qdisc rules
./network-sim/apply_netem.sh reset      # Restore ideal network conditions
```

### 4. Run Load Tests (`k6`)

#### Single Scenario Test
```bash
k6 run -e SCENARIO=flat -e CONCURRENT_REQUESTS=100 benchmarks/scenarios/rest.js
k6 run -e SCENARIO=nested -e CONCURRENT_REQUESTS=100 benchmarks/scenarios/graphql.js
k6 run -e SCENARIO=nested -e CONCURRENT_REQUESTS=100 benchmarks/scenarios/grpc.js
```

#### Full 540-Run Factorial Benchmark Matrix
Executes `3 protocols × 3 networks × 2 schemas × 3 concurrency tiers (100, 500, 1000) × 10 replications = 540 runs` with background `docker stats` telemetry:

```bash
./benchmarks/run_experiments.sh
```

### 5. Parse Results & Generate Figures

```bash
DATE_SUFFIX=07-11-2026 python3 analysis/parse_results.py
DATE_SUFFIX=07-11-2026 python3 analysis/generate_charts.py
```

### 6. Stop and Clean Up Containers

```bash
./network-sim/apply_netem.sh reset
docker compose down -v
```
