# Testbed source code

| Folder | Content |
| --- | --- |
| `producer/` | Laravel producer: `POST /api/pegawai` writes to the source database and publishes to Kafka (JSON or Avro). Variants are selected by env vars (`PAYLOAD`, `SERDE`, `AVRO_REGISTER`) and the build-arg `CONTRACT`. |
| `consumer/` | Laravel consumer (`php artisan kafka:consume`): reads `pegawai.events` and writes to the sink database. Error policy by env var `ERROR_POLICY` (`skip` or `retry`). |
| `infra/` | Docker Compose for Kafka (3 brokers), Schema Registry, two PostgreSQL instances, Prometheus and Kafka Exporter; kind cluster config; Kubernetes manifests; build, reset and check scripts; PHP base image. |
| `scenarios/` | Cell catalogue (`cells.yaml`), Avro schemas v1 and v2, SQL migrations for the baseline and every injected change. |
| `harness/` | Python harness: load generator, one-run orchestrator (`run.py`), full matrix (`matrix.py`), three-way oracle, analysis and figures, compatibility check, confirmation runs. Durations and seed in `config.yaml`. |
| `REPRODUCE.md` | How to reproduce the experiment, with expected results. |
| `DECISIONS.md`, `DEBUGLOG.md` | Dated log of technical decisions and of bugs with their fixes during the study (in Indonesian). |

## Running

Step-by-step instructions are in [`REPRODUCE.md`](REPRODUCE.md): requirements, setting up the cluster and data infrastructure, building the images, a quick check of four cells (about 15 minutes) with the expected results, one cell at full length, the full matrix and the analysis.

In short: Docker, kind and Python 3.13 on Linux or WSL2; `kind create cluster`, `docker compose up`, build the producer and consumer images for every contract with `infra/build-app.sh`, apply `infra/k8s/`, check with `infra/preflight.sh`, then run `harness/run.py --cell <id> --rep <n>` or `harness/matrix.py`. The reset phase of every run recreates the topic and the Schema Registry subject, migrates both databases to the baseline and rolls out the baseline images. Each run writes its raw data to `results/<run_id>/`, which is not part of this repository (see `../datasets.md`).
