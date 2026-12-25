# Analisis matriks: 258 run, 86 sel

Sesi: s20261111-180516, s20261112-153947, s20261113-113026, s20261113-160726, s20261114-183920. Pesan setelah injeksi per run: 6000.

## Ringkasan kelas hasil

| group | tidak-berdampak | gagal-diam | divergensi | total |
| --- | --- | --- | --- | --- |
| V1a | 0 | 6 | 48 | 54 |
| V1b | 18 | 48 | 114 | 180 |
| V1c | 0 | 0 | 24 | 24 |
| total | 18 | 54 | 186 | 258 |

Sel yang ketiga ulangannya berkelas sama: 86/86.

## RQ1: kelas hasil per perubahan dan konfigurasi

Isi sel: kelas hasil (bila ulangan berbeda, ditulis dengan jumlahnya).

### V1a

| change | dto.avro-backward | dto.avro-full | dto.json | entity.avro-backward | entity.avro-full | entity.json |
| --- | --- | --- | --- | --- | --- | --- |
| a-rename | divergensi | divergensi | gagal-diam | divergensi | divergensi | divergensi |
| a-drop | divergensi | divergensi | gagal-diam | divergensi | divergensi | divergensi |
| a-type | divergensi | divergensi | divergensi | divergensi | divergensi | divergensi |

### V1b

| change | dto.avro-backward.consumer-first | dto.avro-backward.producer-first | dto.avro-full.consumer-first | dto.avro-full.producer-first | dto.json.consumer-first | dto.json.producer-first | entity.avro-backward.consumer-first | entity.avro-backward.producer-first | entity.avro-full.consumer-first | entity.avro-full.producer-first | entity.json.consumer-first | entity.json.producer-first |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| b-rename-field | divergensi | divergensi | divergensi | divergensi | divergensi | divergensi | divergensi | divergensi | divergensi | divergensi | divergensi | divergensi |
| b-drop-field | gagal-diam | divergensi | divergensi | divergensi | gagal-diam | divergensi | gagal-diam | divergensi | divergensi | divergensi | gagal-diam | divergensi |
| b-add-required | divergensi | divergensi | divergensi | divergensi | divergensi | tidak-berdampak | divergensi | divergensi | divergensi | divergensi | divergensi | tidak-berdampak |
| b-change-type | divergensi | divergensi | divergensi | divergensi | tidak-berdampak | tidak-berdampak | divergensi | divergensi | divergensi | divergensi | tidak-berdampak | tidak-berdampak |
| b-change-meaning | gagal-diam | gagal-diam | gagal-diam | gagal-diam | gagal-diam | gagal-diam | gagal-diam | gagal-diam | gagal-diam | gagal-diam | gagal-diam | gagal-diam |

### V1c

| change | dto.json.retry | dto.json.skip |
| --- | --- | --- |
| c-rename | divergensi | divergensi |
| c-drop-written | divergensi | divergensi |
| c-add-notnull | divergensi | divergensi |
| c-change-type | divergensi | divergensi |

## RQ1: komposisi label pesan (median per run, per perubahan)

| change | ok | gagal-keras | gagal-diam | divergensi-tidak-diproduce | divergensi-gagal-konsumsi |
| --- | --- | --- | --- | --- | --- |
| a-rename | 1,800 | 41.5 | 0.0 | 5,956 | 0.0 |
| a-drop | 1,800 | 42.5 | 0.0 | 5,956 | 0.0 |
| a-type | 1,800 | 0.0 | 0.0 | 6,000 | 0.0 |
| b-rename-field | 1,842 | 0.0 | 0.0 | 4,156 | 1,800 |
| b-drop-field | 1,830 | 0.0 | 4,175 | 0.0 | 0.0 |
| b-add-required | 1,842 | 0.0 | 0.0 | 4,156 | 900 |
| b-change-type | 1,842 | 0.0 | 0.0 | 4,159 | 0.0 |
| b-change-meaning | 5,998 | 0.0 | 1,802 | 0.0 | 0.0 |
| c-rename | 1,800 | 0.0 | 0.0 | 0.0 | 6,000 |
| c-drop-written | 1,800 | 0.0 | 0.0 | 0.0 | 6,000 |
| c-add-notnull | 1,800 | 0.0 | 0.0 | 0.0 | 6,000 |
| c-change-type | 0.0 | 0.0 | 1,800 | 0.0 | 6,000 |

Field yang berbeda D vs S (gagal-diam), per perubahan:

| change | mismatch_fields |
| --- | --- |
| a-rename | unit_kerja |
| a-drop | unit_kerja |
| b-drop-field | unit_kerja |
| b-change-meaning | gaji_pokok |
| c-change-type | nip |

## RQ1: pengaruh faktor (jumlah run per kelas)

### payload

| group | payload | divergensi | gagal-diam | tidak-berdampak |
| --- | --- | --- | --- | --- |
| V1a | dto | 21 | 6 | 0 |
| V1a | entity | 27 | 0 | 0 |
| V1b | dto | 57 | 24 | 9 |
| V1b | entity | 57 | 24 | 9 |
| V1c | dto | 24 | 0 | 0 |

### serde

| group | serde | divergensi | gagal-diam | tidak-berdampak |
| --- | --- | --- | --- | --- |
| V1a | avro-backward | 18 | 0 | 0 |
| V1a | avro-full | 18 | 0 | 0 |
| V1a | json | 12 | 6 | 0 |
| V1b | avro-backward | 42 | 18 | 0 |
| V1b | avro-full | 48 | 12 | 0 |
| V1b | json | 24 | 18 | 18 |
| V1c | json | 24 | 0 | 0 |

### order (V1b)

| order | divergensi | gagal-diam | tidak-berdampak |
| --- | --- | --- | --- |
| consumer-first | 54 | 30 | 6 |
| producer-first | 60 | 18 | 12 |

### policy (V1c)

| policy | divergensi |
| --- | --- |
| retry | 12 |
| skip | 12 |

## RQ2: titik deteksi pertama

Jumlah run per titik deteksi pertama untuk label kelas hasil (`tidak-terdeteksi` = censored pada batas observasi).

| change | consumer_log | db_sink_error | producer_log | sr_409 | tidak-terdeteksi |
| --- | --- | --- | --- | --- | --- |
| a-rename | 3 | 0 | 12 | 0 | 3 |
| a-drop | 3 | 0 | 12 | 0 | 3 |
| a-type | 0 | 6 | 12 | 0 | 0 |
| b-rename-field | 24 | 0 | 0 | 12 | 0 |
| b-drop-field | 12 | 0 | 0 | 12 | 12 |
| b-add-required | 18 | 0 | 0 | 12 | 6 |
| b-change-type | 12 | 0 | 0 | 12 | 12 |
| b-change-meaning | 0 | 0 | 0 | 0 | 36 |
| c-rename | 0 | 6 | 0 | 0 | 0 |
| c-drop-written | 0 | 6 | 0 | 0 | 0 |
| c-add-notnull | 0 | 6 | 0 | 0 | 0 |
| c-change-type | 0 | 6 | 0 | 0 | 0 |

| group | serde | consumer_log | db_sink_error | producer_log | sr_409 | tidak-terdeteksi |
| --- | --- | --- | --- | --- | --- | --- |
| V1a | avro-backward | 0 | 0 | 18 | 0 | 0 |
| V1a | avro-full | 0 | 0 | 18 | 0 | 0 |
| V1a | json | 6 | 6 | 0 | 0 | 6 |
| V1b | avro-backward | 24 | 0 | 0 | 18 | 18 |
| V1b | avro-full | 18 | 0 | 0 | 30 | 12 |
| V1b | json | 24 | 0 | 0 | 0 | 36 |
| V1c | json | 0 | 24 | 0 | 0 | 0 |

## RQ2: time-to-detect (detik, run yang terdeteksi)

| first_point | count | min | median | max |
| --- | --- | --- | --- | --- |
| consumer_log | 72.0 | 1.7 | 2.2 | 11.0 |
| db_sink_error | 30.0 | 0.0 | 0.0 | 0.1 |
| producer_log | 36.0 | 0.0 | 2.3 | 3.3 |
| sr_409 | 48.0 | 2.2 | 2.5 | 183 |

Per sel:

| cell | first_point | censored | ttd_s_median | ttd_s_min | ttd_s_max |
| --- | --- | --- | --- | --- | --- |
| a-drop.dto.avro-backward | producer_log | 0 | 2.5 | 2.3 | 3.3 |
| a-drop.dto.avro-full | producer_log | 0 | 2.5 | 2.4 | 2.5 |
| a-drop.dto.json | tidak-terdeteksi | 3 | – | – | – |
| a-drop.entity.avro-backward | producer_log | 0 | 2.8 | 2.2 | 3.2 |
| a-drop.entity.avro-full | producer_log | 0 | 2.5 | 2.3 | 2.5 |
| a-drop.entity.json | consumer_log | 0 | 2.5 | 2.5 | 3.1 |
| a-rename.dto.avro-backward | producer_log | 0 | 2.7 | 2.4 | 3.0 |
| a-rename.dto.avro-full | producer_log | 0 | 2.4 | 2.4 | 2.7 |
| a-rename.dto.json | tidak-terdeteksi | 3 | – | – | – |
| a-rename.entity.avro-backward | producer_log | 0 | 2.3 | 2.2 | 2.3 |
| a-rename.entity.avro-full | producer_log | 0 | 2.5 | 2.2 | 2.7 |
| a-rename.entity.json | consumer_log | 0 | 2.3 | 2.2 | 2.4 |
| a-type.dto.avro-backward | producer_log | 0 | 0.0 | 0.0 | 0.0 |
| a-type.dto.avro-full | producer_log | 0 | 0.0 | 0.0 | 0.1 |
| a-type.dto.json | db_sink_error | 0 | 0.0 | 0.0 | 0.0 |
| a-type.entity.avro-backward | producer_log | 0 | 0.0 | 0.0 | 0.1 |
| a-type.entity.avro-full | producer_log | 0 | 0.0 | 0.0 | 0.1 |
| a-type.entity.json | db_sink_error | 0 | 0.0 | 0.0 | 0.0 |
| b-add-required.dto.avro-backward.consumer-first | consumer_log | 0 | 2.0 | 1.9 | 2.0 |
| b-add-required.dto.avro-backward.producer-first | sr_409 | 0 | 2.4 | 2.2 | 2.4 |
| b-add-required.dto.avro-full.consumer-first | consumer_log | 0 | 2.2 | 2.0 | 2.3 |
| b-add-required.dto.avro-full.producer-first | sr_409 | 0 | 2.6 | 2.4 | 3.0 |
| b-add-required.dto.json.consumer-first | consumer_log | 0 | 2.1 | 2.0 | 2.5 |
| b-add-required.dto.json.producer-first | tidak-terdeteksi | 3 | – | – | – |
| b-add-required.entity.avro-backward.consumer-first | consumer_log | 0 | 1.9 | 1.9 | 2.1 |
| b-add-required.entity.avro-backward.producer-first | sr_409 | 0 | 2.7 | 2.5 | 2.8 |
| b-add-required.entity.avro-full.consumer-first | consumer_log | 0 | 2.2 | 1.8 | 2.2 |
| b-add-required.entity.avro-full.producer-first | sr_409 | 0 | 2.7 | 2.3 | 3.2 |
| b-add-required.entity.json.consumer-first | consumer_log | 0 | 1.9 | 1.9 | 3.0 |
| b-add-required.entity.json.producer-first | tidak-terdeteksi | 3 | – | – | – |
| b-change-meaning.dto.avro-backward.consumer-first | tidak-terdeteksi | 3 | – | – | – |
| b-change-meaning.dto.avro-backward.producer-first | tidak-terdeteksi | 3 | – | – | – |
| b-change-meaning.dto.avro-full.consumer-first | tidak-terdeteksi | 3 | – | – | – |
| b-change-meaning.dto.avro-full.producer-first | tidak-terdeteksi | 3 | – | – | – |
| b-change-meaning.dto.json.consumer-first | tidak-terdeteksi | 3 | – | – | – |
| b-change-meaning.dto.json.producer-first | tidak-terdeteksi | 3 | – | – | – |
| b-change-meaning.entity.avro-backward.consumer-first | tidak-terdeteksi | 3 | – | – | – |
| b-change-meaning.entity.avro-backward.producer-first | tidak-terdeteksi | 3 | – | – | – |
| b-change-meaning.entity.avro-full.consumer-first | tidak-terdeteksi | 3 | – | – | – |
| b-change-meaning.entity.avro-full.producer-first | tidak-terdeteksi | 3 | – | – | – |
| b-change-meaning.entity.json.consumer-first | tidak-terdeteksi | 3 | – | – | – |
| b-change-meaning.entity.json.producer-first | tidak-terdeteksi | 3 | – | – | – |
| b-change-type.dto.avro-backward.consumer-first | consumer_log | 0 | 2.1 | 1.9 | 2.3 |
| b-change-type.dto.avro-backward.producer-first | sr_409 | 0 | 2.5 | 2.3 | 2.8 |
| b-change-type.dto.avro-full.consumer-first | consumer_log | 0 | 2.2 | 2.1 | 2.8 |
| b-change-type.dto.avro-full.producer-first | sr_409 | 0 | 2.6 | 2.4 | 2.7 |
| b-change-type.dto.json.consumer-first | tidak-terdeteksi | 3 | – | – | – |
| b-change-type.dto.json.producer-first | tidak-terdeteksi | 3 | – | – | – |
| b-change-type.entity.avro-backward.consumer-first | consumer_log | 0 | 2.0 | 1.8 | 2.3 |
| b-change-type.entity.avro-backward.producer-first | sr_409 | 0 | 2.6 | 2.3 | 3.1 |
| b-change-type.entity.avro-full.consumer-first | consumer_log | 0 | 1.9 | 1.9 | 3.0 |
| b-change-type.entity.avro-full.producer-first | sr_409 | 0 | 2.3 | 2.2 | 2.3 |
| b-change-type.entity.json.consumer-first | tidak-terdeteksi | 3 | – | – | – |
| b-change-type.entity.json.producer-first | tidak-terdeteksi | 3 | – | – | – |
| b-drop-field.dto.avro-backward.consumer-first | tidak-terdeteksi | 3 | – | – | – |
| b-drop-field.dto.avro-backward.producer-first | consumer_log | 0 | 2.5 | 2.3 | 2.8 |
| b-drop-field.dto.avro-full.consumer-first | sr_409 | 0 | 183.2 | 182.5 | 183.4 |
| b-drop-field.dto.avro-full.producer-first | sr_409 | 0 | 2.3 | 2.2 | 2.5 |
| b-drop-field.dto.json.consumer-first | tidak-terdeteksi | 3 | – | – | – |
| b-drop-field.dto.json.producer-first | consumer_log | 0 | 2.4 | 2.1 | 2.4 |
| b-drop-field.entity.avro-backward.consumer-first | tidak-terdeteksi | 3 | – | – | – |
| b-drop-field.entity.avro-backward.producer-first | consumer_log | 0 | 2.4 | 2.4 | 2.7 |
| b-drop-field.entity.avro-full.consumer-first | sr_409 | 0 | 182.5 | 182.4 | 182.9 |
| b-drop-field.entity.avro-full.producer-first | sr_409 | 0 | 2.4 | 2.3 | 2.7 |
| b-drop-field.entity.json.consumer-first | tidak-terdeteksi | 3 | – | – | – |
| b-drop-field.entity.json.producer-first | consumer_log | 0 | 2.3 | 2.2 | 11.0 |
| b-rename-field.dto.avro-backward.consumer-first | consumer_log | 0 | 2.0 | 1.9 | 2.0 |
| b-rename-field.dto.avro-backward.producer-first | sr_409 | 0 | 2.3 | 2.3 | 2.6 |
| b-rename-field.dto.avro-full.consumer-first | consumer_log | 0 | 2.0 | 2.0 | 2.3 |
| b-rename-field.dto.avro-full.producer-first | sr_409 | 0 | 2.5 | 2.4 | 2.8 |
| b-rename-field.dto.json.consumer-first | consumer_log | 0 | 1.8 | 1.7 | 1.8 |
| b-rename-field.dto.json.producer-first | consumer_log | 0 | 2.3 | 2.2 | 2.3 |
| b-rename-field.entity.avro-backward.consumer-first | consumer_log | 0 | 1.9 | 1.9 | 2.4 |
| b-rename-field.entity.avro-backward.producer-first | sr_409 | 0 | 2.3 | 2.2 | 2.8 |
| b-rename-field.entity.avro-full.consumer-first | consumer_log | 0 | 2.1 | 2.0 | 2.3 |
| b-rename-field.entity.avro-full.producer-first | sr_409 | 0 | 2.6 | 2.4 | 3.0 |
| b-rename-field.entity.json.consumer-first | consumer_log | 0 | 1.8 | 1.8 | 2.4 |
| b-rename-field.entity.json.producer-first | consumer_log | 0 | 2.5 | 2.3 | 2.6 |
| c-add-notnull.dto.json.retry | db_sink_error | 0 | 0.0 | 0.0 | 0.0 |
| c-add-notnull.dto.json.skip | db_sink_error | 0 | 0.0 | 0.0 | 0.0 |
| c-change-type.dto.json.retry | db_sink_error | 0 | 0.0 | 0.0 | 0.1 |
| c-change-type.dto.json.skip | db_sink_error | 0 | 0.0 | 0.0 | 0.0 |
| c-drop-written.dto.json.retry | db_sink_error | 0 | 0.0 | 0.0 | 0.0 |
| c-drop-written.dto.json.skip | db_sink_error | 0 | 0.0 | 0.0 | 0.0 |
| c-rename.dto.json.retry | db_sink_error | 0 | 0.0 | 0.0 | 0.0 |
| c-rename.dto.json.skip | db_sink_error | 0 | 0.0 | 0.0 | 0.0 |

## RQ2: jumlah pesan terdampak

Pesan setelah injeksi yang labelnya bukan ok; median, min, maks per perubahan (dari 6000).

| change | median | min | max | median_% |
| --- | --- | --- | --- | --- |
| a-rename | 6,000 | 6000 | 6000 | 100 |
| a-drop | 6,000 | 6000 | 6000 | 100 |
| a-type | 6,000 | 6000 | 6000 | 100 |
| b-rename-field | 5,958 | 1782 | 5982 | 99.3 |
| b-drop-field | 5,970 | 5871 | 5981 | 99.5 |
| b-add-required | 5,958 | 0 | 5980 | 99.3 |
| b-change-type | 5,958 | 0 | 5981 | 99.3 |
| b-change-meaning | 1,802 | 1778 | 1827 | 30.0 |
| c-rename | 6,000 | 6000 | 6000 | 100 |
| c-drop-written | 6,000 | 6000 | 6000 | 100 |
| c-add-notnull | 6,000 | 6000 | 6000 | 100 |
| c-change-type | 6,000 | 6000 | 6000 | 100 |

| group | run_class | count | median | min | max |
| --- | --- | --- | --- | --- | --- |
| V1a | divergensi | 48 | 6,000 | 6000 | 6000 |
| V1a | gagal-diam | 6 | 6,000 | 6000 | 6000 |
| V1b | divergensi | 114 | 5,960 | 1782 | 5982 |
| V1b | gagal-diam | 48 | 1,818 | 1778 | 5981 |
| V1b | tidak-berdampak | 18 | 0.0 | 0 | 0 |
| V1c | divergensi | 24 | 6,000 | 6000 | 6000 |

## RQ2: jendela versi campuran (V1b)

Median, detik. `header_window`: `x-produced-at` pesan v1 terakhir dikurangi pesan v2 pertama. `pods_mixed`: lama pod producer dari dua ReplicaSet Ready bersamaan. `rollout`: durasi rollout langkah image terakhir.

| order | serde | header_window_s | pods_mixed_s | rollout_s |
| --- | --- | --- | --- | --- |
| consumer-first | avro-backward | 3.8 | 4.4 | 5.9 |
| consumer-first | avro-full | 3.5 | 4.4 | 5.9 |
| consumer-first | json | 3.6 | 4.4 | 5.9 |
| producer-first | avro-backward | 3.5 | 4.4 | 2.8 |
| producer-first | avro-full | 3.1 | 4.4 | 2.7 |
| producer-first | json | 2.9 | 2.3 | 2.8 |

| change | header_window_s | pods_mixed_s | rollout_s |
| --- | --- | --- | --- |
| b-add-required | 2.3 | 4.3 | 3.4 |
| b-change-meaning | 3.4 | 4.4 | 3.6 |
| b-change-type | 3.6 | 4.4 | 3.6 |
| b-drop-field | 3.6 | 4.4 | 3.4 |
| b-rename-field | 3.5 | 4.4 | 3.7 |

## RQ2: lag dan pemulihan

| group | policy | median | max |
| --- | --- | --- | --- |
| V1a | skip | 1.0 | 1 |
| V1b | skip | 1.0 | 21 |
| V1c | retry | 6,000 | 6000 |
| V1c | skip | 1.0 | 1 |

Pemulihan: `t_inject` sampai pesan terdampak terakhir; censored bila kegagalan masih berlangsung 30 s sebelum beban berhenti. Run berdampak yang pulih: 54/240. Detik:

| change | count | median | min | max |
| --- | --- | --- | --- | --- |
| b-rename-field | 12 | 185 | 183 | 186 |
| b-add-required | 6 | 186 | 184 | 186 |
| b-change-meaning | 36 | 184 | 182 | 186 |

## Lengan registrasi sebelum deploy (diturunkan, sel Avro)

Skema v2 dicek kompatibilitasnya sebelum deploy (`results/analysis/compat.csv`). `classes`: kelas teramati dengan auto-register.

### Cek menahan seluruh perubahan (`class_ci_change`)

| group | classes | dicegah-sebelum-deploy | divergensi | gagal-diam |
| --- | --- | --- | --- | --- |
| V1a | divergensi | 0 | 12 | 0 |
| V1b | divergensi | 28 | 2 | 0 |
| V1b | gagal-diam | 0 | 0 | 10 |

### Cek hanya menahan deploy producer (`class_ci_producer`)

| group | classes | divergensi | gagal-diam |
| --- | --- | --- | --- |
| V1a | divergensi | 12 | 0 |
| V1b | divergensi | 26 | 4 |
| V1b | gagal-diam | 0 | 10 |
