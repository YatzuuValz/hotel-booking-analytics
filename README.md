# Real-Time Hotel Booking & Cancellation Risk Analytics Berbasis Elasticsearch

Tugas kelompok Basis Data Lanjut, Fasilkom UI, Gasal 2026/2027 (kelompok lockinla: Yahya, Fattan, Auriel).
Inti tugas: **NoSQL**. Data booking hotel diproses lewat ETL ke Elasticsearch, booking baru dialirkan lewat
Kafka dan diberi skor risiko pembatalan, lalu semuanya ditampilkan di dashboard Streamlit.

## Isi folder

| File / folder | Isi |
|---|---|
| [`Project Brief Hotel Booking Analytics.md`](Project%20Brief%20Hotel%20Booking%20Analytics.md) | **Mulai dari sini.** Konteks lengkap project (tugas, dataset, arsitektur, rancangan database, model, halaman, pembagian tugas) yang sudah sesuai dengan kode, plus **Log perubahan** di bagian bawah |
| `Project Brief Hotel Booking Analytics.pdf` | Versi asli brief (6 Nov 2026), sebelum disesuaikan; perbedaannya tercatat di Log perubahan |
| `Hotel_Booking_Analytics_BDL.pptx` | Deck pengajuan project (10 slide) |
| [`hotel-booking-analytics/`](hotel-booking-analytics/) | Source code lengkap + dataset; lihat [README-nya](hotel-booking-analytics/README.md) |

## Menjalankan

Butuh Docker Desktop (RAM untuk Docker minimal 4 GB). Dataset `hotel_bookings.csv` sudah ada di `hotel-booking-analytics/data/`.

```bash
cd hotel-booking-analytics
docker compose up --build
```

Lalu buka http://localhost:8501. Penjelasan service, port, dan troubleshooting ada di
[hotel-booking-analytics/README.md](hotel-booking-analytics/README.md).

## Status (9 Des 2026)

- Source code selesai dan sudah dijalankan penuh di satu laptop: ETL, model, streaming, dan 8 halaman dashboard.
- Belum: uji di laptop lain, laporan PDF, slide presentasi PDF, video demo.
- Deck masih perlu disesuaikan di beberapa slide (lihat Log perubahan di brief): slide 4 (pembagian data menurut
  `booking_date`, staging RustFS bukan MinIO) dan slide 7 (8 halaman, bukan 6).

## Catatan untuk reviewer (manusia atau AI)

- Kalau brief PDF dan brief Markdown berbeda, yang berlaku adalah **Markdown**.
- Bagian yang paling penting dinilai adalah rancangan NoSQL: `hotel-booking-analytics/etl/es_mapping.json`
  (mapping eksplisit, `dynamic: strict`) dan `hotel-booking-analytics/app/lib/queries.py` (semua query dan agregasi Elasticsearch).
- Dataset: Antonio, Almeida & Nunes (2019), *Hotel booking demand datasets*, Data in Brief, lisensi CC BY 4.0.
