# Reproducing the experiment

This guide sets up the testbed from scratch, runs a quick check of a few cells (about 15 minutes), and then explains how to run a single cell at full length and the full matrix. Run all commands from this `src/` folder unless stated otherwise.

## 0. Requirements

| Item | Used for the paper | Minimum |
| --- | --- | --- |
| OS | Windows 11 + WSL2 (Ubuntu) with Docker Desktop | Linux with Docker Engine, or Windows + WSL2 + Docker Desktop |
| Memory for Docker | 8 GB (WSL2 `memory=8GB`, `swap=4GB`) | 8 GB |
| CPU | 4 cores / 8 threads | 4 cores |
| Disk | | 20 GB free (images, volumes, results) |
| Tools | Docker, kind v0.33.0, kubectl v1.32.2, Python 3.13, bash, curl | same |
| Network | | Internet access while building images (Docker Hub, PECL, Packagist) |

Free ports on the host: 19091–19093 (Kafka), 8081 (Schema Registry), 5433–5434 (PostgreSQL), 9090 (Prometheus), 30080 (producer).

On WSL2, put the repository on the Linux filesystem (for example `~/`), not under `/mnt/c`, because bind mounts from NTFS are slow.

## 1. Python environment

The harness expects the virtual environment at `src/.venv`. The scripts may arrive without the executable bit after cloning, so set it first.

```bash
chmod +x infra/*.sh harness/*.sh
python3.13 -m venv .venv
.venv/bin/pip install -r harness/requirements-lock.txt
```

## 2. Cluster and data infrastructure

The kind cluster must exist first, because Docker Compose attaches the data services to the `kind` network that kind creates.

```bash
kind create cluster --config infra/kind.yaml            # cluster "kbj", context "kind-kbj"
docker compose -f infra/docker-compose.yml up -d        # 3 Kafka brokers, Schema Registry, 2 PostgreSQL, Prometheus, exporter

# wait until the brokers answer, then create the topic (3 partitions, replication factor 3)
until docker exec kafka-1 /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka-1:9092 --list >/dev/null 2>&1; do sleep 5; done
bash infra/create-topic.sh
```

## 3. Application images

Every contract version is a separate image tag built from the same code (`CONTRACT` build-arg). `build-app.sh` builds the PHP 8.5 base image with `rdkafka` once, then builds the app image and loads it into the kind node. The first build takes several minutes.

```bash
for v in v1 v2-rename-field v2-drop-field v2-add-required v2-change-type v2-change-meaning; do
  bash infra/build-app.sh producer "$v"
  bash infra/build-app.sh consumer "$v"
done
```

If PHP 8.5 or the `rdkafka` extension is not available, build with PHP 8.4: `PHP_VERSION=8.4 bash infra/build-app.sh ...`.

## 4. Deploy producer and consumer

```bash
kubectl --context kind-kbj apply -f infra/k8s/namespace.yaml
kubectl --context kind-kbj apply -f infra/k8s/
```

## 5. Preflight check

```bash
bash infra/preflight.sh
```

Expected last line: `preflight ok: 3 brokers, schema registry, contracts [...] in kbj-control-plane, deployments Ready`.

The preflight refuses to start while `systemd-timesyncd` is active. Under WSL2, the guest NTP service fights the host time sync and makes the wall clock jump by seconds, which corrupts the timing metrics (see `DEBUGLOG.md`, 2026-11-11). Stop it for the duration of the experiment with `sudo systemctl stop systemd-timesyncd` (or `disable --now` on a dedicated WSL distro). In addition, every run measures clock drift for 45 s before it starts and refuses to run if the drift is above 500 ms (`guards.precheck_s` and `guards.precheck_drift_max_ms` in `harness/config.yaml`).

## 6. Quick check (about 4 minutes per cell)

List all cells, then run a few with shortened durations. Shortened runs are only for checking the setup; they are not used in the paper.

```bash
cd harness
../.venv/bin/python run.py --list

DUR="--dur warmup=15 --dur observe=60 --dur deploy_gap=20"
../.venv/bin/python run.py --cell a-rename.dto.json                        --rep 0 $DUR
../.venv/bin/python run.py --cell a-rename.dto.avro-backward               --rep 0 $DUR
../.venv/bin/python run.py --cell c-rename.dto.json.skip                   --rep 0 $DUR
../.venv/bin/python run.py --cell b-change-meaning.dto.json.producer-first --rep 0 $DUR
```

Each run prints a summary at the end and writes everything to `src/results/<cell>.r0.<timestamp>/` (`manifest.json`, `oracle.json`, `labels.csv`, table dumps, topic contents, pod logs). The run class and the dominant label should match this table. Label names are in Indonesian (see `../results/README.md`).

| Cell | Expected run class | Dominant label after injection | What happens |
| --- | --- | --- | --- |
| `a-rename.dto.json` | `gagal-diam` (silent failure) | `gagal-diam` | Source column renamed; the producer publishes `null` and the sink stores it without any error |
| `a-rename.dto.avro-backward` | `divergensi` (divergence) | `divergensi-tidak-diproduce` | Same change with Avro; the row is committed but encoding fails, so the event is never produced |
| `c-rename.dto.json.skip` | `divergensi` | `divergensi-gagal-konsumsi` | Sink column renamed; every insert fails and the consumer skips the message |
| `b-change-meaning.dto.json.producer-first` | `gagal-diam` | `gagal-diam` during the deployment gap | `gaji_pokok` sent in cents; values stored 100 times too large until the consumer is upgraded |

With these durations each run has about 150 warm-up messages and 600 messages after the injection. The first-signal fields of short runs can differ from the full runs, because some signals depend on the length of the phases. The class should not.

## 7. One cell at full length (about 15 minutes)

```bash
../.venv/bin/python run.py --cell a-rename.dto.avro-backward --rep 1
```

The durations come from `harness/config.yaml` (warm-up 180 s, observation 600 s, drain up to 300 s, deployment gap 180 s). Compare the new `oracle.json` and label counts with the archived run of the same cell in `../results/raw/v1a.tar.gz` and with its row in `../results/tables/cells.csv`. Expected for this cell: class `divergensi`, about 5,955 `divergensi-tidak-diproduce` messages, first signal `producer_log` about 2–3 s after the injection.

## 8. Full matrix and analysis (about 62 hours of machine time)

```bash
../.venv/bin/python matrix.py --status          # progress
../.venv/bin/python matrix.py --hours 12        # one session; repeat until 258/258, resumable
../.venv/bin/python analyze.py                  # results/analysis/{runs.csv, cells.csv, report.md}
../.venv/bin/python figures.py                  # results/analysis/fig/
```

`matrix.py` runs the 86 cells × 3 replications in one random order (seed in `config.yaml`) and skips runs that already have a complete manifest. `touch ../results/STOP` stops it after the run in progress. Before long sessions, disable sleep and automatic updates on the host and close memory-heavy applications.

Pre-deploy registration arm (Results section of the paper, table on the pre-deploy check):

```bash
../.venv/bin/python compat_check.py             # results/analysis/compat.csv (SR compatibility of every v2 schema)
../.venv/bin/python confirm_ci.py               # 12 confirmation runs of the four .ci cells (about 3 hours)
```

## 9. Clean up

```bash
kind delete cluster --name kbj
docker compose -f infra/docker-compose.yml down -v
```

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `docker compose up` fails with `network kind not found` | Create the kind cluster first (step 2). |
| `preflight FAILED: image producer:vX missing` | Build that contract with `bash infra/build-app.sh` (step 3). |
| Run refused before it starts (clock precheck) | The host clock drifted more than 500 ms in 45 s. Close heavy applications and wait; under WSL2 run `wsl --shutdown` from Windows, then start Docker Desktop again. |
| Pods stay `Pending` or are evicted, the VM stalls | Not enough memory. Give Docker/WSL2 at least 8 GB and close other applications. |
| `run.py` fails with connection errors | Ports from step 0 are in use, or the data containers stopped. Run `bash infra/preflight.sh` again. |
