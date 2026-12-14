# DEBUGLOG

Format: tanggal, langkah, gejala, penyebab, perbaikan.

## 2026-11-04 — Langkah 0: pemasangan dependensi harness

- **Gejala:** `uv pip install -r harness/requirements.txt` di Python 3.15 gagal:
  `error: [Errno 13] Permission denied: 'cc'` saat build paket berlisensi Apache.
- **Penyebab:** tanpa `--only-binary`, uv memilih confluent-kafka 2.16.1 (sdist untuk cp315) dan
  mencoba kompilasi, padahal compiler C tidak terpasang. Dengan `--only-binary`, resolusi jatuh ke
  4.4.0b1 (beta). Uji sebelumnya juga timeout karena unduhan SciPy (33.7 MiB) lambat.
- **Perbaikan:** fallback ke Python 3.13 (lihat DECISIONS.md), pasang dengan
  `--only-binary :all:` dan `UV_HTTP_TIMEOUT=300`. Semua paket berhasil dari wheel.

## 2026-11-04 — Langkah 1: healthcheck Schema Registry selalu unhealthy

- **Gejala:** `docker compose up --wait` gagal: `container kbj-smoke-schema-registry-1 is unhealthy`,
  padahal log SR menunjukkan `Server started, listening for requests...`.
- **Penyebab:** image `confluentinc/cp-schema-registry:8.3.1` tidak menyertakan `curl` maupun `wget`.
- **Perbaikan:** healthcheck memakai `bash` + `/dev/tcp/localhost/8081` dan cek `200 OK`.
  Pola yang sama dipakai untuk compose langkah 2.

## 2026-11-04 — Langkah 1: peringatan deprecation PHP 8.5 di stdout (belum diperbaiki, untuk langkah 3)

- **Gejala:** `Deprecated: FlixTech\SchemaRegistryApi\Registry\CachedRegistry::__construct():
  Implicitly marking parameter $hashAlgoFunc as nullable is deprecated` tercetak sebagai teks biasa.
- **Dampak:** merusak log JSON satu baris di stdout yang diparse harness.
- **Rencana:** di image aplikasi, `display_errors=stderr` + `error_reporting=E_ALL & ~E_DEPRECATED`;
  di Laravel deprecation dialihkan ke channel log `null` (default). Verifikasi di langkah 3.

## 2026-11-04 — Langkah 2: cek DNS dari pod kind tampak gagal

- **Gejala 1:** `nslookup kafka-1` di busybox mencetak NXDOMAIN untuk setiap search domain
  (`kafka-1.default.svc.cluster.local`, dst.) dan exit 1, padahal `nc kafka-1 9092` berhasil.
- **Penyebab:** perilaku nslookup busybox saat ekspansi search domain; resolver libc tetap berhasil.
- **Perbaikan:** query FQDN dengan titik di belakang (`kafka-1.`), lihat `infra/netcheck.sh`.
- **Gejala 2:** baris awal output `kubectl run --rm -i` hilang (`couldn't attach to pod ...
  falling back to streaming logs`).
- **Penyebab:** pod sudah selesai sebelum attach.
- **Perbaikan:** `kubectl run` tanpa `-i`, lalu `kubectl wait --for=jsonpath={.status.phase}=Succeeded`,
  lalu `kubectl logs`.

## 2026-11-04 — Langkah 3: composer, flix-tech vs fork laravel-kafka

- **Gejala:** `composer require mateusjunges/laravel-kafka flix-tech/avro-serde-php` gagal
  (guzzlehttp/promises 3.1.0 terkunci vs `^1.4|^2.0`); dengan `-W` terpasang tetapi autoload fatal:
  `Cannot redeclare function FlixTech\SchemaRegistryApi\Requests\allSubjectsRequest()`.
  `composer remove` ikut gagal karena skrip `package:discover` memuat autoload yang sama.
- **Penyebab:** laravel-kafka 2.13 membawa fork dengan namespace identik.
- **Perbaikan:** `composer remove -W --no-scripts flix-tech/avro-serde-php`, lalu
  `composer dump-autoload`. Lihat DECISIONS.md.

## 2026-11-04 — Langkah 3: produce gagal, broker null

- **Gejala:** POST -> HTTP 500, log `produce_failed`: `Config::__construct(): Argument #1 ($broker)
  must be of type string, null given`. Baris sudah ada di db-source (jalur H3 terlihat).
- **Penyebab:** `config('kafka.brokers')` null; paket tidak `mergeConfigFrom`, hanya `publishes`.
- **Perbaikan:** salin `vendor/mateusjunges/laravel-kafka/config/kafka.php` ke `config/kafka.php`.

## 2026-11-04 — Langkah 3: latensi produce 1.5–17 detik

- **Gejala:** POST pertama 17.3 s; request berikutnya 1.4–6.7 s. Probe di pod (`docker/probe.php`)
  menunjukkan send laravel-kafka 262–2060 ms, dengan log librdkafka
  `Failed to connect to broker at [kafka-1.kind]:9092: Network is unreachable`.
- **Penyebab:** DNS Docker di jaringan `kind` (dual-stack) mengembalikan AAAA; pod kind hanya punya
  rute IPv4. librdkafka mencoba IPv6 dulu lalu fallback.
- **Perbaikan:** `broker.address.family=v4` (env `KAFKA_BROKER_ADDRESS_FAMILY`). Send turun ke
  35–42 ms; request p50 0.33 s.

## 2026-11-04 — Langkah 4: throughput producer < 10 req/s, KRaft tidak stabil

- **Gejala:** uji 20 s pada 10 req/s: data benar (200/200/200) tetapi latensi p50 7.8 s, p99 16.5 s;
  loadgen butuh 30 s. Benchmark tertutup: 2.5–14 req/s. Broker kafka-2/kafka-3 ~200% CPU saat
  hampir idle; log KRaft berisi pemilihan ulang controller berulang (`NotControllerException`,
  `Did not receive fetch request from the majority of the voters`). Load average VM WSL2 ~35 pada
  8 vCPU, 54% sys, memori bebas 211 MB.
- **Penyebab:** healthcheck compose `kafka-broker-api-versions.sh` menyalakan JVM setiap 5 s di
  setiap broker; JVM itu mewarisi `KAFKA_HEAP_OPTS=-Xms512m -Xmx512m`. Terlihat di `top --pid=host`
  sebagai `BrokerApiVersionsCommand`. Skrip drain juga memanggil `kafka-consumer-groups.sh` (JVM)
  setiap 5 s.
- **Perbaikan:** healthcheck TCP `bash -c 'exec 3<>/dev/tcp/localhost/9092'`; lag lewat
  `harness/lag.py`. Broker dibuat ulang (`up -d --force-recreate`, tanpa menghapus volume). CPU broker
  idle turun ke 10–24%, quorum stabil, benchmark c=12 naik ke 19.5 req/s.
- **Sisa:** `produce_ms` bimodal (p50 36 ms, p90 ~1050 ms); satu dari sepuluh producer baru butuh
  ~1 s. CoreDNS melaporkan health check > 1 s, tanda latensi penjadwalan CPU saat host masih pulih
  dari beban sebelumnya. Dipantau di run 10 menit.

## 2026-11-04 — Langkah 4: run 10 menit, 7 request hilang karena stall host (BELUM SELESAI)

- **Hasil:** 6000 request; 5967 HTTP 201, 33 timeout klien (30 s). S = T = D = 5993 identik
  (tanpa divergensi internal). 7 request tidak pernah sampai DB: `Connection reset by peer`.
- **Pola:** stall episodik di menit 4, 7, 8 (client p99 16–30 s); menit lain p50 63–205 ms.
  `db_ms` max 11.5 s dan `produce_ms` max 12.7 s pada waktu yang sama -> seluruh host berhenti
  sejenak, bukan aplikasi. Selama stall 12 worker `php -S` (3 pod × 4) penuh; antrean sebelum PHP
  mulai p99 12.5 s, max 29 s; sebagian koneksi di-reset.
- **Kondisi host setelah run:** memori bebas VM WSL2 88 MB (cache 3.3 GB, swap 130 MB terpakai);
  `/init services` (server file Plan 9 untuk akses `\\wsl.localhost` dari Windows) ~17% total CPU.
  Dugaan: file watcher/indexer VS Code pada folder UNC (termasuk `vendor/`, `results/`, `.venv/`).
- **Bug loadgen:** `late_ms` negatif (p50 −604 ms) karena jadwal memakai jam monotonic tetapi
  `t_sent` jam dinding; jam WSL bergeser selama run. Diperbaiki: semua timestamp dari satu basis
  monotonic.
- **Status:** menunggu keputusan pengguna (lihat laporan langkah 4).

## 2026-11-04 — Langkah 4: run ulang (8 worker, folder UNC dilepas) lebih buruk; host Windows kehabisan RAM

- **Hasil run ulang:** 5652 HTTP 201, 348 timeout; S=5937, T=D=5919 -> **S−T = 18** (DB commit lalu
  produce gagal, 37 baris log error producer). Load average VM WSL2 naik ke 62. `/init services`
  tetap ~21% CPU walau folder UNC sudah dilepas dari workspace -> dugaan watcher VS Code bukan
  penyebab utama. 8 worker per pod menambah perebutan CPU.
- **Sisi Windows (saat testbed idle):** CPU host rata-rata 79%; **RAM bebas Windows 263 MB dari
  16 GB**; power plan Balanced; baterai 91% (status 2 = terhubung AC). Proses Windows teratas:
  com.docker.backend, VS Code, Docker Desktop, Chrome, Edge.
- **Kesimpulan:** host fisik kekurangan memori (VM WSL2 8 GB + aplikasi Windows) sehingga Windows
  melakukan paging dan VM berhenti sejenak secara periodik. Ini masalah lingkungan, bukan bug
  testbed. Butuh tindakan pengguna di sisi Windows.

## 2026-11-04 — Langkah 4: run 10 menit lolos (4 worker, host lega) — SELESAI

- **Perubahan sebelum run:** `PHP_CLI_SERVER_WORKERS` kembali ke 4 (keputusan pengguna); image
  `producer:v1` di-build ulang, ConfigMap di-apply, `rollout restart`; ketiga pod terverifikasi
  `PHP_CLI_SERVER_WORKERS=4`. Host: RAM bebas Windows 1.9 GB (sebelumnya 263 MB), load average
  WSL2 idle 0.78–1.27. Power plan tetap Balanced.
- **Hasil** (`results/step4-baseline-20261104-161345`):
  - loadgen: 6000 request, 6000 `event_id` unik, `{201: 6000}`, 0 gagal, 599.9 s.
  - S = 6000, T = 6000 (partisi 0/1/2 = 2047/1969/1984), D = 6000; S−T = T−S = T−D = D−T = 0;
    selisih nilai S vs T = 0, S vs D = 0. **`RESULT: IDENTICAL`.**
  - Drain: lag 0 langsung saat beban berhenti.
  - Latensi request p50 28 ms, p95 57 ms, p99 229 ms, max 1397 ms; keterlambatan jadwal p99 1 ms,
    max 13 ms.
  - Baris log `"level":"error"`: producer 0, consumer 0.
  - Memori puncak: kafka-1/2/3 711/683/666 MiB, SR 333, kind node 1645, Prometheus 107, DB 35/36,
    exporter 19; total 4234 MiB.
  - Load average 1 menit selama run 0.34–2.39.
- **Kesimpulan:** kegagalan dua run sebelumnya berasal dari kekurangan memori host Windows. Dengan
  host lega dan 4 worker, baseline bersih.

## 2026-11-04 — Langkah 4: verifikasi ulang dengan WSL `processors=4` — lolos, ekor latensi naik

- **Persiapan:** `.wslconfig` `processors=4`, `wsl --shutdown`. Setelahnya `nproc` = 4, Docker NCPU = 4.
  Container compose berhenti (exit 255) kecuali kafka-exporter -> `docker compose up -d --wait`, lalu
  restart policy ditambahkan (DECISIONS.md). Ikut hidup kembali karena restart policy-nya sendiri:
  cluster kind lain `mylab99` (worker, `on-failure`) dan `proxy`/`proxy-companion` (`always`); tidak
  ada di run 8 vCPU.
- **Hasil** (`results/step4-baseline-20261104-163920`): `{201: 6000}`, S = T = D = 6000, semua selisih
  0, **`RESULT: IDENTICAL`**, lag 0 saat beban berhenti, error log 0, memori puncak total 4074 MiB.
- **Latensi:** p50 29 ms (sebelumnya 28), **p95 1030 ms (57), p99 1081 ms (229)**, max 1598 ms.
  Merata di semua menit (64→27–50 request > 900 ms per menit), bukan stall episodik.
  Sumbernya `produce_ms`: p95 1008 ms, 427 dari 6000 > 900 ms (run 8 vCPU: 53). `db_ms` tidak
  berubah (p95 31 ms). Nilai ~1000 ms = satu putaran `flush(1000)` laravel-kafka habis sebelum
  delivery report datang, pada producer baru per request.
- **Load average 1 menit:** 5.7 saat start (JVM baru naik), turun ke 1.1–2.4 selama beban.
- **Penyebab belum dipisahkan:** 4 vCPU vs container `mylab99`/`proxy` yang ikut berjalan. Tidak
  memengaruhi kriteria langkah 4 (tidak ada timeout/divergensi), tetapi relevan untuk metrik waktu
  (time-to-detect) di pilot. Dibawa ke pengguna.

## 2026-11-04 — Langkah 4: run 4 vCPU tanpa container lain — ekor ~1 s tetap ada

- **Persiapan:** pengguna mematikan `mylab99-*`, `proxy`, `proxy-companion`; terverifikasi `docker ps -a`
  hanya 8 container testbed + `kbj-control-plane` yang Up. Load sebelum run 1.29.
- **Hasil** (`results/step4-baseline-20261104-165431`): `{201: 6000}`, S = T = D = 6000,
  **`RESULT: IDENTICAL`**, error log 0, memori puncak 3763 MiB, load 1 menit 0.66–3.28.
  Latensi p50 24, **p95 1022, p99 1041**, max 1304 ms; menit 1–9 masing-masing 30–41 request > 900 ms.
- **Container lain bukan penyebab.** CPU juga bukan (load ~1 dari 4).
- **Bentuk ekor:** `produce_ms` bimodal tajam: < 100 ms atau 1003–1011 ms (median 1008), merata di
  ketiga pod. Ini timer ~1 s di jalur produce, bukan antrean CPU (yang akan menyebar). Sudah ada di
  run 8 vCPU (53 dari 6000, 0.9%); di 4 vCPU ~350 dari 6000 (~6%).
- **Hipotesis SYN retransmit (RTO awal 1 s) ditolak:** `/proc/net/netstat` pod producer
  `TCPSynRetrans=0`, `AttemptFails=0`, `RetransSegs` 54–68 per pod (vs ~777 request lambat sejak pod
  start). Broker: `TCPSynRetrans=0`.
- **Kandidat tersisa (belum diuji):** perilaku librdkafka di producer baru per request (metadata
  bootstrap/leader atau interval wakeup broker thread) yang terpotong oleh satu putaran
  `flush(1000)`; makin sering saat vCPU lebih sedikit.
- **Bug kecil harness:** `step4-run.sh` mengambil `kubectl logs --tail=-1`, sehingga `producer.log`
  memuat run sebelumnya bila pod tidak di-restart (run ini: 12000 baris `produced`). Analisis di
  atas memakai selisih. `run.py` (langkah 5) harus memakai `--since-time=<t_reset>`.

## 2026-11-05 — Langkah 4: kembali ke `processors=8`, run verifikasi — lolos, ekor kembali ~1%

- **Persiapan:** `.wslconfig` `processors=8`, `wsl --shutdown`; `nproc` = 8, Docker NCPU = 8.
  Container testbed dan node kind ternyata sudah berhenti rapi ~6 jam sebelumnya (exit 143/0);
  `unless-stopped` tidak menghidupkan container yang dihentikan manual. Dihidupkan dengan
  `docker start kbj-control-plane` + `docker compose start` (tanpa recreate, volume utuh).
  `mylab99-*`, `proxy`, `proxy-companion` tetap mati.
- **Hasil** (`results/step4-baseline-20261105-155042`): `{201: 6000}`, S = T = D = 6000, semua selisih 0,
  **`RESULT: IDENTICAL`**, lag 0 saat beban berhenti, error log 0, memori puncak 3578 MiB, load
  1 menit 0.65–3.70.
- **Latensi:** p50 25, p95 54, p99 567, max 1639 ms. `produce_ms` > 900 ms: **61 dari 6000 (1.0%)**,
  merata di tiga pod (19–23 per pod), median 1014 ms; sama dengan run 8 vCPU 2026-11-04 (0.9%) dan
  jauh di bawah 4 vCPU (~6%). Menit 0 sedikit lebih tinggi (p95 269 ms, 13 lambat), sisanya
  p95 42–75 ms.
- **Satu pencilan:** satu request dengan `db_ms` 5490 dan `produce_ms` 5477 (jeda bersamaan di dua
  jalur -> stall singkat host/VM, bukan aplikasi). Tidak menimbulkan timeout.
- **Kesimpulan:** konfigurasi 8 vCPU terkonfirmasi sebagai baseline langkah 4. Ekor ~1 s (≈1%) adalah
  karakteristik baseline; penyebab pastinya (librdkafka, producer baru per request) belum diuji.

## 2026-11-06 — Langkah 5: daemon Docker macet setelah `wsl --shutdown` hari sebelumnya

- **Gejala:** `docker info`/`docker version`/`docker ps` di WSL menggantung (`timeout 15` -> rc 124);
  socket `/var/run/docker.sock` ada, proses Docker Desktop di Windows berjalan sejak 2026-11-05 09:08 dan
  `docker desktop status` melaporkan `running`.
- **Penyebab (dugaan):** Docker Desktop dimulai sebelum `wsl --shutdown` 2026-11-05; engine di distro
  `docker-desktop` tidak pulih bersih.
- **Perbaikan:** `docker desktop restart` mematikan Docker Desktop tetapi tidak menyalakannya lagi
  (timeout 240 s, pipe `dockerDesktopLinuxEngine` hilang); dinyalakan manual dengan
  `Start-Process "C:\Program Files\Docker\Docker\Docker Desktop.exe"`; daemon menjawab ~15 s kemudian.
- **Setelahnya:** container testbed tetap mati (sudah dihentikan manual ~23 jam sebelumnya; exit 143/0,
  `unless-stopped` tidak menghidupkan container yang dihentikan manual) -> `docker compose start`. Node
  kind dan `mylab99-*`/`proxy*` hidup lagi sendiri; yang terakhir dihentikan (keputusan pengguna).
- **Catatan untuk matriks (langkah 9):** setelah restart Docker/WSL, cek `docker ps` dulu; jangan memakai
  `docker desktop restart` tanpa memastikan Docker Desktop menyala lagi.

## 2026-11-06 — Langkah 5: uji kering `run.py` (warmup 30 s, observe 60 s)

- **Hasil pertama:** berjalan dari awal sampai akhir (109 s). 300 ok, 52 gagal-keras (rollout 7.1 s),
  548 gagal-diam (`unit_kerja` null), deteksi pertama `loadgen_http_5xx`; log ketiga ReplicaSet producer
  (pra-reset, baseline, injeksi) tertangkap, termasuk pod yang sudah dihapus.
- **Artefak:** TTD −3 ms dan 1 event gagal-keras "sebelum t_inject", karena `t_inject` diambil dari akhir
  ALTER. **Perbaikan:** `t_inject` = awal langkah pertama; cek pra-injeksi memakai `t_done`.

## 2026-11-06 — Langkah 5: run penuh pertama tidak valid — host sleep 5,4 jam saat pemanasan

- **Run:** `results/a-rename.dto.json.r1.20261106-162429`, rc 0, `complete: true`, tetapi beban mulai
  16:24:48 dan injeksi 21:53:32 (seharusnya +180 s); total 20 383 s.
- **Bukti:** log producer dan sampler lag kosong 16:25:31 -> 21:51:21 (19 549 s). Event log Windows
  Kernel-Power 42 "The system is entering sleep" 16:25:30, alasan "Application API".
- **Akibat:** loadgen menurunkan timestamp dari jam monotonic (tidak berjalan selama sleep), sedangkan jam
  dinding WSL/pod disinkronkan maju setelah bangun -> selisih 5,4 jam. Jendela label −19,5 juta ms,
  sinyal HTTP 5xx tidak terdeteksi (tampak sebelum injeksi), peringatan "5907 gagal-diam sebelum
  t_inject", waktu pemulihan salah. Label per event (1723 ok / 170 gagal-keras / 5907 gagal-diam)
  kemungkinan benar, tetapi run tidak bersih. Folder run dibiarkan (tidak dihapus).
- **Perbaikan:** pengguna mematikan sleep dari UI Windows (`STANDBYIDLE` AC/DC = 0; catatan: `HIBERNATEIDLE`
  masih 900 s). `run.py` diberi pengaman jam (DECISIONS 2026-11-06): drift > 5 s di batas fase mana pun
  -> run dihentikan, `invalid: "host_suspend"`, `complete: false`. Diuji dengan lompatan jam simulasi
  19 549 s -> `HostSuspended` di fase warmup.

## 2026-11-09 — Langkah 5: pengaman jam menghentikan run ulang — VM WSL2 membeku berkala (bukan sleep)

- **Run:** `results/a-rename.dto.json.r1.20261109-091057` dihentikan di akhir pemanasan:
  `HostSuspended: clock drift 16.4 s at warmup`. Tidak ada event sleep Windows; celah log terbesar 3.1 s.
- **Pola:** selisih (ts log pod − `t_done` loadgen) naik bertahap ~2.72 s setiap ~30 s (−25, 2720, 5447,
  8172, ... 16359 ms); celah log pod ~3.1 s setiap ~33 s di producer dan consumer sekaligus.
- **Pengukuran langsung:** `sleep 60` di WSL -> jam monotonic WSL +60.3 s, jam dinding WSL +65.8 s, Windows
  +66.2 s (termasuk overhead `wsl.exe`). Jam monotonic tertinggal ~8 %; jam dinding mengikuti Windows.
- **Bukan kalibrasi clocksource:** ganti runtime ke `hyperv_clocksource_tsc_page` memberi hasil sama
  (60.3 vs 65.7 s); dikembalikan ke `tsc`. Kesimpulan: VM dihentikan sementara oleh host (~2.7 s per
  ~33 s); CLOCK_MONOTONIC tidak berjalan selama VM berhenti, jam dinding dikoreksi sesudahnya.
- **Kondisi host saat itu:** RAM bebas Windows 1.47 GB dari 16 GB; paging 276–4893 page/s; working set
  `vmmemWSL` 3050 MB (VM 8 GB -> sebagian memori VM di-page-out Windows); Chrome (~1.4 GB total), Zoom,
  VS Code berjalan; power plan Balanced; baterai 91 % (AC). Satu panggilan `wsl.exe` timeout
  (`Wsl/Service/WSAETIMEDOUT`).
- **Dampak ke data lama:** run langkah 4 2026-11-05 (`step4-baseline-20261105-155042`) juga terkena:
  loadgen 599.9 s monotonic vs 649.4 s jam dinding (+8.2 %), sehingga laju nyata ~9.2 req/s. Run
  2026-11-04 tidak (600.3–601.1 s).
- **Dugaan penyebab:** tekanan memori host Windows -> memori VM di-page-out dan VM berhenti saat menyentuhnya.
  Belum dipastikan; butuh tindakan di sisi Windows (lihat laporan ke pengguna).
- **Perbaikan:** pengguna menutup Chrome dan Zoom serta menyalakan overlay daya "Best performance"
  (`ded574b5-...`). Ukur ulang: `sleep 60` -> monotonic 60.02 s, jam dinding 60.02 s (drift −1 ms),
  tanpa celah >1.5 s; Windows 60.20 s. RAM bebas 3.3 GB, paging 0–1316 page/s, `vmmemWSL` 3575 MB.
  Run penuh diulang setelahnya.

## 2026-11-09 — Langkah 5: run penuh a-rename.dto.json r1 bersih

- **Run:** `results/a-rename.dto.json.r1.20261109-135040`, 793.5 s, `complete: true`, tanpa `invalid`.
  Pemeriksaan jam per fase: −3, −7, 9, 10, 10 ms. Selisih ts pod − `t_done` loadgen −13..11 ms sepanjang run.
- **Oracle:** kelas `gagal-diam`; ok 1800 (pemanasan), gagal-keras 42 (0–6.5 s setelah injeksi, pod lama),
  gagal-diam 5958 (`unit_kerja` null di tujuan). S = T = D = 7758 dari 7800 request, duplikat 0.
- **Deteksi:** pertama `producer_log` 43 ms (loadgen 5xx 48 ms); tidak ada sinyal consumer, SR, DB tujuan,
  atau lag (lag maks 1). Gagal-diam sendiri tidak terdeteksi oleh sinyal mana pun.
- **Versi campuran:** pod producer dua ReplicaSet 4.6 s, rollout 6.6 s; header `x-schema-version` tidak
  berubah (injeksi V1a tidak mengganti image). Pemulihan: censored (gagal-diam berlanjut sampai akhir beban).
- Jeda log consumer 2.8 s tepat setelah injeksi = tidak ada pesan baru selama request gagal (bukan VM beku).

## 2026-11-09 — Run ulang langkah 4: reset tidak jalan (bit eksekusi hilang)

- **Gejala:** `results/step4-baseline-20261109-140844` (tidak valid, disimpan):
  `infra/step4-run.sh: line 14: infra/reset.sh: Permission denied`; skrip tetap lanjut (tanpa `set -e`)
  di atas kondisi sisa injeksi langkah 5, lalu `stcheck.py` gagal `column "unit_kerja" does not exist`.
- **Penyebab:** mengedit file lewat path Windows `\\wsl.localhost\...` mengubah mode 100755 -> 100644
  (`git diff --summary`). Selain itu `reset.sh` lama tidak mengembalikan env producer yang diubah
  `kubectl set env` oleh `run.py` (`SOURCE_COLUMN_MAP=unit_kerja=unit` tertinggal).
- **Perbaikan:** `chmod +x` lagi; `step4-run.sh` memanggil `bash infra/reset.sh` dan berhenti jika gagal;
  `reset.sh` mengembalikan env producer baseline. Setelah mengedit skrip lewat path Windows, periksa
  `git diff --summary` sebelum commit.
- **Run ulang bersih:** `results/step4-baseline-20261109-142304`: `RESULT: IDENTICAL`, S = T = D = 6000,
  `{201: 6000}`, error log 0. Loadgen 599.9 s monotonic vs 599.997 s jam dinding (tanpa drift; run 11-05
  649.4 s). Latensi p50 23, p95 42, p99 63, maks 1055 ms (11-05: p99 229 ms, terdistorsi pembekuan VM).
  Lateness jadwal p99 0 ms. Memori puncak total 4219 MiB. Menggantikan bukti langkah 4 tanggal 11-05.
- **Uji pemeriksaan jam awal:** run kering `a-rename.dto.json.r0.20261109-143441`: `clock_precheck`
  45 s, drift 9 ms, ok; run lengkap, kelas gagal-diam seperti run penuh.

## 2026-11-09 — Langkah 6: uji 7 kombinasi tanpa injeksi (durasi pendek)

- **Hasil:** ke-7 sel `none.*` (pemanasan 30 s, observasi 60 s) berkelas `tidak-berdampak`, 900 `ok`,
  S = T = D = 900, duplikat 0, `decode_error` 0, error log producer/consumer 0, drift precheck 0–11 ms.
  Avro: satu versi skema per run dengan kompatibilitas sesuai sel (`BACKWARD`/`FULL`).
  `none.dto.json.retry`: consumer `ERROR_POLICY=retry`, tanpa `consume_failed`.
- **Pengamatan latensi (bukan bug, belum diselidiki):** ada request dengan `produce_ms` ~1 s
  (DB selalu < 900 ms). JSON 4–7 per 900 request (p99 produce 27–108 ms); Avro 10–17 per 900
  (p99 produce ~1010 ms, p99 request ~1030 ms). Pola ~1 s juga ada di baseline langkah 4 (maks 1055 ms).
  Dugaan: setup koneksi librdkafka/Guzzle per request (`php -S` mem-boot ulang per request); Avro
  menambah satu koneksi HTTP ke SR. Perlu dilihat lagi di pilot (langkah 8) bila memengaruhi metrik.
- **Bit eksekusi** dua file PHP consumer sempat berubah 755 -> 644 karena diedit lewat path Windows;
  dikembalikan sebelum commit.

## 2026-11-09 — Langkah 7: detektor `sr_409` salah ke dua arah

- **Gejala (uji 13 sel, satu per perubahan):**
  - Pada `b-rename-field.dto.avro-backward.producer-first` dan `b-drop-field.entity.avro-full.consumer-first`,
    produce ditolak SR (`produce_failed: Unknown error code "40901"`), tetapi sinyal `sr_409` kosong.
  - Sebaliknya, `a-rename.entity.avro-backward` dan `a-type.dto.avro-backward` mendapat `sr_409` palsu
    (25–29 s setelah injeksi), padahal di sana tidak ada penolakan SR.
- **Penyebab:** regex `\b409\b|incompatible`.
  - SR membalas HTTP 409 dengan `error_code` 40901, dan client registry
    (`mateusjunges/confluent-schema-registry-api`) tidak mengenal kode itu, sehingga muncul
    `Unknown error code "40901"`. Kode ini tidak cocok dengan `\b409\b`.
  - Pesan gagal encode Avro (`Could not encode record with given Schema`) memuat dump record, misalnya
    `'id' => 409`, yang cocok dengan `\b409\b`.
- **Perbaikan:** `SR_CONFLICT = error code "?409\d*|incompatible`. Oracle dijalankan ulang pada empat run itu:
  `sr_409` hanya muncul di dua sel V1b (2708 ms dan 22589 ms setelah injeksi).

## 2026-11-09 — Langkah 7: uji kering 86 sel

- **Perintah:** `run.py --cell <id> --rep 0 --dur warmup=15 --dur observe=60 --dur drain_max=30
  --dur deploy_gap=20` untuk setiap sel non-baseline dari `run.py --list`. Ringkasan per sel ada di
  `results/step7-dryrun.tsv`; durasi total sekitar 4 jam.
- **Hasil:** 86/86 rc=0 dan `manifest.complete=True`. Tidak ada run yang ditolak clock guard.
- **Kelas (durasi kering, bukan hasil eksperimen):**
  - V1a: divergensi 16, gagal-diam 2 (`a-rename`/`a-drop` dto/json, jalur H1).
  - V1b: divergensi 38, gagal-diam 16 (semua 12 `b-change-meaning`, serta `b-drop-field` json/avro-backward
    consumer-first), tidak-berdampak 6 (`b-add-required` json producer-first; `b-change-type` json).
  - V1c: divergensi 8.
- **Peringatan "not-ok events before t_inject":**
  - `a-rename.entity.avro-full`: 1 `gagal-keras`.
  - Sel `c-*`: 1 `divergensi-gagal-konsumsi`.

  *Dikoreksi di langkah 8:* awalnya saya kira ini efek batas, yaitu request atau pesan yang masih dalam
  perjalanan saat injeksi. Ternyata bukan. Penyebabnya bug skala jam loadgen (lihat entri langkah 8
  "timestamp loadgen tertinggal dari jam dinding"): timestamp loadgen tertinggal ~21 ms setelah pemanasan
  15 s, sehingga request yang sebenarnya dikirim setelah injeksi tercatat sebelum injeksi.
  - `c-change-type`: 150 `gagal-diam` pada baris pemanasan. Ini disengaja (`USING left(nip, 10)`, keputusan
    "isi data lama").
- **`drain limit reached, lag left 600`** pada sel V1c `retry`: partisi tertahan sesuai kebijakan retry,
  dan batas drain kering hanya 30 s.

## 2026-11-09 — Langkah 8: timestamp loadgen tertinggal dari jam dinding

- **Gejala (pilot, 12 run durasi penuh):**
  - Setiap run punya 3–5 event `not-ok` "sebelum t_inject".
  - Pada a-rename, request yang dijadwalkan sampai 455 ms sebelum ALTER gagal dengan `db_insert_failed`,
    padahal latensinya hanya 16–29 ms. Jadi bukan antrean.
- **Diagnosis:**
  - Untuk event yang sama, selisih `ts` log producer − `t_done` loadgen naik terus sepanjang run:
    sekitar −10 ms di awal, +300–470 ms saat injeksi, dan +1,4–2,0 s di akhir.
  - Kenaikan ini sama persis dengan `clock_checks` run.py (drift jam dinding vs monotonic).
  - Loadgen menurunkan timestamp epoch dari jam monotonic (keputusan lama untuk menahan lompatan jam saat
    host tidur). Jam monotonic WSL tertinggal ~0,25 % dari jam dinding. Precheck mengukur 78–172 ms per 45 s,
    padahal di langkah 6 hanya 0–11 ms.
  - Semua sumber lain berskala jam dinding: log pod, `t_inject`, header `x-produced-at`, dan Prometheus.
- **Dampak pada data pilot:**
  - Kelas run dan jumlah label tidak terpengaruh, karena dihitung per event.
  - Yang terpengaruh: penanda "sebelum t_inject", jendela waktu per label, dan sinyal `loadgen_http_5xx`.
    Sinyal loadgen tertinggal 0,3–0,5 s saat injeksi.
  - Run pilot tidak diulang. Bias ini dicatat di `results/pilot.md`.
- **Perbaikan (`harness/loadgen.py`):**
  - `t_sched`, `t_sent`, dan `t_done` memakai jam dinding (`now_ms()`).
  - Jadwal, `latency_ms`, dan `late_ms` tetap memakai monotonic.
  - Lompatan jam tetap ditangkap clock guard run.py (batas 5 s dan precheck 500 ms).
- **Verifikasi:** run `a-rename.dto.json` (pemanasan 120 s, observasi 180 s).
  - Selisih `ts` producer − `t_done` loadgen tetap −1 s.d. −2 ms dari seq 0 sampai 2901, padahal drift
    monotonic mencapai 737 ms.
  - Peringatan "sebelum t_inject" kosong. `gagal-keras first_ms = 0`, dan `ok = 1200` sama dengan jumlah
    request pemanasan.
- **Catatan untuk matriks:** drift precheck naik (78–172 ms per 45 s; batas 500 ms). Bila melewati batas,
  run menolak mulai, dan `matrix.py` bisa dilanjutkan.

## 2026-11-09 — Langkah 8: ekor latensi produce ~1 s (diperiksa sesuai permintaan pengguna)

- **Data (pilot, log producer `produce_ms`):**

  | Konfigurasi | ≥ 900 ms | Rentang | p50 | p99 |
  | --- | --- | --- | --- | --- |
  | JSON | 0,31–0,42 % | 1003–1048 ms | 5 ms | 12–13 ms |
  | Avro | 0,76 % | 1006–1369 ms | 6 ms | 51 ms |

  `db_ms` request yang lambat normal (median 19 ms). Request lambat tersebar sepanjang run, tidak
  terkumpul di awal pod.
- **Dugaan kuat (belum dibuktikan dengan eksperimen):**
  - Nilainya menumpuk tepat di atas 1000 ms, jadi ini timer tetap, bukan efek beban.
  - Kandidatnya `Producer::flush()` laravel-kafka 2.13.1, yang memanggil `rdkafka flush($timeout)`
    dengan `kafka.flush_timeout_in_ms = 1000`.
  - Tidak ada retry: retry menambah jeda 100 ms (`flush_retry_sleep_in_ms`), sehingga nilainya akan ≥ 1100 ms.
    Jadi flush menunggu sampai hampir habis timeout, lalu berhasil.
  - Avro menambah panggilan HTTP ke SR, sehingga ekornya lebih panjang.
- **Dampak pada metrik:**
  - Terjadi pada < 1 % pesan, dan menunda paling lama ~1 s.
  - Time-to-detect diambil dari sinyal pertama di antara 10 request per detik, jadi praktis tidak berubah.
  - Jendela versi campuran V1b berukuran ~180 s.
  - Ini bagian dari konfigurasi default baseline, jadi tidak diubah untuk paper.

## 2026-11-10 — Langkah 9: jam host tidak stabil, matriks belum bisa dimulai

- **Gejala:**
  - Uji sesi `matrix.py` dengan durasi pendek: semua run ditolak precheck (602–1266 ms per 45 s; batas 500 ms).
  - Diukur ulang setelah pengguna menutup sebagian aplikasi: 1290, 693, dan 1446 ms. Trennya terus naik:
    0–11 ms (langkah 6), 78–172 ms (pilot), lalu ~1 s.
- **Kondisi host:**
  - AC terpasang dan overlay daya "Best performance" aktif.
  - RAM bebas Windows hanya 1,2–2,0 GB dari 16 GB (`vmmemWSL` 4,9 GB). Creative Cloud dan Chrome masih
    berjalan.
  - VM WSL2 sudah menyala ~24 jam.
- **Dugaan:** tekanan memori di Windows membuat VM WSL2 sering tertahan, seperti kasus 2026-11-09 yang
  hilang setelah Chrome dan Zoom ditutup.
- **Tindakan:** belum ada perubahan di host, karena pengguna sedang memakai PC.
  - Prosedur sebelum sesi ditulis di HANDOFF.md: tutup aplikasi, `wsl --shutdown`, buka Docker Desktop,
    jalankan preflight, ukur drift.
  - `matrix.py` diubah supaya penolakan precheck tidak dihitung sebagai kegagalan (sebelumnya 3 penolakan
    akan menghentikan sesi).
- **Uji logika sesi tanpa beban (`harness/matrix_selftest.sh`, runner tiruan):** 6/6 PASS.
  - selesai dan dilewati saat dilanjutkan;
  - STOP;
  - Ctrl-C satu kali dan dua kali;
  - penolakan precheck diulang;
  - urutan global dan `session_id`.

## 2026-11-11 — Langkah 9 sesi 1 (`s20261110-160542`): drift jam naik selama sesi

- **Hasil sesi:**
  - 42/42 run lengkap dengan rc 0, tanpa kegagalan dan tanpa penolakan precheck. Sesi berjalan 16:05–02:07
    dan berhenti sendiri karena batas `--hours 10`.
  - Kelas run: divergensi 30, gagal-diam 11, tidak-berdampak 1.
  - Durasi 839–849 s per run, dan 1147–1148 s untuk run retry, sesuai estimasi.
- **Gejala:** drift kumulatif per run (`clock_checks`, jam dinding dikurangi monotonic sejak reset) naik
  terus selama sesi:
  - run 1: 1,1 s;
  - sekitar 21:00: ~2,3 s;
  - run 42: 3,8 s;
  - run retry 36 (~19 mnt): 4,4 s, mendekati guard `clock_drift_max_ms` 5000 ms. Bila guard terlewati,
    `HostSuspended` membatalkan run.
  - Lajunya naik dari ~0,13 % menjadi ~0,45 % dari waktu run. Uptime VM saat sesi mulai ~3,7 jam dan saat
    dicek 20,8 jam.
- **Dampak data:** tidak ada.
  - Semua timestamp oracle (loadgen, log pod, `t_inject`) memakai jam dinding (perbaikan langkah 8).
  - Hanya panjang fase yang memakai monotonic, sehingga observasi 600 s sebenarnya ~603 s jam dinding.
- **Risiko:** di sesi panjang dengan VM yang sudah lama menyala, run retry, lalu run biasa, bisa
  dibatalkan guard. Run yang batal diulang di sesi berikutnya. Setelah 3 kegagalan berturut-turut sesi
  berhenti, sehingga waktu terbuang tetapi data tetap aman.
- **Tindakan:** `wsl --shutdown` oleh pengguna dijadikan wajib sebelum setiap sesi (HANDOFF). Guard tidak
  diubah.

## 2026-11-11 — Langkah 9: sesi 2 ditunda, jam VM WSL2 lambat ~2 % dan dikoreksi dengan lompatan

- **Gejala:** precheck sebelum sesi 2 gagal 6 kali berturut-turut: 644–1859 ms per 45 s (batas 500 ms).
  - WSL baru di-restart pengguna (uptime 3–14 menit). Preflight ok.
  - Memori Windows awalnya hanya 0,7 GB tersedia (Edge, VS Code, gopls). Setelah aplikasi ditutup, memori
    tersedia 2,5–3,1 GB dan paging rendah (29 pages/s), tetapi drift tidak turun.
- **Diagnosis** (`time.time()` − `time.monotonic()` tiap detik selama 30 s):
  - 21 detik pertama selisihnya 0,0 ms, lalu sekali melompat +879 ms dan datar lagi.
  - `CLOCK_BOOTTIME` = `CLOCK_MONOTONIC`, jadi VM tidak dibekukan.
  - Artinya, jam monotonic guest berjalan ~2 % lebih lambat dari waktu nyata. Jam dinding dikoreksi berkala
    dengan lompatan oleh Hyper-V timesync (`hv_utils.timesync_implicit=1`) dan systemd-timesyncd (aktif, NTP).
  - Kernel memakai clocksource `tsc`; yang tersedia: `tsc hyperv_clocksource_tsc_page hyperv_clocksource_msr acpi_pm`.
  - CPU Windows 27 %, mode daya Best performance, jam CPU 2918 MHz: bukan beban.
- **Kaitan dengan sesi 1:** drift kumulatif 0,13–0,45 % per run kemungkinan gejala yang sama dalam bentuk
  ringan (DEBUGLOG 2026-11-11 sesi 1). Timestamp di data adalah jam dinding, sehingga bisa memuat lompatan.
  Dampaknya pada time-to-detect perlu dicek saat analisis: lompatan di antara `t_inject` dan sinyal pertama
  membuat nilainya meleset sampai sebesar lompatan itu.
- **Usulan (belum dijalankan, menunggu keputusan pengguna):** clocksource `hyperv_clocksource_tsc_page`.
  - Uji sementara: `echo hyperv_clocksource_tsc_page | sudo tee /sys/devices/system/clocksource/clocksource0/current_clocksource`.
  - Permanen: `clocksource=hyperv_clocksource_tsc_page` di `kernelCommandLine` `.wslconfig`.
  - Alternatif: `wsl --shutdown` ulang tanpa perubahan, tetapi belum tentu berhasil.
- **Keputusan pengguna:** sesi 2 ditunda.
- **Pengecekan ulang setelah PC di-restart (2026-11-11 sore):**
  - Windows uptime 9 menit, WSL 7 menit, preflight ok, memori tersedia 1,6 GB.
  - Drift memburuk: 5307, 2376, 2043 ms per 45 s.
  - Pola per detik: lompatan **−630 ms**, jadi jam dinding dikoreksi mundur. Sebelumnya lompatannya +879 ms.
    Jam guest berbasis `tsc` meleset dua arah, dan restart host maupun WSL tidak memperbaikinya.
  - Clocksource masih `tsc`. Sesi 2 tetap belum dimulai.
- **Akar masalah ditemukan (2026-11-11, ~17:30):** jam Windows tertinggal **1,85 s** dari NTP.
  - Pengukuran: `w32tm /stripchart` ke time.windows.com +1,85 s; `timedatectl timesync-status` di WSL offset
    +1,856 s. Layanan Windows Time (w32time) dalam keadaan Stopped (Manual).
  - Di WSL, systemd-timesyncd menarik jam dinding ke NTP, sementara Hyper-V timesync menariknya kembali ke
    jam Windows. Hasilnya, jam dinding melompat maju-mundur sebesar selisih keduanya.
  - Jam Windows sendiri stabil (Stopwatch vs DateTime: −0,4 ms per 45 s).
  - Drift sesi 1 yang terus naik cocok dengan jam Windows yang makin jauh dari NTP tanpa w32time.
- **Pembuktian:**
  - clocksource `hyperv_clocksource_tsc_page` + timesyncd aktif: tetap 2,3–4,6 s;
  - timesyncd dihentikan: 1308, −533, lalu 44, 6, 5, 0 ms (setelah koreksi terakhir selesai);
  - clocksource dikembalikan ke `tsc`, timesyncd tetap mati: −2, −2, −2 ms. Jadi clocksource tidak berperan.
- **Perbaikan** (disetujui pengguna, DECISIONS 2026-11-11):
  - `systemctl disable systemd-timesyncd` di WSL;
  - clocksource tetap `tsc` bawaan;
  - `infra/preflight.sh` gagal bila timesyncd aktif.

## 2026-11-15 — Langkah 9: cadangan final, `cp` ke `/mnt/c` gagal dengan "Cannot allocate memory"

- **Gejala:**
  - `cp -r results/. /mnt/c/Kuliah/kbj-testbed-results-2026-11-15/` berhenti dengan
    `cp: error writing '.../loadgen.jsonl': Cannot allocate memory`. Uptime VM saat itu 40 jam,
    memori available ~3,7 GB.
  - Tampilan drvfs sesudahnya tidak konsisten. Dari WSL, folder tujuan terbaca berisi 36.963 file,
    padahal sumbernya 11.063. `rm -rf` keluar dengan kode 0, tetapi foldernya tetap ada.
  - Dari Windows, folder yang sama terlihat berisi 11.063 file (4,98 GB).
- **Dampak:** tidak ada. Sumber di ext4 tidak tersentuh, dan cadangan 2026-11-14 tetap utuh (9.937 file).
- **Perbaikan:**
  - Salinan dibuat ulang dari sisi Windows dengan
    `robocopy \\wsl.localhost\Ubuntu\home\taufiq\kbj-testbed\results <tujuan> /MIR`.
    Hasilnya 11.063 file, 0 gagal.
  - Salinan diverifikasi dengan `Get-FileHash` terhadap daftar sha256 yang dibuat dari ext4:
    0 file hilang, 0 checksum berbeda.
  - Untuk penyalinan besar berikutnya, pakai robocopy dari Windows, bukan `cp` dari WSL ke `/mnt/c`.
