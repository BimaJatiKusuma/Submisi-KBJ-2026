# Schema Drift Across Independently Deployed Producers and Consumers: An Experimental Characterization of Failure Propagation in Kafka-Based Integration

- **Full name:** Taufiq Hamidhi
- **NRP:** 6025261010
- **Authors of the paper:** Taufiq Hamidhi, M. Rizqi R, Tohari Ahmad (Institut Teknologi Sepuluh Nopember)

## Abstract

Kafka-based integration is often built with application-level publishing: a service writes to its database and then publishes an event. This dual write is not atomic, so schema changes that are not coordinated across teams can corrupt data silently or lose events without a trace. Evidence on such failures is so far qualitative, and rolling-update experiments have covered only REST and gRPC. This study characterizes experimentally how schema drift propagates between Laravel producers and consumers deployed independently on Kubernetes. A factorial design crosses 12 kinds of schema change in the source database, the producer code and the sink database with payload construction, serialization and registry configuration, deployment order and consumer error policy: 86 cells, 258 runs. A three-way oracle labels every message by comparing the source database, the topic and the sink database. Outcomes were identical across replications in every cell, so the contribution is the mapping from change and configuration to failure, condensed into a taxonomy of nine mechanisms. Divergence between source and sink was the worst outcome in 72% of runs, split between events never produced and events lost at the consumer. Database-side changes never reached the schema registry. Incompatible Avro contract changes were rejected by it, but only after the database commit; a pre-deploy check of the producer schema would have prevented none of the 52 Avro cells when consumers deploy independently, turning lost events into replayable consumption failures instead. Failures with an error signal produced it within a median of 0.03–2.5 s, whereas silent failures produced no log, HTTP or lag signal at all.

**Keywords:** Apache Kafka, schema evolution, asynchronous integration, dual write, rolling update, microservices

## Contents

| Path | Content |
| --- | --- |
| `paper/` | `article.tex`, `article.bib`, `article.pdf` and the figures (`arch.tex` is a TikZ figure included by `article.tex`). Build: `pdflatex article`, `bibtex article`, `pdflatex article` twice. |
| `src/` | Testbed source code: Laravel producer and consumer, infrastructure, scenarios and the Python run harness. See `src/README.md`; step-by-step reproduction with expected results in `src/REPRODUCE.md`. |
| `results/` | Analysis tables and figures with a short explanation. See `results/README.md`. |
| `datasets.md` | Data used and produced by the study. |
| `LICENSE` | MIT for `src/`, CC BY 4.0 for the paper, results and documentation. |

## License scope

- **Source code** (`src/`): MIT License.
- **Paper, results and documentation** (`paper/`, `results/`, `README.md`, `datasets.md`): Creative Commons Attribution 4.0 International (CC BY 4.0).

Third-party components keep their own licenses (see `LICENSE`).

## Reproducibility and software versions

The testbed is containerized: Kafka, Schema Registry, PostgreSQL and Prometheus run with Docker Compose (`src/infra/docker-compose.yml`), and the producer and consumer images are built from Dockerfiles and run on a kind cluster (`src/infra/kind.yaml`, `src/infra/k8s/`). Step-by-step instructions, including a 15-minute quick check with expected results, are in `src/REPRODUCE.md`. Versions used for all reported runs:

| Component | Version |
| --- | --- |
| Host | Windows 11, Intel i7-1195G7 (4 cores), 16 GB RAM; WSL2 Ubuntu limited to 8 GB RAM, 8 processors, 4 GB swap; Docker Desktop (WSL2 backend) |
| Kubernetes | kind v0.33.0 (one node), kubectl v1.32.2 |
| Apache Kafka | 4.3.1 (`apache/kafka`), 3 brokers in KRaft combined mode |
| Schema Registry | Confluent `cp-schema-registry` 8.3.1 |
| Database | PostgreSQL 16 (two instances) |
| Monitoring | Prometheus v3.15.1, Kafka Exporter (`danielqsj/kafka-exporter`) v1.10.0 |
| Application language | PHP 8.5 with the `rdkafka` extension (librdkafka from Debian packages) |
| Framework and libraries | Laravel 13.40.0, `mateusjunges/laravel-kafka` 2.13.1, `mateusjunges/avro-serde-php` 3.1.0 |
| Harness | Python 3.13.18; pandas 3.1.0, SciPy 1.18.1, confluent-kafka 2.16.1 (librdkafka 2.16.0), fastavro 1.13.1, psycopg 3.3.7, PyYAML 6.0.3, requests 2.34.2, matplotlib 3.11.2; Bash |
| Paper | pdfLaTeX and BibTeX (MiKTeX), IEEEtran class and IEEEtran.bst 1.14 |
