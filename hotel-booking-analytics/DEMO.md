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
   docker compose ps -a
   ```

   Tunggu sampai `etl` berstatus `Exited (0)` dan service lain `Up` (tanpa `-a`, service yang sudah selesai
   seperti `etl` tidak ditampilkan). Cek http://localhost:8501.

## 2. Sebelum merekam (20 sampai 30 menit sebelumnya)

Setelah sekitar 5 jam semua booking replay sudah terkirim dan Live Monitor jadi sepi. Putar ulang
stream dari awal supaya ada booking baru yang masuk saat direkam:

```
docker compose stop producer
docker compose exec consumer python -m streaming.reset_stream
docker compose start producer
```

Hasil akhir booking stream tercatat bertahap: service `outcomes` mencatatnya begitu "jam replay" (tanggal
booking terbaru yang sudah dikirim) melewati `reservation_status_date` booking itu, yaitu tanggal batal atau
check-out. Dalam 10 menit pertama baru puluhan booking yang punya hasil akhir. Kalau ingin langsung ada untuk demo:

```
docker compose exec consumer python -m streaming.outcome_updater --all
```

Opsional, stream lebih cepat: salin `.env.example` ke `.env`, ubah `STREAM_DELAY_MIN=0.3` dan
`STREAM_DELAY_MAX=0.8`, lalu `docker compose up -d --no-deps producer`.

Checklist: semua service `Up`, browser di zoom 90% sampai 100%, notifikasi laptop dimatikan,
tab yang dibuka: dashboard (`localhost:8501`), RustFS console (`localhost:9001`), terminal.

## 3. Urutan video demo (sekitar 15 menit)

Video wajib menunjukkan semua fitur di Tabel 4.1 laporan. Kolom "Fitur" merujuk ke nomor di tabel itu.

| # | Menit | Tampilkan | Cara | Poin yang dijelaskan | Fitur |
|---|---|---|---|---|---|
| 1 | 0:00 | Arsitektur | Slide 4 presentasi (atau Gambar 2.1 laporan) | Dua jalur (batch dan streaming) bertemu di Elasticsearch | – |
| 2 | 0:45 | Semua service jalan | `docker compose ps -a`, lalu `docker compose logs etl` | 8 service dari satu perintah `docker compose up`; log ETL: 182 baris dibuang, cut-off 7 Mar 2017, bulk load, alias, hasil training (kalau ETL sudah pernah jalan, lognya hanya "dilewati"; log lengkap terlihat di langkah 16) | 1, 23 |
| 3 | 1:45 | Staging S3 | RustFS console `localhost:9001` (login `rustfsadmin` / `rustfsadmin`) | Bucket `raw/` (CSV asli), `clean/` (Parquet), `models/` (model + metadata) | 2 |
| 4 | 2:30 | Rancangan NoSQL | `docker compose exec consumer python -m streaming.demo info` | Alias `hotel-bookings` → index berversi, index template, `_meta`, jumlah dokumen per sumber | 6 |
| 5 | 3:15 | Skema terkontrol | `docker compose exec consumer python -m streaming.demo strict` | `dynamic: strict` menolak field yang tidak ada di mapping | – |
| 6 | 3:45 | Ringkasan dan filter global | Halaman Ringkasan; di sidebar ganti Tipe hotel, Rentang tanggal kedatangan, Market segment, dan Sumber data (Historis / Stream) | KPI dari agregasi berubah mengikuti filter; buka "Query Elasticsearch" untuk menunjukkan Query DSL | 7, 8, 14 |
| 7 | 5:00 | Tren & Musim | Klik satu bulan → daftar booking → klik satu booking; lihat grafik ADR dan room nights | Drill-down sampai detail; pola musim; arsiran "data parsial" untuk 2017 | 9, 13, 15 |
| 8 | 6:15 | Segmen Pasar | Ganti "Kelompokkan menurut" (Market segment, Distribution channel, Tipe customer, Paket makan), klik satu batang | `terms`, `bucket_script`, `percentiles` untuk median ADR | 10, 13 |
| 9 | 7:00 | Analisis Pembatalan | Pilih beberapa dari 7 faktor (mis. Lead time, Jenis deposit, Riwayat batal sebelumnya) | `range` untuk lead time; faktor dengan cancellation rate tertinggi | 11 |
| 10 | 7:45 | Asal Tamu | Ganti "Warna peta" (Jumlah booking / Cancellation rate), klik satu negara di peta | `cardinality` jumlah negara; tren dan daftar booking negara itu | 12, 13 |
| 11 | 8:30 | Live Monitor | Tunggu booking masuk; nyalakan "Hanya tampilkan risiko Tinggi"; klik booking merah; klik "▶ Lanjutkan live" | Booking dari Kafka langsung diberi skor; feed dijeda saat detail dibuka | 4, 16, 17 |
| 12 | 9:45 | Ikuti satu booking | `docker compose logs -f --tail 3 producer consumer`, catat satu ID dari baris "Terkirim", lalu ketik ID itu di Cari Booking | Satu booking berjalan dari replay → Kafka → consumer (skor) → Elasticsearch → dashboard | 3, 4 |
| 13 | 10:30 | Ketahanan pipeline | `docker compose exec consumer python -m streaming.demo dlq` | Pesan rusak masuk topic `new-bookings-dlq`, consumer tetap jalan | 22 |
| 14 | 11:15 | Cari Booking | Ketik ID lengkap `CH-064910` (detail, termasuk prediksi vs kenyataan); ketik awalan `CH-0401`; pakai filter Risk level, Status pembatalan, Negara, Jenis deposit; klik "Siapkan file CSV" lalu download | GET by `_id`, `prefix` query, export lewat PIT + `search_after` tanpa batas 10.000 | 17, 18, 19 |
| 15 | 12:30 | Info Model | Halaman Info Model | Perbandingan model, as-of training, evaluasi langsung dari partial update (`if_seq_no`), `significant_terms` | 5, 20, 21 |
| 16 | 13:30 | Muat ulang tanpa downtime | `docker compose run --rm -e FORCE_RELOAD=1 etl python -m etl.run_etl` sambil dashboard tetap dibuka dan di-refresh | Index baru, `_reindex` dokumen stream, alias dipindah atomik; dashboard tidak pernah kosong | 6 |

## 4. Demo langsung saat presentasi (2,5 menit)

Total presentasi sekitar 11 menit (batas soal 20 menit): slide sekitar 8,5 menit, demo 2,5 menit.
Urutannya sama dengan slide 14. Buka tiga tab lebih dulu (Tren & Musim, Live Monitor, Info Model)
dan ketik dua perintah demo sekali sebelum maju. Kalau ada kendala, putar bagian yang sama dari video.

| Menit | Langkah di atas | Yang ditunjukkan |
|---|---|---|
| 0:00 | 5 | `streaming.demo strict`: dokumen dengan field asing ditolak |
| 0:30 | 7 | Tren & Musim: klik bulan → daftar → detail; buka Query DSL |
| 1:10 | 11 | Live Monitor: booking baru masuk, klik booking merah, lanjutkan live |
| 1:55 | 13 dan 15 | `streaming.demo dlq`, lalu Info Model: prediksi dibanding hasil nyata |

Kalau ada waktu lebih, tambahkan `streaming.demo info` (langkah 4) dan ganti satu filter di sidebar.

## 5. Kalau ada masalah

| Gejala | Penyebab dan solusi |
|---|---|
| `port is already allocated` | Port dipakai aplikasi lain. Salin `.env.example` ke `.env`, ganti mis. `S3_PORT=9010` atau `APP_PORT=8502` |
| Elasticsearch `Exited (137)` | RAM Docker kurang. Naikkan memori Docker Desktop atau tutup aplikasi lain |
| Live Monitor tidak bertambah | Stream sudah selesai: jalankan langkah reset di bagian 2. Cek juga `docker compose logs -f producer consumer` |
| `reset_stream` bilang producer masih berjalan | Jalankan `docker compose stop producer` dulu |
| Info Model kosong | Model masih dilatih; tunggu `docker compose logs etl` menulis "Model ... disimpan" lalu muat ulang halaman |
| Halaman "Page not found" sekali setelah restart | Tab browser masih memegang sesi lama; muat ulang halaman |
