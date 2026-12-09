# Naskah demo

Panduan untuk merekam video demo dan untuk demo langsung saat presentasi. Semua perintah
dijalankan dari folder `hotel-booking-analytics/` dan sama di PowerShell maupun bash.

Yang didemokan adalah aplikasi web (dashboard Streamlit) di browser, ditambah "di balik layar":
terminal, Elasticsearch, storage S3, dan Kafka. Tidak perlu hosting: semuanya jalan di satu laptop
lewat Docker, dan setelah image ter-download tidak perlu internet lagi (peta juga lokal).

## 1. Persiapan (sekali, butuh internet)

1. Docker Desktop menyala, memori untuk Docker minimal 4 GB. Tutup aplikasi berat lain.
2. Jalankan sekali sampai selesai (download image sekitar 2 sampai 3 GB):

   ```
   docker compose up --build -d
   docker compose ps
   ```

   Tunggu sampai `etl` berstatus `Exited (0)` dan service lain `Up`. Cek http://localhost:8501.

## 2. Sebelum merekam (20 sampai 30 menit sebelumnya)

Setelah sekitar 5 jam semua booking replay sudah terkirim dan Live Monitor jadi sepi. Putar ulang
stream dari awal supaya ada booking baru yang masuk saat direkam:

```
docker compose stop producer
docker compose exec consumer python -m streaming.reset_stream
docker compose start producer
```

Hasil akhir booking stream mulai tercatat setelah sekitar 10 menit (service `outcomes` menunggu
"jam replay" melewati tanggal check-out). Kalau ingin langsung ada untuk demo:

```
docker compose exec consumer python -m streaming.outcome_updater --all
```

Opsional, stream lebih cepat: salin `.env.example` ke `.env`, ubah `STREAM_DELAY_MIN=0.3` dan
`STREAM_DELAY_MAX=0.8`, lalu `docker compose up -d --no-deps producer`.

Checklist: semua service `Up`, browser di zoom 90% sampai 100%, notifikasi laptop dimatikan,
tab yang dibuka: dashboard (`localhost:8501`), RustFS console (`localhost:9001`), terminal.

## 3. Urutan demo (video sekitar 12 sampai 15 menit)

| # | Menit | Tampilkan | Cara | Poin yang dijelaskan |
|---|---|---|---|---|
| 1 | 0:00 | Arsitektur | Slide 4 / diagram brief | Dua jalur (batch dan streaming) bertemu di Elasticsearch |
| 2 | 1:00 | Semua service jalan | `docker compose ps`, lalu `docker compose logs etl` | 8 service; log ETL run pertama: 182 baris dibuang, cut-off 7 Mar 2017, bulk load, alias, hasil training (kalau ETL sudah pernah jalan, lognya hanya "dilewati": tunjukkan nomor 13) |
| 3 | 2:30 | Staging S3 | RustFS console `localhost:9001` (login `rustfsadmin` / `rustfsadmin`) | Bucket `raw/` (CSV asli), `clean/` (Parquet), `models/` (model + metadata) |
| 4 | 3:30 | Rancangan NoSQL | `docker compose exec consumer python -m streaming.demo info` | Alias `hotel-bookings` → index berversi, index template, `_meta`, jumlah dokumen per sumber |
| 5 | 4:30 | Skema terkontrol | `docker compose exec consumer python -m streaming.demo strict` | `dynamic: strict` menolak field yang tidak ada di mapping |
| 6 | 5:00 | Ringkasan | Dashboard, halaman Ringkasan | KPI dari agregasi; buka "Query Elasticsearch" untuk menunjukkan Query DSL |
| 7 | 6:00 | Tren & Musim | Klik satu bulan → daftar booking → klik satu booking | Drill-down; arsiran "data parsial" untuk 2017 |
| 8 | 7:30 | Segmen, Pembatalan, Asal Tamu | Ganti filter di sidebar, klik segmen, klik negara di peta | Filter global, `terms`, `range`, `percentiles`, `cardinality`, `bucket_script` |
| 9 | 9:00 | Live Monitor | Tunggu booking masuk, klik booking merah | Booking dari Kafka langsung diberi skor; feed dijeda saat detail dibuka |
| 10 | 10:30 | Ketahanan pipeline | `docker compose exec consumer python -m streaming.demo dlq` | Pesan rusak masuk topic `new-bookings-dlq`, consumer tetap jalan |
| 11 | 11:30 | Cari Booking | Cari `CH-0401`, download CSV | `prefix` query; export lewat PIT + `search_after` tanpa batas 10.000 |
| 12 | 12:30 | Info Model | Halaman Info Model | Perbandingan model, as-of training, evaluasi langsung dari partial update (`if_seq_no`), `significant_terms` |
| 13 | 14:00 | (opsional) Muat ulang tanpa downtime | `docker compose run --rm -e FORCE_RELOAD=1 etl` sambil dashboard tetap dibuka | Index baru, `_reindex` dokumen stream, alias dipindah atomik |

Untuk demo langsung saat presentasi (maksimal 20 menit termasuk slide), cukup nomor 4, 7, 9, 10,
dan 12 (sekitar 6 menit). Siapkan videonya sebagai cadangan.

## 4. Kalau ada masalah

| Gejala | Penyebab dan solusi |
|---|---|
| `port is already allocated` | Port dipakai aplikasi lain. Salin `.env.example` ke `.env`, ganti mis. `S3_PORT=9010` atau `APP_PORT=8502` |
| Elasticsearch `Exited (137)` | RAM Docker kurang. Naikkan memori Docker Desktop atau tutup aplikasi lain |
| Live Monitor tidak bertambah | Stream sudah selesai: jalankan langkah reset di bagian 2. Cek juga `docker compose logs -f producer consumer` |
| `reset_stream` bilang producer masih berjalan | Jalankan `docker compose stop producer` dulu |
| Info Model kosong | Model masih dilatih; tunggu `docker compose logs etl` menulis "Model ... disimpan" lalu muat ulang halaman |
| Halaman "Page not found" sekali setelah restart | Tab browser masih memegang sesi lama; muat ulang halaman |
