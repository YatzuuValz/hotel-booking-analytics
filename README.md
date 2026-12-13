# Real-Time Hotel Booking & Cancellation Risk Analytics Berbasis Elasticsearch

Tugas kelompok Basis Data Lanjut, Fasilkom UI, Gasal 2026/2027 (kelompok lockinla: Yahya, Fattan, Auriel).
Inti tugas: **NoSQL**. Data booking hotel diproses lewat ETL ke Elasticsearch, booking baru dialirkan lewat
Kafka dan diberi skor risiko pembatalan, lalu semuanya ditampilkan di dashboard Streamlit.

## Isi folder

| File / folder | Isi |
|---|---|
| [`Project Brief Hotel Booking Analytics.md`](Project%20Brief%20Hotel%20Booking%20Analytics.md) | **Mulai dari sini.** Konteks lengkap project (tugas, dataset, arsitektur, rancangan database, model, halaman, pembagian tugas) yang sudah sesuai dengan kode, plus **Log perubahan** di bagian bawah |
| `Project Brief Hotel Booking Analytics.pdf` | Versi asli brief (6 Nov 2026), sebelum disesuaikan; perbedaannya tercatat di Log perubahan |
| `Hotel_Booking_Analytics_BDL.pptx` | Deck pengajuan project (13 slide). Slide 1 sampai 10 versi pengajuan; slide 11 sampai 13 berisi apa yang berubah dan alasannya |
| [`Laporan_Hotel_Booking_Analytics.pdf`](Laporan_Hotel_Booking_Analytics.pdf) | Laporan untuk dikumpulkan (33 halaman): pendahuluan, arsitektur, rancangan database, daftar fitur, deskripsi setiap halaman. `.docx` adalah versi Word yang bisa diedit |
| [`Presentasi_Hotel_Booking_Analytics.pdf`](Presentasi_Hotel_Booking_Analytics.pdf) | Slide presentasi akhir yang berfokus pada hasil (17 slide, sekitar 11 menit: 8,5 menit slide + 2,5 menit demo langsung): ringkasan hasil, sistem, empat temuan data, model, streaming, aplikasi, kesimpulan. `.pptx` berisi catatan pembicara dan alokasi waktu per slide |
| [`hotel-booking-analytics/`](hotel-booking-analytics/) | Source code lengkap + dataset; lihat [README-nya](hotel-booking-analytics/README.md) |

## Menjalankan

Butuh Docker Desktop (RAM untuk Docker minimal 4 GB). Dataset `hotel_bookings.csv` sudah ada di `hotel-booking-analytics/data/`.

```bash
cd hotel-booking-analytics
docker compose up --build
```

Lalu buka http://localhost:8501. Penjelasan service, port, dan troubleshooting ada di
[hotel-booking-analytics/README.md](hotel-booking-analytics/README.md).

Perintah yang sering dipakai (sama di PowerShell dan bash, dijalankan dari `hotel-booking-analytics/`):

```bash
docker compose run --rm -e FORCE_RELOAD=1 etl                       # muat ulang data ke index baru + latih ulang model
docker compose run --rm -e FORCE_RETRAIN=1 etl                      # hanya latih ulang model
docker compose stop producer                                        # putar ulang stream dari awal:
docker compose exec consumer python -m streaming.reset_stream       # hapus booking stream (producer harus berhenti)
docker compose start producer
```

## Status (9 Des 2026)

- Source code selesai dan sudah dijalankan penuh di satu laptop: ETL, model, streaming, hasil akhir booking
  stream, dan 8 halaman dashboard. Repo GitHub ini sudah ada.
- 9 Des 2026: perbaikan setelah review. Kebocoran data di model diperbaiki (kolom parkir dibuang, training
  as-of), jadi ROC-AUC turun dari 0,895 ke 0,790 (validasi) dan 0,795 (replay), angka yang jujur. Ditambah
  alias + index template, partial update dengan `if_seq_no`, DLQ Kafka, PIT + `search_after`, dan agregasi
  `bucket_script` / `percentiles` / `cardinality` / `significant_terms`. Rinciannya di Log perubahan brief.
- 9 Des 2026 (batch kedua): siap dikumpulkan dari sisi kode. Clone bersih dari GitHub diuji jalan dari nol;
  diperbaiki build image yang macet, klik Live Monitor dan drill-down yang hilang saat stream berjalan, peta
  yang butuh internet, port yang terbuka ke jaringan, dan consumer yang bisa macet karena pesan rusak.
  Naskah demo: [hotel-booking-analytics/DEMO.md](hotel-booking-analytics/DEMO.md).
- 9 Des 2026: laporan selesai, [Laporan_Hotel_Booking_Analytics.pdf](Laporan_Hotel_Booking_Analytics.pdf)
  (versi Word untuk diedit: `Laporan_Hotel_Booking_Analytics.docx`).
- 10 Des 2026: slide presentasi selesai ([Presentasi_Hotel_Booking_Analytics.pdf](Presentasi_Hotel_Booking_Analytics.pdf)).
- 13 Des 2026: review ulang semua deliverable (kepatuhan pada soal, akurasi angka, link, proofreading) dan perbaikannya.
- 14 Des 2026: deck presentasi akhir dibuat ulang dengan fokus pada hasil (temuan data, performa query, hasil model) di atas template UI yang sama dengan deck pengajuan, sekitar 11 menit; diperiksa ulang oleh 4 pemeriksa (angka, tampilan, isi, file dan link).
- Belum: uji di laptop anggota lain, video demo (urutan 16 langkah di DEMO.md), zip ke SCELE.
- Deck pengajuan (`Hotel_Booking_Analytics_BDL.pptx`): slide 11 sampai 13 ("Pembaruan") menjelaskan perubahan dari rancangan, perbaikan model, dan fitur baru.
  Slide 4 sampai 10 sengaja dibiarkan sebagai versi pengajuan, jadi masih menyebut: slide 4 (MinIO, pembagian
  "menurut tanggal kedatangan"), slide 5 (contoh `B-000123`, `room_nights`), slide 6
  (hanya Logistic Regression 4 fitur), slide 7 sampai 10 (6 halaman, "Tren Bulanan", halaman "Detail Booking", MinIO).

## Catatan untuk reviewer (manusia atau AI)

- Kalau brief PDF dan brief Markdown berbeda, yang berlaku adalah **Markdown**.
- Bagian yang paling penting dinilai adalah rancangan NoSQL: `hotel-booking-analytics/etl/es_mapping.json`
  (mapping eksplisit, `dynamic: strict`), `hotel-booking-analytics/etl/run_etl.py` (index template, alias,
  `_reindex`), `hotel-booking-analytics/streaming/outcome_updater.py` (partial update + `if_seq_no`), dan
  `hotel-booking-analytics/app/lib/queries.py` (query dan agregasi Elasticsearch; sebagian ada langsung di `app/views/`).
- Dataset: Antonio, de Almeida & Nunes (2019), *Hotel booking demand datasets*, Data in Brief, lisensi CC BY 4.0.
