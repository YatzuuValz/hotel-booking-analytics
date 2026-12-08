# Real-Time Hotel Booking & Cancellation Risk Analytics Berbasis Elasticsearch

Tugas kelompok Basis Data Lanjut, Fasilkom UI, Gasal 2026/2027 (kelompok lockinla).

Dashboard analitik booking hotel. Sekitar 119 ribu booking historis diproses lewat ETL ke
**Elasticsearch** (database NoSQL utama), lalu booking baru dialirkan lewat **Kafka** dan
langsung diberi skor risiko pembatalan sebelum disimpan ke index yang sama.

```
JALUR BATCH (sekali di awal)                 JALUR STREAMING (terus-menerus)
hotel_bookings.csv                           10% booking terbaru (urut booking_date)
  -> RustFS raw/  (CSV asli)                   -> producer.py  -> Kafka topic new-bookings
  -> transform.py (Pandas)                     -> consumer.py: transform.py yang sama
  -> RustFS clean/ (Parquet)                                   + model dari RustFS models/
  -> Bulk API -> Elasticsearch  <------------------------------ index 1 dokumen per booking
  -> train_model.py -> RustFS models/
                       Elasticsearch index hotel-bookings -> Streamlit dashboard (8 halaman)
```

## Cara menjalankan

Butuh Docker Desktop dengan RAM minimal 4 GB untuk Docker.

1. Download dataset [Hotel Booking Demand di Kaggle](https://www.kaggle.com/datasets/jessemostipak/hotel-booking-demand)
   lalu taruh `hotel_bookings.csv` di folder `data/` (di repo ini file-nya sudah disertakan). Tanpa akun Kaggle, file yang sama (119.390 baris, 32 kolom)
   bisa diunduh dari mirror TidyTuesday:

   ```bash
   curl -L -o data/hotel_bookings.csv https://raw.githubusercontent.com/rfordatascience/tidytuesday/master/data/2020/2020-02-11/hotels.csv
   ```
2. Jalankan:

   ```bash
   docker compose up --build
   ```

3. Buka dashboard di http://localhost:8501.

Saat pertama kali, service `etl` memuat data dan melatih model (sekitar 1 sampai 3 menit).
Setelah itu `producer` dan `consumer` mulai jalan, dan halaman **Live Monitor** terisi booking baru setiap 1 sampai 2 detik.

| Alamat | Isi |
|---|---|
| http://localhost:8501 | Dashboard Streamlit |
| http://localhost:9200 | Elasticsearch API, mis. `/hotel-bookings/_count` |
| http://localhost:9001 | RustFS console, storage S3 (login `rustfsadmin` / `rustfsadmin`) |
| http://localhost:5601 | Kibana, hanya kalau dijalankan dengan `docker compose --profile kibana up` |

Perintah yang berguna:

```bash
docker compose logs -f etl consumer     # lihat proses ETL dan skor booking baru
FORCE_RELOAD=1 docker compose up etl    # muat ulang data dan latih ulang model
docker compose down -v                  # hapus semua container dan data (mulai dari nol)
```

Pengaturan (kecepatan stream, ambang risk level, versi image) ada di `.env.example`. Salin ke `.env` untuk mengubahnya.

## Struktur

```
docker-compose.yml   7 service: elasticsearch, kafka, storage (RustFS), etl, producer, consumer, app (+ kibana opsional)
Dockerfile           satu image Python untuk etl, producer, consumer, app (versi library sama)
common/              konfigurasi, client Elasticsearch, helper storage S3 (boto3)
etl/
  transform.py       cleaning + kolom turunan, dipakai ETL batch DAN consumer
  run_etl.py         raw -> clean -> Elasticsearch (Bulk API)
  es_mapping.json    settings + mapping eksplisit index hotel-bookings
ml/
  features.py        daftar fitur model (tanpa kolom yang bocor)
  train_model.py     Logistic Regression vs Random Forest, simpan ke bucket models/
streaming/
  producer.py        replay booking ke Kafka (1 per 1-2 detik)
  consumer.py        Kafka -> transform -> model -> Elasticsearch
app/
  Home.py            navigasi + filter global di sidebar
  lib/queries.py     semua Query DSL Elasticsearch yang dipakai dashboard
  pages/             8 halaman
../Project Brief Hotel Booking Analytics.md   konteks lengkap project + log perubahan (di folder atas)
```

## Rancangan database (Elasticsearch)

* **Satu booking = satu dokumen JSON** di index `hotel-bookings`. Semua informasi booking
  ada di dokumen itu (denormalisasi), jadi tidak ada JOIN.
* `_id` dokumen = `booking_id` (mis. `CH-000123`, `RH-040060`), jadi pesan Kafka yang terbaca dua kali
  hanya menimpa dokumen yang sama.
* **Mapping eksplisit** dengan `"dynamic": "strict"` (lihat `etl/es_mapping.json`): kategori bertipe
  `keyword` untuk filter dan agregasi, angka `integer`/`float`, tanggal `date`. Field yang tidak
  terdaftar ditolak, jadi skema tetap rapi.
* Settings: `number_of_shards: 1`, `number_of_replicas: 0` (satu node, cluster tetap green),
  `refresh_interval: 1s` (near real-time). Saat bulk load, refresh dimatikan sementara (`-1`) supaya
  lebih cepat, lalu dikembalikan ke `1s`.
* Dokumen dari stream tidak punya `is_canceled` (hasilnya belum diketahui saat booking masuk),
  tetapi punya `risk_score`, `risk_level`, `revenue_at_risk`, `ingested_at`, dan `model_version`.

Lapisan penyimpanan:

| Lapisan | Tempat | Isi |
|---|---|---|
| Raw | RustFS bucket `raw/` | `hotel_bookings.csv` asli, tidak diubah |
| Clean | RustFS bucket `clean/` | `historical.parquet`, `replay.parquet`, `replay_queue.parquet`, `etl_summary.json` |
| Model | RustFS bucket `models/` | `cancel_model.joblib`, `model_metadata.json` |
| Serving | Elasticsearch index `hotel-bookings` | Data yang di-query dashboard |

Fitur Elasticsearch yang dipakai dashboard (setiap grafik punya tombol **Query Elasticsearch** untuk melihat query-nya):

| Kebutuhan | Fitur Elasticsearch |
|---|---|
| KPI | `bool` + `filter`, agregasi `filter`, `avg`, `sum` |
| Tren bulanan | `date_histogram` per bulan + sub-agregasi |
| Musim (bulan dalam setahun) | `terms` pada `arrival_month` |
| Segmen, negara, deposit, channel | agregasi `terms` |
| Rentang lead time | agregasi `range` |
| Drill-down ke daftar booking | `bool` query dengan `term` / `range`, paging `from` / `size` |
| Cari booking | GET by `_id`, `prefix` pada `booking_id` |
| Live Monitor | `range` `ingested_at >= now-5m`, `date_histogram` per menit, sort `ingested_at` desc |

## Halaman dashboard

Filter global di sidebar (tipe hotel, rentang tanggal kedatangan, market segment, sumber data) berlaku di semua halaman.

| Grup | Halaman | Isi | Drill-down |
|---|---|---|---|
| Ringkasan | Ringkasan | KPI: total booking, cancellation rate, rata-rata ADR, estimasi revenue, room nights; tren kecil; per hotel; status pipeline | Filter global |
| Ringkasan | Tren & Musim | Booking vs batal per bulan, ADR per bulan, room nights, pola musiman | Klik bulan -> daftar booking -> detail |
| Analisis | Segmen Pasar | Volume, cancel rate, ADR, revenue per market segment / channel / tipe customer / meal | Klik segmen -> daftar booking -> detail |
| Analisis | Analisis Pembatalan | Cancel rate per lead time, deposit, segmen, channel, tipe customer, tamu berulang, riwayat batal | Klik kategori -> daftar booking -> detail |
| Analisis | Asal Tamu | Peta choropleth jumlah booking / cancel rate, top 10 negara | Klik negara -> tren + daftar booking |
| Operasional | Live Monitor | Feed stream yang refresh tiap 5 detik, booking masuk, sebaran risk level, risiko tinggi merah | Klik booking -> detail, skor, saran tindakan |
| Operasional | Cari Booking | Cari `booking_id`, filter tambahan, paging, download CSV | Klik baris -> detail lengkap |
| Model | Info Model | Perbandingan model, metrik pada data replay, confusion matrix, feature importance, risk level | - |

## Model risiko pembatalan

* Data historis diurutkan menurut `booking_date`: 80% paling awal untuk latih, 20% berikutnya untuk validasi.
  Data replay (10% terbaru) jadi data uji, yaitu persis booking yang dikirim lewat stream.
* Logistic Regression (baseline) dibandingkan dengan Random Forest pada ROC-AUC validasi; yang terbaik
  dilatih ulang dengan seluruh data historis dan disimpan sebagai satu `Pipeline` scikit-learn.
* Kolom yang dibuang karena data leakage: `is_canceled` (label), `reservation_status`,
  `reservation_status_date`, `assigned_room_type`, `booking_changes`.
* Risk level: Rendah < 0,4 ≤ Sedang < 0,7 ≤ Tinggi. Halaman Info Model menunjukkan persentase batal
  sebenarnya di tiap level pada data validasi dan replay.

## Keterbatasan

* Data hotel Portugal 2015 sampai 2017; data per transaksi hotel Indonesia tidak tersedia untuk publik.
* Tidak ada jumlah kamar, jadi okupansi diganti **room nights**.
* Streaming adalah simulasi (replay data lama). Tanggal kedatangan booking stream tetap tanggal asli;
  waktu masuk sistem ada di `ingested_at`.

## Kalau ada masalah

* **Kenapa RustFS, bukan MinIO**: rencana awal memakai MinIO, tetapi MinIO Community berhenti merilis
  image sejak Oktober 2025 dan per Desember 2026 image-nya sudah tidak bisa di-pull (quay.io 401,
  Docker Hub tidak ada). RustFS adalah object storage S3-compatible, jadi kode tetap sama (`boto3`).
  Untuk memakai storage lain, ganti `STORAGE_IMAGE` di `.env` dan sesuaikan service `storage`.
* **Elasticsearch berhenti sendiri / exit 137**: RAM Docker kurang. Naikkan memori Docker Desktop
  atau tutup aplikasi berat lain.
* **Dashboard bilang index belum ada**: tunggu `docker compose logs -f etl` sampai muncul `Selesai`.
* **Live Monitor kosong**: cek `docker compose logs -f producer consumer`.

## Sumber

* Antonio, Almeida & Nunes (2019), [Hotel booking demand datasets](https://repositorio.iscte-iul.pt/bitstream/10071/16929/1/Hotelbookingdemanddatasets.pdf), Data in Brief, CC BY 4.0.
* [Hotel Booking Demand (Kaggle)](https://www.kaggle.com/datasets/jessemostipak/hotel-booking-demand).
