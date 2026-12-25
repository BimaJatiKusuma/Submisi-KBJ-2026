# DECISIONS

Format: tanggal — keputusan — alasan.

## 2026-11-04 — Langkah 0

- **Lokasi repo `~/kbj-testbed` (filesystem WSL).** Folder awal di `C:\Kuliah\...\kbj-testbed` hanya
  berisi CLAUDE.md dan tidak dipakai lagi. Alasan: aturan kerja 8 (bind mount dari NTFS lambat).
  Folder WSL ditambahkan ke workspace VS Code lewat `\\wsl.localhost\Ubuntu\home\taufiq\kbj-testbed`.
- **WSL `processors=8` (bukan 4).** Keputusan pengguna. `.wslconfig` tetap `memory=8GB`,
  `processors=8`, `swap=4GB`. Tabel bagian 4 CLAUDE.md diperbarui. Konsekuensi: hasil waktu
  (latensi, TTD) berlaku untuk 8 vCPU (4 core + HT); dicatat di bagian threats to validity paper.
  **Digantikan 2026-11-04 (langkah 4): `processors=4`, lihat entri di bawah.**
- **Jalur H1: DTO dibangun dari baris yang dibaca ulang** setelah insert (atribut hilang -> null).
  Keputusan pengguna. Ekspektasi a-rename/a-drop: gagal-diam, bukan gagal-keras. Mekanisme insert
  yang tetap berhasil setelah rename/drop kolom diputuskan di langkah 3.
- **Nama cluster kind: `kbj`** (context `kind-kbj`). Alasan: sudah ada cluster lain `mylab99` di
  host; nama terpisah mencegah tabrakan. Catatan: `mylab99` ikut memakan memori dari jatah 8 GB,
  jadi sebaiknya dihentikan selama run eksperimen (`docker stop mylab99-control-plane`).
- **Node image kind: `kindest/node:v1.37.0`** (default kind v0.33.0).
- **kubectl client v1.32.2** sudah terpasang, server v1.37.0. Skew 5 minor di luar dukungan resmi
  (±1); dipakai hanya untuk perintah dasar. Jika ada perilaku aneh, ganti ke kubectl v1.37.
- **Port NodePort producer: 30080**, dipetakan ke `127.0.0.1:30080` di host WSL lewat
  `extraPortMappings` (infra/kind.yaml).
- **Tool host dipasang di `~/.local/bin` tanpa sudo:** kind v0.33.0, uv 0.13.7 (untuk mengelola
  Python harness).
- **Harness memakai Python 3.13.18 (fallback), bukan 3.15.** Alasan: di 3.15.2, confluent-kafka
  rilis stabil terbaru (2.16.1) hanya tersedia sebagai sdist; satu-satunya wheel cp315 adalah
  4.4.0b1 (beta), dan `cc` tidak terpasang di WSL. pyyaml 6.0.3 juga belum punya wheel cp315.
  Sesuai aturan fallback di bagian 4. Venv: `~/kbj-testbed/.venv` (dibuat dengan
  `uv venv -p 3.13`), dependensi di `harness/requirements.txt`, dipasang dengan `--only-binary :all:`.
  Versi terpasang: pandas 3.1.0, scipy 1.18.1, numpy 2.5.4, confluent-kafka 2.16.1, pyyaml 6.0.3,
  requests 2.34.2.

## 2026-11-04 — Langkah 1

- **PHP 8.5 dipakai (tidak perlu fallback 8.4).** Terverifikasi: PHP 8.5.12, ext rdkafka 6.0.5,
  librdkafka 2.8.0 (paket Debian base image), pdo_pgsql, pcntl, zip. Library: flix-tech/avro-serde-php
  3.0.0, flix-tech/avro-php 5.2.0, flix-tech/confluent-schema-registry-api 8.1.0, guzzle 7.16.1.
- **Satu base image `kbj-php:<PHP_VERSION>`** dari `infra/php/Dockerfile` (build-arg `PHP_VERSION`,
  default 8.5). Producer dan consumer nanti `FROM kbj-php:8.5`. Alasan: satu codebase/stack, dan
  fallback 8.4 cukup lewat build-arg. (Rencana awal menyebut `producer/Dockerfile` dan
  `scripts/avro-smoke.php`; dipindah ke `infra/php/` karena dipakai bersama.)
- **Uji langkah 1 memakai stack sementara** `infra/docker-compose.smoke.yml` (1 broker, SR) dan
  topic `smoke.pegawai`, terpisah dari stack langkah 2.
- **Skema `pegawai-dto.v1.avsc`:** namespace `kbj.sdm`, record `Pegawai`; `event_id` string
  logicalType uuid; `id`, `gaji_pokok` long; `nip`, `nama`, `unit_kerja` string;
  **`tanggal_masuk` string `YYYY-MM-DD`** (bukan logicalType date, agar JSON dan Avro membawa
  representasi yang sama dan tidak bergantung pada dukungan logical type avro-php).
  **Semua field non-nullable tanpa default.** Konsekuensi untuk H1 (baca ulang -> null): pada
  serde Avro, `unit_kerja = null` gagal di-encode di producer setelah DB commit.
  **Dikonfirmasi pengguna 2026-11-04: tetap wajib.**
- **API `flix-tech/avro-serde-php` 3.0.0** sesuai dokumentasi: `RecordSerializer` +
  `CachedRegistry(BlockingRegistry(PromisingRegistry(Guzzle)))`, opsi
  `OPTION_REGISTER_MISSING_SCHEMAS`/`OPTION_REGISTER_MISSING_SUBJECTS`. Wire format Confluent
  (magic byte + schema id 4 byte) terverifikasi.

## 2026-11-04 — Langkah 2

- **Constraint baseline (keputusan pengguna):** `pegawai` (sumber) kolom data `NOT NULL`;
  `pegawai_replika` (tujuan) kolom data nullable, hanya `id` PK dan `event_id` unique NOT NULL.
  Alasan: sumber menegakkan kontrak, replika permisif; perubahan c-add-notnull tetap bermakna.
  Ekspektasi V1a/json: null tersimpan di tujuan -> gagal-diam.
  *Catatan untuk langkah 3:* karena `unit_kerja` NOT NULL di sumber, setelah a-rename kolom
  `unit` tetap NOT NULL; insert yang tidak menulis kolom itu akan ditolak. Mekanisme insert untuk
  jalur H1 harus memperhitungkan ini.
- **Timestamp:** `created_at`/`updated_at` `timestamp(0)` (default Laravel), `consumed_at`
  `timestamp(3)` agar latensi end-to-end bisa dihitung sampai milidetik.
- **Konfigurasi Kafka:** `CLUSTER_ID` tetap, `auto.create.topics.enable=false` (topic hanya dibuat
  oleh `infra/create-topic.sh`), `default.replication.factor=3`, `min.insync.replicas=2` (tidak
  memengaruhi produce karena `acks=1`), offsets/transaction topic RF 3,
  `group.initial.rebalance.delay.ms=0` (rebalance consumer cepat saat rolling update).
- **Listener:** `INTERNAL://kafka-N:9092` (pod dan container), `EXTERNAL://localhost:1909N`
  (harness di WSL), `CONTROLLER://:9093`.
- **Port host:** SR 8081, db-source 5433, db-sink 5434, Prometheus 9090. Kredensial PostgreSQL
  `kbj`/`kbj` (testbed lokal).
- **Baseline SQL dipasang lewat `docker-entrypoint-initdb.d`** saat container pertama kali dibuat;
  file yang sama dipakai harness untuk reset (berisi `DROP TABLE IF EXISTS`).
- **Prometheus `scrape_interval: 5s`** dan exporter `--refresh.metadata=5s`. Alasan: kriteria
  deteksi "lag > 100 selama 30 detik" butuh resolusi beberapa detik.
- **Jaringan `kind` dual-stack:** dari pod, nama container ter-resolve ke IPv6
  (`fc00:f853:ccd:e793::N`). Koneksi TCP berhasil. Jika librdkafka di pod bermasalah dengan
  IPv6, set `broker.address.family=v4`.
- **Memori terukur (idle):** 3 broker 360–490 MiB, SR ~330 MiB, PG ~35 MiB masing-masing,
  Prometheus ~47 MiB, node kind ~970 MiB. Total ~2.8 GiB dari 7.76 GiB.

## 2026-11-04 — Langkah 3

- **Library Avro: fork `mateusjunges/avro-serde-php` 3.1.0 + `mateusjunges/confluent-schema-registry-api`
  9.1.0, bukan `flix-tech/avro-serde-php` (keputusan pengguna).** Alasan: laravel-kafka 2.13.1
  mewajibkan fork tersebut; fork memakai namespace `FlixTech\...` yang sama sehingga tidak bisa
  dipasang berdampingan (fatal `Cannot redeclare function ...allSubjectsRequest()`), dan yang asli
  hanya mendukung guzzle promises ^2 sedangkan Laravel 13 memakai guzzle 8 / promises 3. Library
  Avro inti tetap `flix-tech/avro-php` 5.2.0. CLAUDE.md bagian 4 diperbarui.
- **Versi terpasang:** Laravel Framework 13.40.0, mateusjunges/laravel-kafka 2.13.1 (constraint
  `^2.13`), guzzle 8.3.1.
- **Mekanisme H1 (keputusan pengguna): env `SOURCE_COLUMN_MAP`** (`field=column,...`; kolom kosong =
  tidak ditulis). Jalur tulis mengikuti skema baru; `PegawaiPayload` tetap membaca atribut v1 dari
  baris yang dibaca ulang (`findOrFail` setelah `create`). Contoh a-rename: `unit_kerja=unit`;
  a-drop: `unit_kerja=`. Diatur harness saat injeksi V1a (langkah 5/7).
- **Insert tanpa transaksi eksplisit** (autocommit), lalu produce. Kegagalan produce terjadi setelah
  DB commit (jalur H3) -> HTTP 500 + log `produce_failed`. Terbukti di uji pertama (lihat DEBUGLOG).
- **DTO meneruskan nilai atribut apa adanya dari PDO** (tanpa cast), agar a-type (numeric ->
  string) terlihat di payload.
- **Endpoint `POST /api/pegawai`** (routes/api.php, middleware group `api`, tanpa session/CSRF).
  Respons: 201 `{id, event_id}`; 500 `{error: db_insert_failed|produce_failed}`. Readiness `/up`.
- **Server HTTP: PHP built-in server (`php -S`) dengan `PHP_CLI_SERVER_WORKERS=4`** per pod.
  Alasan: satu proses per container, tanpa nginx/php-fpm/supervisor; 4 worker × 3 pod cukup untuk
  10 req/detik. Access log built-in server ke stderr, log aplikasi JSON ke stdout.
- **Log JSON satu baris** lewat channel `stdout_json` (`App\Logging\JsonLineFormatter`):
  `ts` (epoch ms), `level`, `event` (= pesan log), `event_id`, `pod`, lalu context.
  `display_errors=stderr`, `error_reporting=E_ALL & ~E_DEPRECATED` (docker/php.ini).
- **Produce laravel-kafka default dipertahankan:** satu `RdKafka\Producer` baru per request,
  `flush` dengan 10 percobaan × 1000 ms, `compression.codec=snappy`, partisi `UA` (berdasarkan key
  `event_id`), header tambahan otomatis `laravel-kafka::message-id`.
- **`broker.address.family=v4`** (env `KAFKA_BROKER_ADDRESS_FAMILY`, default v4). Alasan: pod kind
  tidak punya rute IPv6 tetapi DNS Docker mengembalikan AAAA; dual-stack membuat send 260–2060 ms
  vs 35–42 ms. Perbaikan infrastruktur, bukan variabel eksperimen.
- **`config/kafka.php` di-publish** (salinan default paket) karena paket tidak me-merge config-nya.
- **Namespace k8s `kbj`**; ConfigMap `producer-env` memuat semua env sel; `APP_KEY` statis
  (testbed). Image `producer:<CONTRACT>`, `imagePullPolicy: IfNotPresent`, dimuat dengan
  `infra/build-producer.sh`.
- **`producer/CLAUDE.md` dan `producer/AGENTS.md` dari skeleton Laravel 13 dihapus.** Isinya
  instruksi setup generik untuk agen yang bertentangan dengan aturan kerja proyek.
- **Latensi baseline terukur** (20 request berurutan, setelah warm-up): min 0.066 s, p50 0.33 s,
  max 1.5 s; request pertama setelah topic dibuat ulang ~3 s.
  (Diukur saat healthcheck JVM masih membebani host; lihat langkah 4.)

## 2026-11-04 — Langkah 4

- **`kafka:consume` milik aplikasi menggantikan command paket** (nama sama, terverifikasi lewat
  `php artisan kafka:consume --help`). Alasan: command paket membuat `Config` dengan
  `autoCommit=true` tanpa opsi untuk mematikannya. Command kita memakai builder laravel-kafka
  `Kafka::consumer()->withManualCommit()->usingDeserializer(RawDeserializer)->withHandler(...)`.
- **Commit manual sinkron per pesan** (`$consumer->commit($message)` -> offset+1), dilakukan oleh
  handler setelah tulis DB berhasil (atau setelah error pada `skip`).
- **Decode di dalam handler** (`RawDeserializer` meneruskan body apa adanya) agar kegagalan decode
  juga tunduk pada `ERROR_POLICY`.
- **`retry`:** loop di handler dengan `usleep(RETRY_BACKOFF_MS=1000)`, tanpa commit; berhenti tanpa
  commit saat SIGTERM (flag `ConsumeCommand::$stopping`) sehingga pemilik partisi berikutnya
  mengulang pesan itu. Catatan: retry yang lama melewati `max.poll.interval.ms` (default 300 s)
  akan memicu rebalance; ini perilaku default yang ingin diamati, tidak diubah.
- **Pemetaan consumer v1 membaca field dengan indeks langsung** (`$p['nama']`). Di Laravel, akses
  key yang tidak ada memicu `ErrorException` (warning dikonversi), sehingga b-rename-field /
  b-drop-field pada JSON akan menjadi error konsumsi, bukan null diam-diam.
  **Dikonfirmasi pengguna 2026-11-04: indeks langsung.**
- **`PHP_CLI_SERVER_WORKERS=8` per pod producer (keputusan pengguna)**, naik dari 4. Alasan: saat
  host stall, 12 worker penuh dan koneksi di-reset (7 request hilang di run 10 menit pertama).
  Diatur di ConfigMap `producer-env` (default image juga 8). Replika tetap 3.
  **Digantikan 2026-11-04, lihat entri worker 4 di bawah.**
- **`PHP_CLI_SERVER_WORKERS` kembali ke 4 (keputusan pengguna, menggantikan 8).** Alasan: run 10 menit
  dengan 8 worker memperburuk timeout (348 vs 33) dan memunculkan S−T = 18 di host yang sedang stall;
  worker tambahan menambah kontensi CPU, bukan kapasitas. ConfigMap dan default image sama-sama 4.
- **WSL `processors=4` (keputusan pengguna, menggantikan 8 dari langkah 0).** Alasan: durasi run
  tetap, jadi CPU tambahan tidak mempercepat eksperimen; load average puncak run baseline 8 vCPU
  hanya 2.39; 4 thread tersisa untuk Windows mengurangi risiko stall host selama ~86 jam matriks.
  Hasil waktu (latensi, TTD) berlaku untuk 4 vCPU. Dikunci untuk pilot dan matriks penuh.
  **Digantikan 2026-11-05: kembali ke `processors=8`, lihat bagian 2026-11-05.**
- **`restart: unless-stopped` untuk semua service compose (keputusan pengguna).** Alasan: setelah
  `wsl --shutdown` hanya kafka-exporter yang hidup kembali; broker, SR, kedua DB, dan Prometheus
  berhenti (exit 255). Matriks ~86 jam harus pulih sendiri setelah restart Docker/WSL. Diterapkan ke
  container yang sedang jalan dengan `docker update --restart unless-stopped` (tanpa recreate).
  Node kind `kbj-control-plane` dibiarkan dengan policy bawaan kind (`on-failure`).
- **Folder `\\wsl.localhost\...` dilepas dari workspace VS Code Windows (keputusan pengguna)**;
  repo dibuka lewat VS Code Remote-WSL. Alasan: server file Plan 9 WSL (`/init`) ~1.4 core saat
  melayani watcher VS Code (DEBUGLOG 2026-11-04).
- **Tulis tujuan dengan `upsert` berdasarkan `event_id`** (idempoten saat redelivery). Model
  `PegawaiReplika` tanpa timestamps otomatis; `created_at`/`updated_at` hanya diisi dari payload
  entity. `consumed_at` = waktu tulis (ms).
- **Log `consumed` per pesan** berisi partition, offset, `schema_version` (header), attempt,
  `e2e_ms` (= waktu tulis − `x-produced-at`). Error: `consume_failed` dengan policy, attempt,
  kelas exception, pesan.
- **Logger bawaan laravel-kafka** (`Junges\Kafka\Logger`, JSON Monolog ke stdout, bentuk berbeda)
  dibiarkan default; hanya muncul untuk error di luar handler (mis. commit).
- **Env consumer:** `KAFKA_OFFSET_RESET=earliest`, group `pegawai-replika`,
  `KAFKA_CACHE_DRIVER=array` dan `CACHE_STORE=array` (pengecekan restart consumer paket membaca
  cache tiap detik; driver default `database` butuh tabel yang tidak ada).
- **Consumer tanpa readiness probe** (bukan server HTTP); Ready = container berjalan.
- **Producer log `produced` kini memuat `db_ms`, `produce_ms`, `since_start_ms`** untuk analisis
  latensi.
- **Healthcheck broker: TCP (`bash /dev/tcp`)**, bukan `kafka-broker-api-versions.sh`. Lag dihitung
  dengan `harness/lag.py` (confluent-kafka), bukan `kafka-consumer-groups.sh`. Alasan: setiap
  skrip CLI Kafka menyalakan JVM (lihat DEBUGLOG).
- **Load generator open-loop** (`harness/loadgen.py`): jadwal tetap `t0 + i/rate`, pool 64 thread,
  timeout 30 s, satu baris JSON per request (`t_sched`, `t_sent`, `t_done`, status, `late_ms`).
  Data acak dengan seed config; NIP selalu 18 digit berformat NIP PNS (lahir, TMT, jenis kelamin,
  urut).
- **Reset baseline (`infra/reset.sh`):** consumer di-scale ke 0, topic dibuat ulang, consumer
  group dihapus, SQL baseline diterapkan ulang, consumer di-scale kembali ke 3.
- **Dependensi harness ditambah `psycopg[binary]`** (3.3.7) untuk membaca kedua DB.

## 2026-11-05 — Langkah 4 (lanjutan)

- **WSL `processors=8` lagi (keputusan pengguna, menggantikan 4).** Alasan: dengan 4 vCPU, ~6% produce
  baseline tertunda tepat ~1 s (`produce_ms` 1003–1011 ms) walau load ~1 dan container lain sudah
  dimatikan; dengan 8 vCPU hanya 0.9% (DEBUGLOG 2026-11-04). Ekor ini masuk ke `x-produced-at` dan
  time-to-detect. Hasil waktu berlaku untuk 8 vCPU (4 core + HT); risiko perebutan CPU dengan
  Windows dicatat di threats to validity. Dikunci untuk pilot dan matriks penuh.
- **Urutan prioritas label oracle dikonfirmasi pengguna:** divergensi > gagal-diam > gagal-keras >
  tidak-berdampak (CLAUDE.md bagian 9). Kelas run = label terparah di antara semua `event_id`.

## 2026-11-06 — Langkah 5

- **Urutan injeksi V1a (keputusan pengguna): migrasi db-source dulu, langsung disusul rollout
  producer** (`kubectl set env deploy/producer SOURCE_COLUMN_MAP=unit_kerja=unit`). Meniru deploy
  Laravel biasa (migrate sebelum pod baru). Selama rolling update pod lama memberi HTTP 500.
- **`t_inject` = saat langkah injeksi pertama dimulai** (ALTER dikirim), bukan saat selesai. Alasan:
  request yang sedang berjalan saat ALTER commit sudah gagal sebelum psycopg menerima balasan
  (uji kering: TTD −3 ms dengan definisi "selesai"). ALTER a-rename butuh ~12 ms.
- **Container di luar testbed (`mylab99-*`, `proxy`, `proxy-companion`) dihentikan** selama run
  (keputusan pengguna). `manifest.json` mencatat daftar container yang berjalan di awal dan akhir run.
- **Katalog sel `scenarios/cells.yaml`:** `baseline` (contract, env producer/consumer), `changes`
  (langkah injeksi berurutan: `sql`, `producer_env`, `consumer_env`; `source_columns`/`sink_columns`
  untuk oracle), `cells` (id `<change>.<payload>.<serde>`). Langkah 5 hanya berisi
  `a-rename.dto.json`; sisanya di langkah 7.
- **Env sel diterapkan dengan `kubectl set env deploy/...`** (env eksplisit di pod template mengalahkan
  ConfigMap). Reset selalu menyetel env baseline secara eksplisit; rollout hanya terjadi bila template
  berubah. ConfigMap tetap berisi nilai default.
- **Reset di `run.py` memakai AdminClient confluent-kafka** (hapus/buat topic, hapus group, tunggu group
  STABLE dengan 3 member) dan REST SR (soft lalu hard delete subject; kompatibilitas hanya untuk serde
  avro, selain itu config subject dihapus), bukan skrip CLI Kafka (JVM).
- **Satu proses loadgen untuk pemanasan + observasi** (durasi gabungan) agar beban tidak terputus saat
  injeksi. Injeksi dijalankan pada `t_load_start + warmup`.
- **Seed loadgen per run = `(seed config + crc32("<cell>:<rep>")) mod 2^31`**, dicatat di manifest.
  Alasan: seed tetap yang sama untuk semua run akan menghasilkan `event_id` identik antar-run.
- **Log pod diikuti selama run** (`kubectl logs -f <pod> --since-time=<t_reset_start>` per pod, pod baru
  ditemukan tiap 2 s). Alasan: pod producer lama dihapus saat rolling update dan log-nya (baris
  `db_insert_failed`) hilang bila diambil di akhir. Sekaligus menyelesaikan masalah log run sebelumnya
  terbawa (DEBUGLOG 2026-11-04).
- **Loadgen mencatat body request (`req`)**; oracle memakainya untuk field v1 yang kolom sumbernya
  di-drop (a-drop).
- **Snapshot:** `source.csv`/`sink.csv` (`COPY ... CSV HEADER NULL '\N'`), `topic.jsonl` (semua pesan dari
  offset 0 + header + value terdekode), `logs/<pod>.log`, `loadgen.jsonl`/`loadgen.log`, `lag.jsonl`
  (sampel 5 s), `pods.jsonl` (sampel 2 s), `prometheus.json` (query_range lag/offset/members, step 5 s),
  `k8s.json`, `labels.csv`, `oracle.json`, `manifest.json`. `manifest.json` ditulis di awal dengan
  `complete: false` dan diubah ke `true` hanya setelah oracle selesai.
- **Opsi `--dur NAME=SECONDS`** pada `run.py` untuk uji kering; nilai yang dipakai dicatat di manifest.
- **Pengaman jam (`guards.clock_drift_max_ms: 5000`):** di setiap batas fase `run.py` membandingkan
  waktu dinding dan waktu monotonic yang berlalu. Selisih > 5 s berarti VM WSL2 sempat berhenti
  (host sleep/hibernate): run dihentikan, `manifest.json` diberi `invalid: "host_suspend"` dan tetap
  `complete: false` sehingga `matrix.py` mengulangnya. Pemeriksaan sesudah pemanasan dilakukan sebelum
  injeksi. Riwayat drift per fase disimpan di `clock_checks`. Alasan: DEBUGLOG 2026-11-06 (sleep 5,4 jam).
- **Oracle, perbandingan nilai:** field v1 DTO (`id, nip, nama, unit_kerja, gaji_pokok, tanggal_masuk`);
  `id`/`gaji_pokok` dibandingkan numerik (Decimal), `tanggal_masuk` 10 karakter pertama, sisanya string.
- **Oracle, label tambahan:**
  - `berbeda-terlapor`: S, T, D ada, D ≠ S, tetapi ada error di log untuk `event_id` itu (atau request
    gagal). Tidak ada di tabel CLAUDE.md; peringkat antara gagal-keras dan gagal-diam
    (dikonfirmasi pengguna 2026-11-09).
  - `anomali`: kombinasi yang seharusnya tidak mungkin (mis. 201 tanpa baris S); tidak ikut kelas run,
    memicu peringatan.
  - Request timeout tanpa S dihitung gagal-keras (sama dengan 5xx).
- **Titik deteksi:** sinyal pertama ≥ `t_inject` dari `loadgen_http_5xx` (5xx atau tanpa respons),
  `producer_log` (level error), `sr_409` (error producer berisi 409/incompatible), `consumer_log`,
  `db_sink_error` (error consumer berkelas QueryException/PDOException/SQLSTATE), `lag_sustained`
  (lag total > 100 selama ≥ 30 s berdasarkan `lag.jsonl`). Tidak ada sinyal -> censored pada
  `t_observe_end`.
- **Jendela versi campuran dua cara:** dari header `x-schema-version` (V1b), dan dari lama pod producer
  dua ReplicaSet sama-sama Ready (`pods.jsonl`, informatif untuk V1a). Durasi rollout juga dicatat.
- **Waktu pemulihan (dikonfirmasi pengguna 2026-11-09):** dari `t_inject` sampai waktu
  request event terdampak terakhir, jika kegagalan berhenti ≥ 30 s sebelum beban berakhir; selain itu
  censored pada `t_load_end`. Durasi drain dicatat terpisah.

## 2026-11-09 — Pemeriksaan jam sebelum run

- **Keputusan (disetujui pengguna):** `run.py` mengukur drift jam dinding vs monotonic selama
  `guards.precheck_s` = 45 s sebelum reset. Jika |drift| > `precheck_drift_max_ms` = 500 ms, run ditolak
  (exit ≠ 0) sebelum folder `results/<run_id>` dibuat. Hasil pengukuran disimpan di `manifest.clock_precheck`.
- **Alasan:** VM WSL2 bisa dibekukan host secara berkala (~2.7 s per ~33 s, DEBUGLOG 2026-11-09) tanpa sleep.
  Pengaman per fase baru menangkapnya setelah pemanasan 3 menit. Jendela 45 s (bukan 30 s seperti usulan
  awal) dipilih agar lebih panjang dari periode pembekuan; host sehat ber-drift ~10 ms, satu pembekuan ~2.7 s.
- **Perbaikan `infra/reset.sh`:** sekarang mengembalikan env producer ke baseline
  (`PAYLOAD=dto SERDE=json SOURCE_COLUMN_MAP=`), karena `kubectl set env` dari injeksi `run.py` menimpa
  ConfigMap dan tertinggal sesudah run.

## 2026-11-09 — Langkah 6

- **Skema `pegawai-entity.v1.avsc`:** field mengikuti `$pegawai->toArray()` dengan urutan kolom tabel
  (`id, event_id, nip, nama, unit_kerja, gaji_pokok, tanggal_masuk, created_at, updated_at`).
  `created_at`/`updated_at` bertipe string (ISO-8601 hasil serialisasi Eloquent, mis.
  `2026-11-09T07:48:13.000000Z`), bukan logicalType, dengan alasan yang sama seperti `tanggal_masuk`.
  Semua field non-nullable tanpa default, mengikuti keputusan DTO 2026-11-04.
- **Producer Avro memakai `AvroSerializer` bawaan laravel-kafka** (`Builder::usingSerializer`) dengan
  `KafkaAvroSchema(subject, LATEST, definisi dari file)` dan `RecordSerializer` opsi register missing
  schemas/subjects (`producer/app/Kafka/AvroSerde.php`). Serialisasi terjadi di `send()`, di dalam blok
  try produce, sehingga gagal encode atau penolakan SR tercatat `produce_failed` setelah DB commit (H3).
  File skema dipilih saat runtime: `resources/avro/pegawai-<PAYLOAD>.<SCHEMA_VERSION>.avsc`.
- **Registry di-cache per request** (`CachedRegistry` in-memory). `php -S` mem-boot Laravel per request,
  jadi setiap produce Avro melakukan satu lookup ke SR. Ini perilaku aplikasi tipikal tanpa cache
  bersama, dan dibiarkan apa adanya.
- **Satu sumber skema:** `infra/build-app.sh` memberi `--build-context avro=scenarios/avro`, dan
  `producer/Dockerfile` menyalin `*.avsc` ke `resources/avro/`. Tidak ada salinan skema di `producer/`.
- **Consumer Avro mendekode di handler** (`RecordSerializer::decodeMessage`, `RawDeserializer` tetap
  dipakai) supaya gagal decode ikut skip/retry. Decode memakai writer schema dari SR berdasarkan schema id
  di pesan, **tanpa reader schema**. Serializer dibuat sekali per proses consumer.
  **Diganti untuk langkah 7 (keputusan pengguna 2026-11-09, dirumuskan ulang setelah dicek terhadap
  CLAUDE.md): reader schema = skema kontrak consumer itu sendiri**, yaitu
  `pegawai-<PAYLOAD>.<SCHEMA_VERSION>.avsc`. `consumer:v1` membaca dengan v1; setelah consumer
  di-rollout, `consumer:v2-<perubahan>` membaca dengan v2.
  - Alasan: CLAUDE.md tidak menyebut reader schema, tetapi memberi consumer versi kontraknya sendiri.
    Ada build-arg `CONTRACT` -> `consumer:<CONTRACT>` dan `SCHEMA_VERSION`. Faktor V4 juga ikut
    me-rollout consumer (producer-first/consumer-first).
  - Reader v1 yang tetap membuat consumer-first tidak bermakna untuk Avro. Perbedaan BACKWARD vs FULL
    juga tidak akan teruji di sisi consumer: BACKWARD menjamin reader baru membaca data lama,
    FULL menjamin dua arah.
  - Decode memakai resolusi skema writer -> reader. Field yang tidak bisa di-resolve dan tidak punya
    default menghasilkan `consume_failed` (ikut skip/retry); field yang punya default diisi default.
  - Reader harus sesuai payload sel (dto atau entity), jadi consumer menerima env `PAYLOAD` dari
    harness, dan skema ikut disalin ke image consumer.
  - Diimplementasikan di langkah 7.
- **`SCHEMA_REGISTRY_URL=http://schema-registry:8081`** di ConfigMap producer dan consumer.
- **Harness:** `fastavro` (1.13.1, wheel) ditambahkan ke `harness/requirements.txt`. `dump_topic`
  mendekode wire format Confluent (magic 0 + schema id) dengan writer schema dari
  `GET /schemas/ids/<id>`, selain itu JSON. `topic.jsonl` kini memuat `schema_id` per pesan.
- **Sel baseline tanpa injeksi:** perubahan `none` (`steps: []`) dan 7 sel
  `none.{dto,entity}.{json,avro-backward,avro-full}` + `none.dto.json.retry`. Untuk sel tanpa langkah,
  `t_inject` = awal fase inject. Sel ini bukan bagian dari 86 sel; `matrix.py` nanti melewatinya.
  `ERROR_POLICY=retry` hanya diuji pada dto/json karena V5 hanya berlaku untuk V1c.
- **Uji langkah 6 memakai durasi pendek** (keputusan pengguna): pemanasan 30 s, observasi 60 s,
  drain maks. 60 s (`--dur`), rep 0.

## 2026-11-09 — Langkah 7

### Keputusan pengguna

- **Migrasi V1c pada tabel yang sudah berisi data pemanasan: "isi data lama".** Kedua ALTER sesuai
  katalog gagal pada tabel tidak kosong (terverifikasi: `column "email" ... contains null values`,
  `value too long for type character varying(10)`).
  - `c-add-notnull`: `ADD COLUMN email varchar(100) NOT NULL DEFAULT ''` lalu `DROP DEFAULT`, dalam satu
    query (satu transaksi). Baris lama berisi `''`; insert baru tanpa email ditolak.
  - `c-change-type`: `TYPE varchar(10) USING left(nip, 10)`. NIP baris lama terpotong dan oracle
    melabelinya berbeda (gagal-diam, ada peringatan "not-ok events before t_inject"). Ini dampak
    migrasi itu sendiri.
- **Email untuk b-add-required dikirim loadgen.** Setiap request membawa
  `email = <nip>@pegawai.example.id` (diturunkan dari NIP, sehingga deret acak tidak berubah). Producer
  v1 mengabaikannya, dan email tidak disimpan di db-source. Producer `v2-add-required` memasukkannya ke payload.
- **Consumer v2 memahami kontrak v2** (dipilih sebagai yang sesuai desain: RQ2 jendela versi
  campuran, V4 urutan deploy, oracle semantik v1).
  - Field v2 dipetakan kembali ke kolom v1 `pegawai_replika`, yang tidak diubah oleh V1b:
    - `nama_lengkap` -> `nama`.
    - `unit_kerja` -> null (tidak dibaca lagi).
    - `email` wajib ada, tetapi tidak disimpan (tidak ada kolomnya).
    - `gaji_pokok` string -> `(int)`.
    - Sen -> `intdiv(…, 100)`.
  - Setelah kedua sisi v2, hasil kembali ok; kegagalan terjadi di jendela versi campuran.
- **Akses field consumer tetap `$p['x']`** (key hilang -> ErrorException -> `consume_failed`).

### Keputusan teknis

- **Kontrak v2 dari satu codebase:** `producer/app/Support/Contract.php` menerapkan perubahan V1b pada
  payload v1 (dto atau entity, setelah dibangun) berdasarkan `SCHEMA_VERSION` (build-arg `CONTRACT`).
  Consumer memilih pemetaan berdasarkan `SCHEMA_VERSION` miliknya. Image `producer:v2-<perubahan>` dan
  `consumer:v2-<perubahan>` dibangun dengan `infra/build-app.sh <app> v2-<perubahan>`. Tag kontrak:
  `v2-rename-field`, `v2-drop-field`, `v2-add-required`, `v2-change-type`, `v2-change-meaning`.
- **Skema Avro v2:** `pegawai-<payload>.v2-<perubahan>.avsc` (10 file).
  - Diturunkan dari v1 dengan hanya field yang berubah.
  - Tanpa default dan tanpa alias; field baru `email` wajib.
  - `v2-change-meaning` identik dengan v1, sehingga SR tidak membuat versi baru.
- **Reader schema consumer** = `pegawai-<PAYLOAD>.<SCHEMA_VERSION>.avsc`. Skema disalin ke image
  consumer, dan `PAYLOAD` consumer diatur harness (`cell_env`). ConfigMap consumer default `PAYLOAD: dto`.
- **Urutan V4:** langkah V1b dibangkitkan dari urutan sel (`run.py change_steps`):
  1. `set image` sisi pertama.
  2. Tunggu `durations_s.deploy_gap`.
  3. `set image` sisi kedua.
  
  `t_inject` = mulai langkah pertama. Setiap rollout ditunggu di thread terpisah dan waktu
  selesainya dicatat.
- **Katalog:** `scenarios/cells.yaml` berisi `grid` per kelompok, yang diekspansi `run.py all_cells`
  menjadi 86 sel (V1a 18, V1b 60, V1c 8) plus 7 sel baseline. Id
  `<change>.<payload>.<serde>[.<order>][.<error_policy>]`. `run.py --list` mencetak semuanya.
- **V1c memakai dto/json** (CLAUDE.md menghitung 4 perubahan x 2 kebijakan error, tanpa faktor lain).
- **a-type tanpa langkah producer:** hanya ALTER. Insert integer ke numeric tetap berhasil, dan
  `gaji_pokok` hasil baca ulang menjadi string `"4500000.00"`.
- **Oracle, kolom tujuan yang di-drop** (`sink_columns: {f: null}`, c-drop-written): field itu tidak
  dibandingkan untuk baris mana pun, karena tujuan tidak lagi menyimpannya. Tanpa aturan ini, semua baris
  pemanasan terlabel gagal-diam karena migrasi, bukan karena pipeline.
- **`infra/reset.sh`** juga mengembalikan image kedua deployment ke `v1` dan env consumer ke baseline.

## 2026-11-09 — Konfigurasi naif dipertahankan untuk paper (ancaman validitas)

- **Keputusan (pengguna):** konfigurasi langkah 7 tidak diubah. Ruang perbaikan dicatat sebagai agenda tesis
  (lihat HANDOFF.md).
- **Yang sengaja naif:**
  - Consumer v2 hanya memahami kontrak v2, bukan *tolerant reader* v1+v2.
  - Skema Avro v2 tidak memakai `default` atau `aliases`, dan perubahan dilakukan dalam satu langkah, bukan
    expand–contract.
  - Auto-register skema aktif di producer, bukan registrasi dan cek kompatibilitas di CI.
  - Tidak ada DLQ, outbox, atau strict mode (sesuai bagian 2.3 dan 2.4).
- **Alasan:**
  - Paper mengkarakterisasi kegagalan dari perubahan naif.
  - Konstanta desain (bagian 4 dan 6) tidak diubah.
- **Konsekuensi yang ditulis di bagian ancaman validitas paper:**
  - Untuk `b-rename-field` dan `b-add-required`, urutan `consumer-first` terlihat lebih buruk daripada praktik
    nyata. Tim yang memilih consumer-first biasanya menyiapkan consumer yang paham dua versi.
  - Kasus Avro tanpa default atau alias hampir selalu ditolak SR (409). Hasil Avro mencerminkan evolusi skema
    naif, bukan evolusi yang dirancang kompatibel.
  - BACKWARD dan FULL baru diuji untuk dua versi skema, sehingga varian `*_TRANSITIVE` belum berbeda.

## 2026-11-09 — Langkah 8: pilot

- **Konfigurasi pilot (disetujui pengguna):**
  - a-rename: `dto.json` (gagal-diam, jalur H1) dan `dto.avro-backward` (divergensi, jalur H3).
  - c-rename: `skip` dan `retry`, satu-satunya dua sel c-rename.
  - Masing-masing 3 ulangan, urutan acak dengan seed config.
  - Dijalankan oleh `harness/pilot.sh`, yang juga mencatat `docker stats` dan `/proc/meminfo` tiap 10 s.
- **Timestamp loadgen memakai jam dinding** (mengganti keputusan lama yang menurunkannya dari monotonic).
  - Alasan: jam monotonic WSL tertinggal ~0,25 % dari jam dinding, sehingga timestamp loadgen bergeser
    sampai ~2 s terhadap log pod, `t_inject`, dan header pesan dalam satu run.
  - Perlindungan terhadap lompatan jam sekarang ditangani clock guard run.py.
  - Durasi (`latency_ms`, `late_ms`) dan jadwal tetap memakai monotonic. Lihat DEBUGLOG.md langkah 8.
- **Ekor latensi produce ~1 s tidak diubah.** Penyebabnya diduga timer flush laravel-kafka (1000 ms). Ekor ini
  bagian dari konfigurasi default baseline, dan dampaknya pada metrik dapat diabaikan.
- **Penguncian observasi dan definisi time-to-detect untuk gagal-diam:** diputuskan 2026-11-10, lihat entri
  berikut.

## 2026-11-10 — Langkah 8: jendela observasi dikunci dan time-to-detect per label

- **Observasi dikunci 600 s (pengguna).**
  - Nilai terbesar yang terukur di pilot: 42,6 s (lag bertahan) dan rollout 6,9 s.
  - Jendela versi campuran V1b diperkirakan ~194 s (`DEPLOY_GAP_S` 180 s ditambah dua rollout).
  - 600 s ≥ 2 × semua nilai itu.
  - Durasi lain tetap: pemanasan 180 s, drain maks. 300 s, reset maks. 180 s.
- **Time-to-detect per label (pengguna, opsi b).**
  - Sinyal hanya dihitung untuk label event yang ditunjuk `event_id`-nya:
    - HTTP 5xx dari loadgen;
    - log error producer dan consumer (consumer memakai header `x-event-id`, sehingga gagal dekode pun
      teratribusi).
  - Lag bertahan tidak punya `event_id`, sehingga diatribusikan ke `divergensi-gagal-konsumsi`.
  - `detection` di `oracle.json` adalah sinyal pertama dari label-label kelas run. Contoh: untuk divergensi,
    label `divergensi-tidak-diproduce` dan `divergensi-gagal-konsumsi`.
  - Kelas `tidak-berdampak` memakai sinyal insiden.
  - Disimpan juga: `detection.incident` (sinyal pertama dari label mana pun, definisi lama),
    `detection.by_label`, dan `detection.unattributed_signals`.
  - **Alasan:** RQ2 menanyakan di mana kegagalan pertama kali terlihat. Sinyal dari kegagalan keras sementara
    tidak boleh dianggap sebagai deteksi kegagalan diam yang terjadi bersamaan.
  - **Konsekuensi:** gagal-diam, menurut definisinya (tanpa error di log mana pun), selalu tidak terdeteksi
    dan tersensor pada batas observasi.

## 2026-11-10 — Langkah 9: matriks dijalankan dalam beberapa sesi

- **Keputusan (rencana disetujui pengguna):** 258 run (86 sel × rep 1–3) dijalankan oleh `harness/matrix.py` dalam
  sesi yang bisa berhenti dan dilanjutkan.
  - Pengguna tidak ingin menunggu ~61 jam sekaligus.
  - Run tidak bisa paralel, karena Kafka, SR, DB, dan kind dipakai bersama dan setiap run me-reset semuanya.
- **Satu urutan acak global** (seed config) dipotong berurutan per sesi, bukan dikelompokkan per V1a/V1b/V1c.
  Dengan begitu, efek sesi (reboot, kondisi host) tersebar acak ke semua sel. Setiap manifest mencatat
  `session_id` untuk analisis blok.
- **Run dianggap selesai** bila manifest `complete: true` **dan** punya `session_id`.
  - Run langkah 5, pilot, dan uji kering tidak dihitung, termasuk run pilot dengan bias jam loadgen yang
    berada di luar urutan global.
  - Folder yang tidak lengkap dibiarkan, dan run-nya diulang di folder baru.
- **Batas sesi:**
  - `--hours` (tidak memulai run yang akan melewati batas; estimasi 14 mnt, 19 mnt untuk `retry`);
  - `--max-runs`;
  - file `results/STOP` dan Ctrl-C pertama (berhenti setelah run berjalan selesai);
  - Ctrl-C kedua (membatalkan run berjalan).
- **Precheck jam yang menolak** bukan kegagalan.
  - Sesi menunggu 60 s lalu mencoba lagi, dan berhenti bila jam tidak stabil selama 30 menit.
  - Kegagalan run lain: sesi berhenti setelah 3 kegagalan berurutan.
- **`infra/preflight.sh`** dijalankan di awal setiap sesi: menyalakan stack data dan node kind setelah reboot,
  memuat image kontrak yang hilang, lalu memeriksa 3 broker, SR, dan deployment Ready.
- `run.py` membaca `KBJ_RESULTS_DIR` dan `KBJ_SESSION_ID`. `matrix.py` membaca `KBJ_RUN_SCRIPT` dan
  `KBJ_PRECHECK_RETRY_S`; keduanya hanya untuk `harness/matrix_selftest.sh`.

## 2026-11-11 — Jam WSL hanya mengikuti host: systemd-timesyncd dimatikan

- **Keputusan:**
  - `systemd-timesyncd` di distro Ubuntu WSL di-disable permanen. Jam guest hanya disinkronkan oleh
    Hyper-V timesync dari jam Windows.
  - `infra/preflight.sh` menolak memulai sesi bila timesyncd aktif.
- **Alasan:**
  - Jam Windows tertinggal 1,85 s dari NTP. Dua penyinkron yang berbeda acuan membuat jam dinding melompat
    ±0,5–1,8 s setiap 20–45 detik, sehingga precheck menolak run (DEBUGLOG 2026-11-11).
  - Yang dibutuhkan eksperimen adalah konsistensi antar-timestamp, bukan akurasi absolut terhadap NTP.
    Harness, pod kind, dan container memakai jam kernel VM yang sama, sehingga konsistensinya terjaga.
  - Disetujui pengguna.
- **Ancaman validitas:**
  - Sesi 1 (`s20261110-160542`, 42 run) berjalan dengan dua penyinkron aktif, dengan drift kumulatif
    1,1–3,8 s per run.
  - Saat analisis, time-to-detect sesi 1 harus dicek terhadap lompatan jam di antara `t_inject` dan sinyal
    pertama, misalnya dengan membandingkan distribusi per sesi lewat `session_id`.

## 2026-11-12 — Panjang sesi matriks dinaikkan menjadi 15 jam

- **Keputusan:** mulai sesi 3 (`s20261112-153947`), `matrix.py` dijalankan dengan `--hours 15` (~63 run
  per sesi), bukan 10 jam. Sisa 174 run selesai dalam 3 sesi, bukan 5.
- **Alasan:**
  - Permintaan pengguna, supaya matriks lebih cepat selesai.
  - Panjang sesi hanya parameter operasional. Setiap run me-reset topic, SR, kedua DB, dan pod, sehingga
    isi dan hasil run tidak bergantung pada posisinya dalam sesi.
  - Setelah timesyncd dimatikan, drift sesi 2 tetap ≤55 ms selama 10 jam tanpa tren naik.
  - Windows sempat masuk modern standby (layar mati) pada 2026-11-11 pukul 19:09 sampai 2026-11-12
    pukul 07:47, di tengah sesi 2. Run tetap normal (~840 s, drift ≤55 ms), jadi WSL tidak ditangguhkan.
- **Cara memantau:** untuk tiap sesi, cek tren drift dan memori di paruh akhir sesi. Kalau drift naik
  seiring uptime VM, sesi berikutnya kembali ke 10 jam.

## 2026-11-14 — Sesi 1 diulang, data lamanya diarsipkan

- **Keputusan:**
  - 42 run sesi 1 (`s20261110-160542`) dijalankan ulang dalam satu sesi dengan jam bersih.
  - Folder lamanya dipindahkan tanpa perubahan ke `results/_archive-session1-drift/`. `matrix.py` hanya
    membaca `results/*/manifest.json`, jadi 42 run itu dihitung belum dikerjakan.
  - Sebelum dipindahkan, seluruh `results/` (9.936 file, 4,4 GB) disalin ke
    `C:\Kuliah\kbj-testbed-results-2026-11-14\`. Salinannya diverifikasi dengan sha256, dan daftar
    checksum disimpan sebagai `SHA256SUMS` di folder itu.
- **Alasan** (perbandingan 42 run sesi 1 dengan dua ulangan bersih dari sel yang sama):
  - Kelas hasil dan titik deteksi pertama identik di ke-42 run. RQ1 tidak terpengaruh.
  - Selisih time-to-detect: median 138 ms, maks. 954 ms. Ini masih dalam sebaran antar-ulangan bersih
    (median 227 ms). Waktu pemulihan berselisih < 1 %.
  - Jendela versi campuran (1–4 s, dari header `x-produced-at`) berselisih median 813 ms, maks. 1,9 s.
    Selisih terbesarnya semua ke arah lebih pendek. Besarnya setara drift sesi 1, jadi ada risiko bias.
  - Biaya ulang hanya ~10 jam, dan ancaman validitas di DECISIONS 2026-11-11 hilang. Disetujui pengguna.
- **Pemakaian data arsip:** hanya sebagai pembanding, misalnya untuk menunjukkan bahwa drift jam tidak
  mengubah kelas hasil. Tidak masuk analisis utama.

## 2026-11-15 — Analisis matriks: `harness/analyze.py`

- **Keputusan:**
  - `harness/analyze.py` hanya membaca run matriks yang lengkap, yaitu folder `results/*/` yang punya
    `session_id`. Arsip sesi 1 tidak ikut dibaca.
  - Keluarannya: `results/analysis/runs.csv`, `cells.csv`, dan `report.md`. Analisisnya deskriptif.
- **Definisi metrik di laporan:**
  - **Pesan terdampak** = `affected` dari oracle dikurangi `pre_inject_not_ok`. Untuk `c-change-type`,
    1.800 baris pemanasan yang NIP-nya terpotong oleh migrasi tidak ikut dihitung (DECISIONS: `USING left(nip, 10)`).
  - **Tabel pemulihan** hanya memuat run yang punya pesan terdampak. Run tidak-berdampak (recovery 0 s)
    dikeluarkan.
- **Statistik (disetujui pengguna 2026-11-15):** analisis tetap deskriptif.
  - Kelas hasil identik di ketiga ulangan pada 86/86 sel, sehingga uji inferensial tidak menambah informasi.
  - Metrik waktu dilaporkan sebagai median dengan rentang min–maks.
- **Grafik paper (disetujui pengguna):**
  - `harness/figures.py` membaca `results/analysis/runs.csv` dan menulis `results/analysis/fig/`:
    fig1 (kelas hasil per perubahan), fig2 (titik deteksi pertama), fig3 (time-to-detect), masing-masing
    sebagai PDF dan PNG. Label grafik berbahasa Inggris, mengikuti bahasa paper.
  - matplotlib ditambahkan ke `harness/requirements.txt` dan dipasang dengan
    `uv pip install --only-binary :all:`.
  - Warna memakai slot kategorikal palet referensi skill dataviz, dalam urutan yang sudah tervalidasi.
    Validator palet (Node.js) tidak bisa dijalankan karena Node tidak terpasang. Sebagai gantinya, setiap
    segmen diberi label jumlah run, dan kategori gagal diam / tidak terdeteksi diberi arsiran, sehingga
    identitas kategori tidak bergantung pada warna saja.

## 2026-11-22 — Lengan "registrasi sebelum deploy" untuk revisi paper

- **Latar:** review internal paper (2026-11-18) menilai hasil Avro bisa dianggap artefak auto-register.
  Target paper sekarang jurnal Scopus Q1–Q2. Pengguna memilih Opsi 1: tanpa tolerant reader dan tanpa
  matriks baru. Konfigurasi naif 2026-11-09 tetap menjadi hasil utama; lengan ini tambahan.
- **`harness/compat_check.py`:** untuk {dto, entity} × {BACKWARD, FULL} × 5 skema v2, v1 didaftarkan di
  subject sementara `compat-check-<payload>-<mode>`, lalu `POST /compatibility/.../versions/latest?verbose=true`,
  lalu subject dihapus. Subject eksperimen tidak disentuh. Keluaran `results/analysis/compat.csv`.
  - Hasil 2026-11-22: rename-field, add-required, change-type ditolak di kedua mode; drop-field lolos BACKWARD,
    ditolak FULL; change-meaning lolos di kedua mode. Sama untuk dto dan entity. Konsisten dengan pola `sr_409`
    pada 258 run.
- **`harness/analyze.py` kolom `class_ci`** (diturunkan, tanpa run baru):
  - V1b Avro dengan skema v2 tidak kompatibel -> `dicegah-sebelum-deploy`.
  - V1b Avro dengan skema v2 kompatibel -> kelas teramati. Alasan: skema yang kompatibel berperilaku sama di
    runtime, entah didaftarkan otomatis atau lewat CI.
  - V1a Avro -> kelas teramati. Alasan: producer tetap menulis dengan skema v1 yang sudah terdaftar, dan
    kegagalannya encode error (36/36 run, sinyal pertama `producer_log`, 0 `sr_409`).
  - Hasil: dari 52 sel Avro, 28 tercegah; 12 V1a + 2 V1b tetap divergensi; 10 V1b tetap gagal-diam.
  - **Koreksi (2026-11-22, saat membaca ulang paper):** angka di atas hanya berlaku bila cek menahan seluruh
    perubahan, termasuk deploy consumer. Pada urutan consumer-first, consumer v2 sudah berjalan sebelum producer.
    Kolom dipecah menjadi `class_ci_change` (cek menahan seluruh perubahan: 28 tercegah, 14 divergensi,
    10 gagal-diam) dan `class_ci_producer` (cek hanya menahan deploy producer: 14 tercegah, 26 divergensi,
    12 gagal-diam). Pada asumsi kedua, sel consumer-first mewarisi kegagalan fase gap: gagal konsumsi, atau
    gagal-diam untuk drop-field FULL (1.814 pesan null selama gap).
- **Run konfirmasi: kode siap (2026-11-22), belum dijalankan.** Menunggu host longgar dan perintah pengguna.
  - Producer: env `AVRO_REGISTER=auto|ci` (`config/testbed.php`, `AvroSerde.php`). `auto` = baseline 258 run;
    `ci` mematikan `OPTION_REGISTER_MISSING_SCHEMAS/SUBJECTS`. Baseline `producer_env` di `cells.yaml`,
    ConfigMap, dan `infra/reset.sh` menyetel `AVRO_REGISTER=auto` secara eksplisit.
  - Harness (`run.py`): sel dengan `register: ci` mendaftarkan skema v1 saat reset (`registered_v1_id` di
    manifest). Langkah image producer V1b diberi `schema_check`: cek `/compatibility/.../latest`, lalu daftarkan
    v2 dan rollout, atau catat `blocked_pre_deploy` tanpa rollout. **Cek hanya menahan deploy producer**
    (asumsi `class_ci_producer`); consumer tetap di-rollout sesuai urutan sel.
  - 4 sel di `cells:` (di luar 86; `all_cells` menandai sel eksplisit `extra`, dan `matrix.py` melewatinya):
    `a-rename.dto.avro-backward.ci` (harapan: divergensi, encode error),
    `b-drop-field.dto.avro-backward.consumer-first.ci` (kompatibel, harapan: gagal-diam),
    `b-rename-field.dto.avro-backward.producer-first.ci` (producer diblokir; consumer v2 tetap di-rollout setelah
    gap, harapan: gagal konsumsi setelah gap; lihat koreksi di bawah),
    `b-rename-field.dto.avro-backward.consumer-first.ci` (producer diblokir, consumer v2 tetap gagal membaca v1,
    harapan: divergensi gagal-konsumsi sampai akhir run). 4 × 3 ulangan ≈ 3 jam.
  - Lint PHP (`php -l` di `kbj-php:8.5`) lolos untuk kedua file, 2026-11-22.
- **Koreksi angka paper:** selisih time-to-detect arsip sesi 1 vs run ulang adalah median absolut 129 ms
  (maks. 860 ms, n = 30), bukan 7 ms; jendela versi campuran header median +704 ms.
  - **Uji kering 4 sel `.ci` (2026-11-22, warmup 15 s, observe 60 s, gap 20 s):** semua `complete`, tanpa warning.
    a-rename: divergensi (548 tidak-diproduce, sinyal log producer). drop-field consumer-first: v2 lolos cek dan
    terdaftar, 567 gagal-diam tanpa sinyal. rename consumer-first: producer diblokir, 571 gagal konsumsi.
    rename producer-first: producer diblokir, lalu consumer v2 tetap di-rollout setelah gap dan gagal membaca v1
    (361 gagal konsumsi), bukan "semua ok" seperti harapan awal.
  - **Keputusan pengguna (2026-11-22): tim independen.** Bila cek hanya menahan producer, tim consumer tetap
    men-deploy sesuai jadwal (premis paper). Harness tidak diubah. `class_ci_producer` di `analyze.py` diubah:
    untuk skema v2 yang ditolak, di kedua urutan consumer v2 akhirnya membaca pesan v1, sehingga kelasnya
    diambil dari fase gap sel consumer-first pasangannya. Hasil: 0 dari 52 sel Avro tercegah; 38 divergensi,
    14 gagal-diam. Kegagalan berpindah dari tidak-diproduce (tidak bisa di-replay dari topic) ke gagal konsumsi
    (event masih di topic), dan drop-field FULL menjadi gagal-diam. `class_ci_change` (cek menahan seluruh
    perubahan, 28 tercegah) tetap dihitung sebagai pembanding, tetapi bukan asumsi utama.
  - **Run konfirmasi durasi penuh (2026-11-22 15:07–17:55, `harness/confirm_ci.py`, 12 run, semua `complete`,
    rc 0, tanpa warning, drift ≤ 38 ms):** ke-12 run memberi kelas yang sama dengan `class_ci_producer`.
    - a-rename r1–3: divergensi, 5.954–5.956 tidak-diproduce, 44–46 gagal-keras (sama dengan run auto: 37–46,
      permintaan saat rollout producer), sinyal pertama `producer_log` 2,3–3,0 s.
    - b-drop-field consumer-first r1–3: v2 lolos cek dan terdaftar; 5.975–5.978 gagal-diam; tidak terdeteksi (censored).
    - b-rename-field consumer-first r1–3: producer diblokir; 5.968–5.977 gagal konsumsi; `consumer_log` 1,9–3,4 s.
    - b-rename-field producer-first r1–3: producer diblokir; 1.800 pesan gap ok; 4.170–4.173 gagal konsumsi setelah
      rollout consumer v2; `consumer_log` 182–183 s. Tidak ada pesan tidak-diproduce di sel `b-*`.
    Paper: TODO Part C diganti paragraf hasil konfirmasi.
- **Paper (2026-11-22, atas permintaan pengguna):** paragraf "Deterministic outcomes still had to be measured"
  ditambahkan di Discussion (H2, H5, mekanisme H3 pada V1a, dan derivasi lengan pre-deploy yang dikoreksi uji
  kering). Paragraf clock drift di Experiment Execution dipadatkan: tetap disebut karena TTD dan jendela versi
  campuran membandingkan timestamp antarproses, dan run yang dikecualikan ada di arsip data; angka 129 ms / 0,7 s
  dihapus dari paper. Bullet drift di Threats diganti bullet bahwa ulangan menguji stabilitas kelas, bukan inferensi
  statistik (selisih pesan terdampak antarulangan maks. 96 = 1,6%, dari `results/analysis/cells.csv`).
