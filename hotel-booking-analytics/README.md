# Real-Time Hotel Booking & Cancellation Risk Analytics Berbasis Elasticsearch

Tugas kelompok Basis Data Lanjut, Fasilkom UI, Gasal 2026/2027 (kelompok lockinla).

Dashboard analitik booking hotel. 107.138 booking historis diproses lewat ETL ke
**Elasticsearch** (database NoSQL utama), lalu 12.070 booking terbaru dialirkan lewat **Kafka** dan
langsung diberi skor risiko pembatalan sebelum disimpan ke index yang sama. Hasil akhir booking stream
dicatat belakangan dengan partial update, jadi prediksi bisa dibandingkan dengan kenyataan.

```
JALUR BATCH (sekali di awal)                 JALUR STREAMING (terus-menerus)
hotel_bookings.csv                           10% booking terbaru (urut booking_date)
  -> RustFS raw/  (CSV asli)                   -> producer.py  -> Kafka topic new-bookings
  -> transform.py (Pandas)                     -> consumer.py: transform.py yang sama
  -> RustFS clean/ (Parquet)                                   + model dari RustFS models/
  -> Bulk API -> Elasticsearch  <------------------------------ index 1 dokumen per booking
  -> train_model.py -> RustFS models/        outcome_updater.py: hasil akhir (partial _update)
                       Elasticsearch alias hotel-bookings -> Streamlit dashboard (8 halaman)
```

## Cara menjalankan

Butuh Docker Desktop dengan RAM minimal 4 GB untuk Docker.

1. Download dataset [Hotel Booking Demand di Kaggle](https://www.kaggle.com/datasets/jessemostipak/hotel-booking-demand)
   lalu taruh `hotel_bookings.csv` di folder `data/` (di repo ini file-nya sudah disertakan). Tanpa akun Kaggle, file yang sama (119.390 baris, 32 kolom)
   bisa diunduh dari mirror TidyTuesday:

   ```bash
   curl -L -o data/hotel_bookings.csv https://raw.githubusercontent.com/rfordatascience/tidytuesday/main/data/2020/2020-02-11/hotels.csv
   ```
2. Jalankan:

   ```bash
   docker compose up --build
   ```

3. Buka dashboard di http://localhost:8501.

Saat pertama kali, Docker men-download image (sekitar 2 sampai 3 GB) dan membangun satu image Python
(sekitar 2 menit). Lalu service `etl` memuat data (sekitar 15 detik) dan melatih model (sekitar 1 menit).
Setelah itu `producer` dan `consumer` mulai jalan, dan producer mengirim satu booking setiap 1 sampai 2 detik; halaman **Live Monitor** memperbarui feed-nya setiap 5 detik.
Setelah image ter-download, semuanya jalan tanpa internet (peta dunia juga disimpan lokal di `app/static/`).
Naskah demo langkah demi langkah ada di [DEMO.md](DEMO.md).

Port hanya dibuka di `127.0.0.1` (Elasticsearch berjalan tanpa password, khusus development). Kalau
sebuah port sudah dipakai aplikasi lain, salin `.env.example` ke `.env` dan ganti `APP_PORT`, `ES_PORT`,
`S3_PORT`, `S3_CONSOLE_PORT`, atau `KAFKA_PORT`.

| Alamat | Isi |
|---|---|
| http://localhost:8501 | Dashboard Streamlit |
| http://localhost:9200 | Elasticsearch API, mis. `/hotel-bookings/_count` |
| http://localhost:9000 | RustFS API S3 (dipakai `boto3`) |
| http://localhost:9001 | RustFS console, storage S3 (login `rustfsadmin` / `rustfsadmin`) |
| `localhost:29092` | Kafka dari laptop (mis. untuk mengintip topic) |
| http://localhost:5601 | Kibana, hanya kalau dijalankan dengan `docker compose --profile kibana up` |

Perintah yang berguna:

```bash
docker compose logs -f etl consumer outcomes            # proses ETL, skor booking baru, hasil akhir
docker compose run --rm -e FORCE_RELOAD=1 etl           # index baru + pindah alias (stream ikut), latih ulang model
docker compose run --rm -e FORCE_RETRAIN=1 etl          # hanya latih ulang; consumer memuat model baru dalam ~1 menit
docker compose stop producer                            # putar ulang stream dari awal: 1. hentikan producer
docker compose exec consumer python -m streaming.reset_stream   # 2. hapus dokumen stream (_delete_by_query)
docker compose start producer                           # 3. mulai lagi dari booking pertama
docker compose exec consumer python -m streaming.outcome_updater --all   # catat semua hasil akhir sekarang (demo)
docker compose exec consumer python -m streaming.demo info     # alias, index, _meta, jumlah dokumen
docker compose down -v                                  # hapus semua container dan data (mulai dari nol)
```

Perintah di atas sama di PowerShell dan bash (pakai `-e`, bukan `VAR=1 docker ...`).

Pengaturan (kecepatan stream, ambang risk level, versi image) ada di `.env.example`. Salin ke `.env` untuk mengubahnya.
`RISK_MEDIUM` / `RISK_HIGH` dipakai saat training dan, kalau diisi, langsung oleh consumer (`docker compose up -d consumer`).

## Struktur

```
docker-compose.yml   8 service: elasticsearch, kafka, storage (RustFS), etl, producer, consumer, outcomes, app (+ kibana opsional)
Dockerfile           satu image Python untuk semua service Python, dibangun sekali oleh service etl
DEMO.md              naskah video demo dan demo langsung
data/                hotel_bookings.csv (ikut di repo)
common/              konfigurasi, client Elasticsearch, helper storage S3 (boto3)
etl/
  transform.py       cleaning + kolom turunan, dipakai ETL batch DAN consumer
  run_etl.py         raw -> clean -> index baru (Bulk API) -> _reindex stream -> pindah alias
  es_mapping.json    settings + mapping eksplisit (didaftarkan sebagai index template)
ml/
  features.py        daftar fitur model + LEAKAGE_COLUMNS (kolom yang bocor)
  train_model.py     as-of training, Logistic Regression vs Random Forest, simpan ke bucket models/
streaming/
  kafka_utils.py     tunggu broker, buat topic
  producer.py        replay booking ke Kafka (1 per 1-2 detik)
  consumer.py        Kafka -> transform -> model -> Elasticsearch (pesan rusak -> new-bookings-dlq)
  outcome_updater.py hasil akhir booking stream: bulk partial _update + if_seq_no
  reset_stream.py    _delete_by_query semua dokumen stream (producer dihentikan dulu)
  demo.py            bantuan demo: info alias/index, uji mapping strict, kirim pesan rusak ke DLQ
app/
  Home.py            navigasi + filter global di sidebar
  lib/queries.py     Query DSL bersama (filter, KPI, tren, segmen); query khusus satu halaman ada di file halamannya
  views/             8 halaman (bukan pages/, karena navigasi lewat st.navigation)
  static/            world_110m.json, garis peta dunia untuk Asal Tamu (supaya jalan offline)
../Project Brief Hotel Booking Analytics.md   konteks lengkap project + log perubahan (di folder atas)
```

## Rancangan database (Elasticsearch)

* **Satu booking = satu dokumen JSON** di index `hotel-bookings-<waktu>`, diakses lewat alias `hotel-bookings`. Semua informasi booking
  ada di dokumen itu (denormalisasi), jadi tidak ada JOIN.
* `_id` dokumen = `booking_id` (nomor baris CSV: `RH-000001` sampai `RH-040060`, lalu `CH-040061` sampai `CH-119390`), jadi pesan Kafka yang terbaca dua kali
  hanya menimpa dokumen yang sama.
* **Mapping eksplisit** dengan `"dynamic": "strict"` (lihat `etl/es_mapping.json`): kategori bertipe
  `keyword` untuk filter dan agregasi, angka `integer`/`float`, tanggal `date`. Field yang tidak
  terdaftar ditolak, jadi skema tetap rapi.
* Settings: `number_of_shards: 1`, `number_of_replicas: 0` (satu node, cluster tetap green),
  `refresh_interval: 1s` (near real-time). Saat bulk load, refresh dimatikan sementara (`-1`) supaya
  lebih cepat, lalu dikembalikan ke `1s`.
* **Index template + alias.** `hotel-bookings-template` memberi settings dan mapping ke setiap index
  `hotel-bookings-*`. `FORCE_RELOAD` mengisi index baru, menyalin dokumen stream dengan `_reindex`,
  lalu memindah alias dalam satu request `_aliases` yang atomik. Mapping menyimpan `_meta` (tanggal cut-off).
* Dokumen dari stream tidak punya `is_canceled` saat masuk (hasilnya belum diketahui),
  tetapi punya `risk_score`, `risk_level`, `revenue_at_risk`, `ingested_at`, dan `model_version`.
  Service `outcomes` menambahkan hasil akhirnya belakangan dengan **partial update** (`_update` + `doc`) dan
  **optimistic concurrency** (`if_seq_no` + `if_primary_term`; bentrok 409 dicoba lagi).

Lapisan penyimpanan:

| Lapisan | Tempat | Isi |
|---|---|---|
| Raw | RustFS bucket `raw/` | `hotel_bookings.csv` asli, tidak diubah |
| Clean | RustFS bucket `clean/` | `historical.parquet`, `replay.parquet`, `replay_queue.parquet`, `etl_summary.json` |
| Model | RustFS bucket `models/` | `cancel_model.joblib`, `model_metadata.json` |
| Serving | Elasticsearch alias `hotel-bookings` → `hotel-bookings-<waktu>` | Data yang di-query dashboard |

Fitur Elasticsearch yang dipakai dashboard (setiap grafik punya tombol **Query Elasticsearch** untuk melihat query-nya):

| Kebutuhan | Fitur Elasticsearch |
|---|---|
| KPI | `bool` + `filter`, agregasi `filter`, `avg`, `sum` |
| Tren bulanan | `date_histogram` per bulan + sub-agregasi |
| Musim (bulan dalam setahun) | `terms` pada `arrival_month` |
| Segmen, negara, deposit, channel | agregasi `terms`; cancel rate per bucket dengan `bucket_script`; median ADR dengan `percentiles` |
| Jumlah negara asal | `cardinality` |
| Rentang lead time | agregasi `range` |
| Ciri booking stream berisiko tinggi | `significant_terms` (background: semua booking stream) |
| Drill-down ke daftar booking | `bool` query dengan `term` / `range`, paging `from` / `size` |
| Cari booking | GET by `_id`, `prefix` pada `booking_id` |
| Download CSV semua hasil | point in time (PIT) + `search_after` (tanpa batas 10.000) |
| Live Monitor | `range` `ingested_at >= now-5m`, `date_histogram` per menit (30 menit, `extended_bounds`), sort `ingested_at` desc |
| Hasil akhir booking stream | bulk `_update` parsial + `if_seq_no` / `if_primary_term` |
| Muat ulang / reset | index template, `_reindex`, `_aliases`, `_delete_by_query` |

## Halaman dashboard

Filter global di sidebar (tipe hotel, rentang tanggal kedatangan, market segment, sumber data) berlaku di halaman
Ringkasan sampai Cari Booking (status pipeline di Ringkasan selalu seluruh index). Live Monitor hanya memakai tipe hotel
dan segmen; Info Model tanpa filter. Halaman 1 sampai 5 memberi catatan **data parsial** untuk kedatangan mulai 7 Mar 2017.

| Grup | Halaman | Isi | Drill-down |
|---|---|---|---|
| Ringkasan | Ringkasan | KPI: total booking, cancellation rate, rata-rata ADR, estimasi revenue, room nights; tren kecil; per hotel; status pipeline | Filter global |
| Ringkasan | Tren & Musim | Booking vs batal per bulan, ADR per bulan, room nights, pola musiman | Klik bulan -> daftar booking -> detail |
| Analisis | Segmen Pasar | Volume, cancel rate, rata-rata dan median ADR, revenue per market segment / channel / tipe customer / meal | Klik segmen -> daftar booking -> detail |
| Analisis | Analisis Pembatalan | Cancel rate per lead time, deposit, segmen, channel, tipe customer, tamu berulang, riwayat batal | Klik kategori -> daftar booking -> detail |
| Analisis | Asal Tamu | Jumlah negara, peta choropleth jumlah booking / cancel rate, top 10 negara | Klik negara -> tren + daftar booking |
| Operasional | Live Monitor | Feed stream yang refresh tiap 5 detik, booking masuk per menit, sebaran risk level, status akhir, risiko tinggi merah | Klik booking -> detail, skor, saran tindakan |
| Operasional | Cari Booking | Cari `booking_id` (persis atau awalan), filter tambahan, paging, download CSV semua hasil | Klik baris -> detail lengkap |
| Model | Info Model | Perbandingan model, metrik validasi dan replay, confusion matrix, feature importance, risk level, evaluasi langsung, `significant_terms` | - |

## Model risiko pembatalan

* **As-of training**: pool latih hanya booking historis yang tamunya sudah pulang sebelum cut-off 7 Mar 2017
  (86.975 dari 107.138), karena hasil booking lain belum diketahui pada tanggal itu. Pool diurutkan menurut
  `booking_date`: 20% terbaru jadi validasi (17.395), data latih adalah sisanya yang sudah selesai sebelum awal
  validasi (56.759). Data replay (12.070) jadi data uji, yaitu persis booking yang dikirim lewat stream.
* Logistic Regression (baseline) dibandingkan dengan Random Forest pada ROC-AUC validasi; yang terbaik
  dilatih ulang dengan seluruh pool dan disimpan sebagai satu `Pipeline` scikit-learn.
* Kolom yang dibuang karena data leakage: `is_canceled` (label), `reservation_status`,
  `reservation_status_date`, `assigned_room_type`, `booking_changes`, `required_car_parking_spaces`
  (parkir dicatat saat check-in: dari 7.416 booking berparkir tidak ada yang batal).
* Hasil Random Forest (model `20261208-182313`): ROC-AUC validasi 0,790, replay 0,795; pada ambang 0,23
  replay precision 51%, recall 71%, F1 0,59, precision@10% 66% (cancel rate replay 28,7%). Logistic Regression:
  validasi 0,776. Ambang evaluasi sengaja rendah (diatur lewat `DECISION_THRESHOLD` di `common/config.py`):
  hanya sekitar 29% booking batal, dan pembatalan yang lolos lebih merugikan hotel daripada telepon konfirmasi
  yang tidak perlu. Pada ambang 0,5 recall replay hanya 29%.
* Risk level: Rendah < 0,4 ≤ Sedang < 0,7 ≤ Tinggi. Di replay, booking Tinggi 87% benar-benar batal,
  Sedang 58,5%, Rendah 21,5%. Halaman Info Model menunjukkan angka ini untuk validasi, replay, dan stream yang
  hasil akhirnya sudah tercatat.

## Keterbatasan

* Data hotel Portugal 2015 sampai 2017; data per transaksi hotel Indonesia tidak tersedia untuk publik.
* Tidak ada jumlah kamar, jadi okupansi diganti **room nights**.
* Streaming adalah simulasi (replay data lama). Tanggal kedatangan booking stream tetap tanggal asli;
  waktu masuk sistem ada di `ingested_at`.
* Kedatangan April sampai Juni 2017 di data historis kebanyakan booking jauh hari, jadi cancel rate-nya
  tampak 51 sampai 53% (aslinya sekitar 43%). Dashboard menandainya sebagai data parsial; service `outcomes`
  melengkapinya selama stream berjalan.

## Kalau ada masalah

* **Kenapa RustFS, bukan MinIO**: rencana awal memakai MinIO, tetapi MinIO Community berhenti merilis
  image sejak Oktober 2025 dan per Desember 2026 image-nya sudah tidak bisa di-pull (quay.io 401,
  Docker Hub tidak ada). RustFS adalah object storage S3-compatible, jadi kode tetap sama (`boto3`).
  Untuk memakai storage lain, ganti `STORAGE_IMAGE` di `.env` dan sesuaikan service `storage`.
* **Elasticsearch berhenti sendiri / exit 137**: RAM Docker kurang. Naikkan memori Docker Desktop
  atau tutup aplikasi berat lain.
* **Dashboard bilang index belum ada**: tunggu `docker compose logs -f etl` sampai muncul `Selesai`.
* **`port is already allocated`**: port dipakai aplikasi lain; ganti port di `.env` (lihat Cara menjalankan).
* **Live Monitor kosong**: cek `docker compose logs -f producer consumer`. Kalau producer bilang semua
  booking sudah dikirim (replay penuh sekitar 5 jam), putar ulang stream (lihat Perintah yang berguna).
* **Pesan Kafka rusak** (bukan JSON, tanpa `booking_id`, nilai di luar jangkauan mapping): consumer tidak
  berhenti; pesannya masuk topic `new-bookings-dlq` dengan alasan di header, dan tercatat di log consumer.
  Coba dengan `docker compose exec consumer python -m streaming.demo dlq`.

## Sumber

* Antonio, de Almeida & Nunes (2019), [Hotel booking demand datasets](https://repositorio.iscte-iul.pt/bitstream/10071/16929/1/Hotelbookingdemanddatasets.pdf), Data in Brief, CC BY 4.0.
* [Hotel Booking Demand (Kaggle)](https://www.kaggle.com/datasets/jessemostipak/hotel-booking-demand).
