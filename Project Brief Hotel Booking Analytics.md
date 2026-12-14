# Project Brief: Hotel Booking Analytics

Nov 6, 2026 · @Yahya · **diperbarui 9 Des 2026**

> Isi dokumen ini sudah disesuaikan dengan kode yang berjalan di folder `hotel-booking-analytics/`. Apa saja yang berubah dari rencana awal ada di **Log perubahan** di bagian paling bawah. Versi asli tetap ada di `Project Brief Hotel Booking Analytics.pdf`.

Kelompok kami membangun dashboard analitik booking hotel: 107.138 booking historis diproses lewat ETL ke Elasticsearch, lalu 12.070 booking terbaru dialirkan secara streaming dan langsung diberi skor risiko pembatalan. Dokumen ini adalah konteks lengkap untuk anggota kelompok dan AI yang membantu mereka.

## Konteks tugas

Ini tugas kelompok mata kuliah Basis Data Lanjut, Fasilkom UI, semester Gasal 2026/2027, berbobot 35% dari nilai akhir (nilai maksimum 100, tenggat masih TBA). Tujuannya menerapkan teknologi basis data lanjutan seperti NoSQL atau NewSQL, jadi RDBMS biasa tidak boleh menjadi database utama.

Anggota kelompok: Yahya Muhandar, Fattan, Auriel.

Syarat dari dosen:

- Cari dataset yang bermanfaat secara praktis jika diolah. Domain bebas.
- Lakukan ETL atau ELT.
- Buat aplikasi sederhana atau dashboard yang melibatkan pipeline database NoSQL/NewSQL, big data, atau data streaming.
- Bahasa, framework, dan library bebas, selama ada pipeline data.

| Deliverable | Format | Isi wajib |
|---|---|---|
| Laporan | PDF | Pendahuluan (masalah yang diselesaikan, calon user), rancangan database atau data warehouse, daftar fitur, deskripsi setiap halaman aplikasi |
| Presentasi | PDF | Poin penting laporan, untuk presentasi maksimal 20 menit |
| Source code | Kode lengkap | Harus bisa dijalankan |
| Video demo | Video | Menunjukkan semua fitur yang dibuat |

Semua deliverable dikumpulkan di SCELE dalam satu file zip.

Contoh project di PDF dosen adalah sistem analitik universitas dari data LMS: ETL ke MongoDB, lalu dashboard dengan filter, klik chart untuk melihat detail, dan drill-down. Komponen contohnya Python (Pandas, Dask) untuk ETL, MinIO untuk staging, MongoDB / ElasticSearch / HBase sebagai database NoSQL, GoLang dan Vue 3 / React.js untuk aplikasi, Airflow untuk orkestrasi, dan Docker Compose untuk kontainer. Project kita mengikuti pola yang sama.

Topik yang sudah diambil kelompok lain, jadi jangan dibuat mirip: monitoring berita, statistik saham/currency, telemetri F1, kualitas udara Jabodetabek, penjualan e-commerce (TiDB), pasar crypto Binance, hotspot kebakaran hutan, harga pangan, dan peta gempa BMKG. Hampir semuanya memakai MongoDB, dan belum ada yang memakai Elasticsearch.

## Ringkasan project

Judul usulan: **Real-Time Hotel Booking & Cancellation Risk Analytics Berbasis Elasticsearch**. Aplikasinya membantu hotel memahami pola booking dari data lama dan mengenali booking baru yang berisiko batal sejak booking itu masuk.

**Masalah yang diselesaikan.** Pembatalan booking membuat hotel kehilangan pendapatan, karena kamar yang batal mendadak sering tidak sempat dijual lagi. Analoginya seperti restoran yang menyiapkan meja untuk reservasi, lalu tamunya tidak datang: meja itu kosong karena sudah terlambat ditawarkan ke orang lain. Kalau risiko batal diketahui lebih awal, hotel bisa bertindak, misalnya menghubungi tamu, meminta deposit, atau melakukan overbooking yang terukur.

| User | Kebutuhan | Halaman yang paling dipakai |
|---|---|---|
| Revenue manager | Mengatur harga dan strategi penjualan berdasarkan musim dan segmen pasar | Tren & Musim, Analisis Pembatalan |
| Staf reservasi / front office | Menindaklanjuti booking baru yang berisiko batal | Live Monitor, Cari Booking |
| Manajemen hotel | Melihat ringkasan performa dengan cepat | Ringkasan |

Alasan project ini cukup berbobot:

- Satu-satunya kelompok yang memakai Elasticsearch, jadi jelas berbeda dari kelompok lain.
- Streaming punya fungsi bisnis nyata: setiap booking baru langsung diberi skor risiko pembatalan.
- Memenuhi semua pola di contoh dosen: ETL, staging, database NoSQL, dashboard dengan filter dan drill-down, serta Docker Compose.
- Inti tugas ini adalah **NoSQL**: rancangan dokumen, mapping, dan agregasi Elasticsearch harus jadi bagian paling kuat di laporan dan demo.

Teks yang diajukan di sheet usulan project (dibiarkan apa adanya; staging sekarang memakai RustFS, bukan MinIO, lihat Log perubahan):

```
Usulan Project:
Real-Time Hotel Booking & Cancellation Risk Analytics Berbasis Elasticsearch

Deskripsi:
Dashboard analitik pemesanan hotel untuk membantu manajemen hotel memantau
okupansi, musim ramai, dan risiko pembatalan booking. Data historis diproses
melalui ETL lalu disimpan di Elasticsearch, sedangkan booking baru dialirkan
secara streaming dan langsung diberi skor risiko pembatalan. Pengguna dapat
memfilter data berdasarkan tipe hotel, periode, dan segmen pasar, serta
melakukan drill-down hingga detail booking.
Dataset: Hotel Booking Demand
(https://www.kaggle.com/datasets/jessemostipak/hotel-booking-demand)
Tech Stack: Python + Pandas (ETL), MinIO (staging), Apache Kafka (streaming),
Elasticsearch (NoSQL database), Scikit-learn, Streamlit (dashboard), Docker
Compose.
```

## Dataset

Dataset-nya [Hotel Booking Demand di Kaggle](https://www.kaggle.com/datasets/jessemostipak/hotel-booking-demand): satu file `hotel_bookings.csv` berisi 119.390 booking dengan 32 kolom, dari dua hotel di Portugal. Data aslinya berasal dari [paper Antonio, de Almeida & Nunes (2019), "Hotel booking demand datasets"](https://repositorio.iscte-iul.pt/bitstream/10071/16929/1/Hotelbookingdemanddatasets.pdf) di jurnal Data in Brief, berlisensi CC BY 4.0.

- **Resort Hotel** (Algarve): 40.060 booking.
- **City Hotel** (Lisbon): 79.330 booking.
- Rentang tanggal kedatangan: 1 Juli 2015 sampai 31 Agustus 2017, termasuk booking yang batal.

| Kelompok | Kolom | Dipakai untuk |
|---|---|---|
| Hotel | `hotel` (City Hotel / Resort Hotel) | Filter tipe hotel |
| Target | `is_canceled` (1 = batal, 0 = tidak) | Cancellation rate, label model |
| Waktu | `arrival_date_year`, `arrival_date_month`, `arrival_date_week_number`, `arrival_date_day_of_month`, `lead_time` (jarak hari dari booking dibuat sampai tanggal datang) | Tren bulanan, musim, tanggal booking dibuat |
| Lama menginap | `stays_in_weekend_nights`, `stays_in_week_nights` | Total malam, room nights |
| Tamu | `adults`, `children`, `babies`, `country` (kode negara 3 huruf), `is_repeated_guest`, `customer_type` | Profil dan asal tamu |
| Penjualan | `market_segment`, `distribution_channel`, `agent`, `company`, `deposit_type`, `meal`, `adr` | Analisis segmen dan revenue |
| Riwayat | `previous_cancellations`, `previous_bookings_not_canceled`, `booking_changes`, `days_in_waiting_list` | Fitur model |
| Kamar | `reserved_room_type`, `assigned_room_type`, `required_car_parking_spaces`, `total_of_special_requests` | Fitur model |
| Status akhir | `reservation_status` (Canceled / Check-Out / No-Show), `reservation_status_date` | Detail booking saja, **tidak boleh** dipakai model |

`adr` (Average Daily Rate) adalah rata-rata harga kamar per malam: total transaksi menginap dibagi jumlah malam.

**Pembersihan data yang perlu dilakukan** (angka pastinya dicek ulang saat EDA):

- `children` punya beberapa nilai kosong, isi dengan 0.
- `country` punya ratusan nilai kosong, isi dengan "Unknown".
- `agent` dan `company` bernilai "NULL" kalau booking tidak lewat agen atau perusahaan. Itu kategori "tidak ada", bukan data hilang, jadi jangan dibuang.
- `meal` punya nilai "Undefined" dan "SC" yang artinya sama (tanpa paket makan), jadi disatukan.
- Ada baris dengan jumlah tamu 0 (adults + children + babies = 0), dibuang.
- `adr` punya nilai negatif dan outlier ekstrem, dibuang atau dibatasi.
- `arrival_date_month` berupa nama bulan dalam bahasa Inggris ("July"), diubah jadi angka lalu digabung menjadi satu tanggal.

**Kolom turunan yang dibuat saat transform:**

- `arrival_date`: gabungan tahun, bulan, dan tanggal kedatangan.
- `booking_date` = `arrival_date` dikurangi `lead_time`. Ini penting untuk mengurutkan simulasi streaming sesuai waktu booking dibuat.
- `total_nights` = malam weekend + malam weekday.
- `total_guests` = adults + children + babies.
- `est_revenue` = `adr` × `total_nights`, dihitung hanya untuk booking yang tidak batal.

**Keterbatasan dan cara menjelaskannya di laporan:**

- Datanya hotel Portugal tahun 2015 sampai 2017. Alasannya, data booking hotel Indonesia per transaksi tidak tersedia untuk publik, sedangkan pola bisnisnya (musim, lead time, pembatalan) berlaku umum. Pipeline-nya bisa dipakai untuk data hotel lain dengan struktur yang sama.
- Tidak ada data jumlah total kamar, jadi okupansi tidak bisa dihitung dalam persen. Sebagai gantinya dipakai **room nights**, yaitu jumlah malam menginap yang terjual per periode.
- Streaming adalah simulasi: data lama diputar ulang seolah-olah booking baru yang masuk.
- **Data kedatangan 2017 tidak lengkap di data historis.** Data historis hanya berisi booking yang dibuat sebelum 7 Maret 2017. Kedatangan April sampai Juni 2017 yang sudah ada di sana kebanyakan booking jauh hari, yang lebih sering batal. Akibatnya cancellation rate bulan itu tampak 51 sampai 53%, padahal di data lengkap hanya sekitar 43%. Dashboard memberi catatan "data parsial" dan arsiran pada bulan tersebut. Angkanya makin lengkap selama stream berjalan, karena service `outcomes` mengisi hasil akhir booking stream (lihat Alur data).

## Arsitektur

Diagram (arsitektur pipeline · 2 jalur, 9 komponen): *Dua jalur data bertemu di Elasticsearch, lalu dibaca dashboard.*

```
JALUR BATCH: sekali di awal                      JALUR STREAMING: terus-menerus

CSV dari Kaggle ──────── 10% terbaru ──────────► Data replay
hotel_bookings.csv                               10% booking terbaru (cut-off 7 Mar 2017)
119.390 booking, 2015 sampai 2017                diurutkan menurut booking_date
   │ upload                                         │
   ▼                                                ▼
RustFS / S3 (staging) - - - - model - - -┐       Producer (Python)
raw/: CSV asli, tidak diubah             ┆       1 booking per 1 sampai 2 detik
clean/: Parquet, models/: file model     ┆       hanya kolom yang diketahui saat booking
   ▲ baca dan tulis                      ┆          │
   ▼                                     ┆          ▼
ETL dan training (Python)                ┆       Kafka (mode KRaft)
Pandas: cleaning, kolom turunan          ┆       topic new-bookings
scikit-learn: latih model pembatalan     ┆       antrean booking baru
   │ Bulk API                            ┆          │
   │                                     └ - - ► Consumer (Python)
   │                                             transform yang sama + model
   │                                             isi risk_score dan risk_level
   │                                                │ indeks tiap booking
   └──────────────► Elasticsearch ◄─────────────────┘
                    alias hotel-bookings, 1 dokumen = 1 booking
                    agregasi cepat, near real-time
                          │ query
                          ▼
                    Streamlit dashboard
                    8 halaman: filter, drill-down, live
                    untuk revenue manager dan staf hotel
```

Jalur batch memuat data historis sekali di awal. Jalur streaming mengirim booking baru satu per satu, lalu consumer memberi skor risiko memakai model dari storage S3 (RustFS). Keduanya masuk ke index Elasticsearch yang sama (lewat alias `hotel-bookings`), dan index itulah yang dibaca dashboard. Service kecil `outcomes` (tidak digambar) menambahkan hasil akhir ke dokumen stream saat waktu replay sudah melewati tanggal statusnya.

## Alur data langkah demi langkah

Pipeline punya dua jalur: **jalur batch** untuk data historis (jalan sekali di awal) dan **jalur streaming** untuk booking baru (jalan terus-menerus). Analoginya, batch seperti memindahkan seluruh arsip lama ke perpustakaan baru sekaligus, sedangkan streaming seperti surat baru yang datang satu per satu lewat ban berjalan, dicap tingkat prioritasnya, lalu langsung ditaruh di rak.

**Pembagian data.** Semua booking diurutkan berdasarkan `booking_date`. Sekitar 90% booking paling awal masuk jalur batch, dan sekitar 10% booking terbaru disimpan untuk simulasi streaming. Cut-off dipotong per tanggal utuh: booking yang dibuat sebelum 7 Maret 2017 jadi data historis (107.138 booking), sisanya jadi data replay (12.070 booking). Model hanya dilatih dengan data batch, jadi booking yang masuk lewat stream benar-benar data yang belum pernah dilihat model.

Jalur batch (`python -m etl.run_etl`, lalu `python -m ml.train_model`):

1. **Extract.** Upload `hotel_bookings.csv` ke bucket `raw/` di RustFS. Lapisan ini menyimpan data mentah apa adanya dan tidak pernah diubah.
2. **Transform.** Script Python membaca CSV dari `raw/`, memberi `booking_id` dari nomor baris CSV dengan awalan sesuai hotel (CSV-nya dimulai dengan Resort Hotel, jadi `RH-000001` sampai `RH-040060`, lalu City Hotel `CH-040061` sampai `CH-119390`), memeriksa kolom wajib, membersihkan data (182 baris dibuang), membuat kolom turunan, lalu menyimpan hasilnya ke bucket `clean/` dalam format Parquet: `historical.parquet`, `replay.parquet` (dengan label, hanya untuk evaluasi model), dan `replay_queue.parquet` (antrean untuk producer).
3. **Load.** Data historis dikirim ke index baru bernama `hotel-bookings-<waktu>` (settings dan mapping diambil dari index template) memakai Bulk API (2.000 dokumen per request), dengan field `source = "historical"`. Selama bulk load, `refresh_interval` dimatikan (`-1`) lalu dikembalikan ke `1s`. Kalau sudah ada index lama, dokumen stream-nya disalin dengan `_reindex`, lalu alias `hotel-bookings` dipindah ke index baru dalam satu request `_aliases` yang atomik, jadi dashboard tidak pernah melihat index kosong. Total sekitar 15 detik.
4. **Train model.** Data historis dipakai untuk melatih model prediksi pembatalan (cara pembagiannya di bagian Model). File model dan metadatanya disimpan ke bucket `models/`.

Kalau index sudah berisi data historis, ETL dilewati saat `docker compose up` berikutnya; training juga dilewati kalau model sudah ada di storage. Untuk mengulang:

| Perintah (PowerShell maupun bash) | Akibat |
|---|---|
| `docker compose run --rm -e FORCE_RELOAD=1 etl` | Index baru + pindah alias (dokumen stream ikut disalin), lalu model dilatih ulang |
| `docker compose run --rm -e FORCE_RETRAIN=1 etl` | Hanya melatih ulang model; consumer memuat model baru sendiri dalam sekitar 1 menit |
| `docker compose stop producer`, lalu `docker compose exec consumer python -m streaming.reset_stream`, lalu `docker compose start producer` | Hapus semua dokumen stream (`_delete_by_query`) dan putar ulang stream dari awal. Script menunggu consumer selesai menulis pesan terakhir, dan menolak menghapus kalau producer masih jalan |

Jalur streaming:

1. **Producer** (`streaming/producer.py`) membaca `replay_queue.parquet` sesuai urutan `booking_date`, lalu mengirim satu booking per pesan ke topic Kafka `new-bookings` dengan jeda 1 sampai 2 detik supaya terasa real-time. Pesan hanya berisi kolom yang diketahui saat booking dibuat, jadi `is_canceled`, `reservation_status`, `reservation_status_date`, `assigned_room_type`, `booking_changes`, dan `required_car_parking_spaces` tidak dikirim. Kalau producer di-restart, ia melanjutkan dari jumlah booking stream yang sudah ada di Elasticsearch.
2. **Consumer** (`streaming/consumer.py`) membaca tiap pesan, menjalankan fungsi transform yang **sama** dengan jalur batch, menghitung `risk_score` dengan model, menentukan `risk_level`, lalu menyimpannya ke Elasticsearch dengan `source = "stream"`, `ingested_at` = waktu sekarang, `revenue_at_risk` = ADR × malam × skor, dan `model_version`. `booking_id` dipakai sebagai `_id`, jadi pesan yang terbaca dua kali hanya menimpa dokumen yang sama. Pesan yang rusak (bukan JSON, kolom wajib hilang, tanpa `booking_id`, atau ditolak Elasticsearch dengan HTTP 4xx, mis. angka di luar jangkauan `integer`) dipindah ke topic **dead letter** `new-bookings-dlq` beserta alasannya, jadi consumer tidak berhenti. Penulisan ke Elasticsearch hanya diulang kalau masalahnya sementara (koneksi putus, 429, 5xx), dan consumer memuat model baru sendiri kalau versinya di storage berubah.
3. **Outcomes** (`streaming/outcome_updater.py`) mensimulasikan hasil akhir yang datang belakangan. "Jam" replay adalah `booking_date` booking stream terbaru. Setiap 20 detik, booking stream yang `reservation_status_date`-nya sudah lewat dari jam itu diberi hasil akhirnya (`is_canceled`, `reservation_status`, `est_revenue`, dan lain-lain) lewat **partial update** (`_update` dengan `doc`) dalam bulk. Update memakai `if_seq_no` + `if_primary_term` (optimistic concurrency): kalau dokumennya baru saja ditulis ulang consumer, update ditolak (409) dan dicoba lagi di putaran berikutnya. Setelah semua booking replay terkirim, jam replay dianggap terus berjalan, jadi hasil akhir booking terakhir (check-out September 2017) ikut tercatat. Dengan ini halaman Info Model bisa membandingkan prediksi dengan hasil nyata.
4. **Dashboard** Streamlit me-refresh bagian Live Monitor otomatis setiap 5 detik, jadi booking baru langsung muncul.

Catatan desain:

- Fungsi transform ditulis sekali di `etl/transform.py` lalu dipakai oleh ETL batch dan consumer. Kalau ditulis dua kali, hasilnya bisa beda dan skor model jadi tidak konsisten.
- Akses storage memakai `boto3` (API S3 biasa), jadi storage bisa diganti tanpa mengubah kode. Ini akhirnya terjadi: MinIO diganti RustFS.
- Analisis historis memakai tanggal asli (2015 sampai 2017). Live Monitor memakai `ingested_at`, yaitu waktu booking masuk ke sistem.
- Airflow (orkestrasi) tidak dipakai karena berat dijalankan di laptop. Service Docker `etl` menjalankan ETL dan training sekali saat startup.

## Rancangan database (Elasticsearch)

Satu booking disimpan sebagai satu dokumen JSON di index `hotel-bookings`, dan semua informasi booking ada di dokumen itu (denormalisasi), jadi tidak perlu JOIN. Analoginya, RDBMS seperti lemari arsip dengan banyak map terpisah yang harus dicocokkan satu per satu, sedangkan Elasticsearch seperti satu kartu lengkap per booking ditambah katalog indeks yang membuat pencarian dan penghitungan sangat cepat.

Lapisan penyimpanan secara keseluruhan (untuk bagian "rancangan data warehouse" di laporan):

| Lapisan | Tempat | Isi |
|---|---|---|
| Raw | RustFS bucket `raw/` | `hotel_bookings.csv` asli, tidak diubah |
| Clean | RustFS bucket `clean/` | `historical.parquet`, `replay.parquet`, `replay_queue.parquet`, `etl_summary.json` |
| Model | RustFS bucket `models/` | `cancel_model.joblib` (Pipeline scikit-learn), `model_metadata.json` (metrik, ambang, feature importance) |
| Serving | Elasticsearch alias `hotel-bookings` → index `hotel-bookings-<waktu>` | Data yang di-query dashboard |

Mapping index (tipe tiap field) dibuat eksplisit sebelum load di `etl/es_mapping.json`, dengan `"dynamic": "strict"`: field yang tidak terdaftar di mapping ditolak. Jangan mengandalkan dynamic mapping, karena Elasticsearch bisa salah menebak tipe, misalnya `agent` jadi angka atau tanggal jadi teks.

**Index, template, dan alias.** Settings dan mapping didaftarkan sebagai **index template** `hotel-bookings-template` (berlaku untuk nama `hotel-bookings-*`), jadi setiap index baru otomatis memakai skema yang sama. Data disimpan di index berversi, misalnya `hotel-bookings-20261208-182210`, dan semua program (dashboard, consumer, outcomes) hanya memakai **alias** `hotel-bookings` (dengan `is_write_index`). Saat ETL diulang, index baru diisi dulu, dokumen stream dari index lama disalin dengan `_reindex`, lalu alias dipindah dalam satu request `_aliases` yang atomik. Booking stream yang masuk ke index lama selama proses itu disalin dengan `_reindex` kedua (`op_type: create`, hanya yang belum ada), baru index lama dihapus. Index sisa dari ETL yang terputus di tengah jalan dihapus otomatis saat ETL berikutnya. Analoginya seperti papan nama toko yang dipindah ke gedung baru setelah gedung itu siap: pelanggan tidak pernah masuk ke gedung kosong. Mapping juga menyimpan `_meta` (tanggal cut-off, versi ETL, nama file sumber) yang dibaca dashboard untuk catatan data parsial.

| Field | Tipe | Keterangan |
|---|---|---|
| `booking_id` | keyword | ID buatan sendiri dari nomor baris CSV (`RH-000123` Resort Hotel, `CH-064910` City Hotel), juga dipakai sebagai `_id` dokumen |
| `hotel`, `country`, `market_segment`, `distribution_channel`, `customer_type`, `deposit_type`, `meal`, `reserved_room_type`, `assigned_room_type`, `agent`, `company`, `reservation_status` | keyword | Kategori untuk filter dan agregasi |
| `is_canceled`, `is_repeated_guest` | boolean | Ya/tidak |
| `lead_time`, `arrival_year`, `arrival_month`, `arrival_week`, `stays_in_weekend_nights`, `stays_in_week_nights`, `total_nights`, `adults`, `children`, `babies`, `total_guests`, `previous_cancellations`, `previous_bookings_not_canceled`, `booking_changes`, `days_in_waiting_list`, `required_car_parking_spaces`, `total_of_special_requests` | integer | Angka bulat |
| `adr`, `est_revenue`, `risk_score`, `revenue_at_risk` | float | Angka desimal |
| `arrival_date`, `booking_date`, `reservation_status_date` | date (`yyyy-MM-dd`) | Tanggal |
| `ingested_at` | date | Waktu booking stream masuk ke sistem (UTC) |
| `outcome_recorded_at` | date | Waktu hasil akhir booking stream dicatat oleh service `outcomes` |
| `source` | keyword | `historical` atau `stream` |
| `risk_level` | keyword | `Rendah`, `Sedang`, atau `Tinggi` |
| `model_version` | keyword | Versi model yang memberi skor |

`keyword` artinya nilai disimpan utuh (cocok untuk filter dan agregasi, mis. "Online TA"), sedangkan `text` dipecah per kata untuk pencarian bebas. Data ini hampir seluruhnya kategori, jadi dominan `keyword`.

Dokumen **historis** punya hasil akhir booking (`is_canceled`, `reservation_status`, `est_revenue`) tetapi tidak punya skor. Dokumen **stream** sebaliknya: hasil akhirnya belum diketahui saat booking masuk, jadi tidak ada `is_canceled`, tetapi ada skor risiko. Belakangan service `outcomes` menambahkan hasil akhirnya ke dokumen yang sama. Contoh satu dokumen stream yang baru masuk, diambil dari Elasticsearch (dipersingkat):

```json
{
  "booking_id": "CH-064910",
  "source": "stream",
  "hotel": "City Hotel",
  "country": "FRA",
  "market_segment": "Online TA",
  "deposit_type": "No Deposit",
  "lead_time": 13,
  "booking_date": "2017-03-07",
  "arrival_date": "2017-03-20",
  "total_nights": 4,
  "total_guests": 2,
  "adr": 108.8,
  "risk_score": 0.2028,
  "risk_level": "Rendah",
  "revenue_at_risk": 88.27,
  "model_version": "20261208-182313",
  "ingested_at": "2026-12-08T18:24:29Z"
}
```

Pengaturan index: `number_of_shards: 1`, `number_of_replicas: 0` (karena hanya satu node, replica 0 supaya status cluster tetap green), dan `refresh_interval` 1 detik. Artinya dokumen baru dari stream bisa dicari sekitar 1 detik setelah masuk (near real-time).

| Kebutuhan dashboard | Fitur Elasticsearch |
|---|---|
| KPI: total booking, cancellation rate, rata-rata ADR, revenue, room nights | `bool` + `filter`, agregasi `filter`, `avg`, `sum` |
| Cancellation rate per kelompok | Pipeline aggregation `bucket_script` (batal ÷ booking berstatus diketahui) di dalam tiap bucket |
| Tren bulanan booking vs batal | `date_histogram` per bulan + sub-agregasi |
| Pola musim (bulan dalam setahun) | Agregasi `terms` pada `arrival_month` |
| Distribusi per segmen, channel, negara, jenis deposit | Agregasi `terms`; median dan kuartil ADR dengan `percentiles` |
| Jumlah negara asal | `cardinality` |
| Cancellation rate per rentang lead time | Agregasi `range` |
| Ciri khas booking stream berisiko tinggi | `significant_terms` (dibandingkan dengan semua booking stream) |
| Drill-down ke detail booking | `bool` query dengan `term` + `range`, paging dengan `from` / `size` |
| Cari booking | GET by `_id`, `prefix` pada `booking_id`, filter pada field lain |
| Download CSV tanpa batas 10.000 | Point in time (PIT) + `search_after` |
| Live Monitor | `range ingested_at >= now-5m`, `date_histogram` per menit (30 menit terakhir, `extended_bounds`), `terms risk_level`, urut `ingested_at` terbaru |
| Hasil akhir booking stream | `_update` parsial dalam bulk + `if_seq_no` / `if_primary_term` |
| Muat ulang data tanpa downtime | Index template, `_reindex`, `_aliases` (atomik), `_meta` |
| Reset stream | `_delete_by_query` pada `source: stream` |

Di sisi Kafka, pesan rusak dikirim ke topic dead letter `new-bookings-dlq` supaya bisa diperiksa tanpa menghentikan consumer.

Cancellation rate dihitung sebagai booking batal dibagi booking yang statusnya diketahui (dokumen yang punya `is_canceled`), jadi dokumen stream yang belum punya hasil akhir tidak membuat angkanya turun. Setiap grafik di dashboard punya bagian **Query Elasticsearch** yang menampilkan query DSL-nya, untuk dijelaskan saat demo.

Alasan memilih Elasticsearch dibanding RDBMS (ditulis di laporan):

- **Agregasi cepat untuk dashboard.** Field disimpan juga dalam struktur kolom (doc values) yang dioptimalkan untuk menghitung jumlah, rata-rata, dan pengelompokan.
- **Near real-time.** Booking baru dari stream langsung bisa di-query sekitar 1 detik kemudian.
- **Skema fleksibel tapi terkontrol.** Menambah field baru seperti `risk_score` tidak perlu `ALTER TABLE`, dan `dynamic: strict` mencegah field asal masuk.
- **Pemeliharaan tanpa downtime.** Index template + alias membuat data bisa dimuat ulang ke index baru lalu dipindah sekaligus, dan partial update dengan `if_seq_no` mencegah dua penulis saling menimpa tanpa perlu lock.
- **Bisa diskalakan horizontal** lewat shard dan replica. Demo cukup satu node, tapi konsepnya dijelaskan.
- **Kekurangannya** (sebutkan juga supaya jujur): tidak cocok untuk transaksi ACID dan join kompleks. Ini tidak masalah karena aplikasi ini fokus membaca dan menganalisis, dan datanya sudah denormalisasi.

## Model prediksi pembatalan

Model klasifikasi sederhana memprediksi `is_canceled` dan menghasilkan peluang batal dari 0 sampai 1, yang disimpan sebagai `risk_score`. Fokus mata kuliah ini database, jadi model cukup jadi pelengkap yang membuat jalur streaming punya fungsi bisnis. Tidak perlu mengejar akurasi setinggi mungkin.

**Fitur yang dipakai:** `hotel`, `lead_time`, bulan dan minggu kedatangan, `total_nights`, `adults`, `children`, `babies`, `meal`, `country` (`OneHotEncoder` dengan `min_frequency=30`: negara yang muncul kurang dari 30 kali digabung jadi satu kategori "jarang"), `market_segment`, `distribution_channel`, `is_repeated_guest`, `previous_cancellations`, `previous_bookings_not_canceled`, `reserved_room_type`, `deposit_type`, `customer_type`, `adr`, `days_in_waiting_list`, `total_of_special_requests`.

**Kolom yang dibuang karena data leakage** (daftarnya di `LEAKAGE_COLUMNS`, `ml/features.py`): `is_canceled` (label), `reservation_status`, `reservation_status_date`, `assigned_room_type`, `booking_changes`, dan `required_car_parking_spaces`. Semuanya baru diketahui atau bisa berubah setelah booking dibuat. Data leakage itu seperti mengerjakan ujian sambil melihat kunci jawaban: nilainya tinggi, tapi tidak berguna di dunia nyata. `required_car_parking_spaces` contoh yang tidak kelihatan: parkir dicatat saat tamu datang, jadi dari 7.416 booking yang punya parkir, tidak ada satu pun yang batal. Model yang memakainya "tahu" tamu itu pasti datang.

**Cara membangun model:**

1. Mulai dari Logistic Regression sebagai baseline karena mudah dijelaskan.
2. Coba Random Forest, yang biasanya lebih akurat dan bisa menampilkan feature importance (fitur mana yang paling berpengaruh).
3. Bungkus preprocessing dan model dalam satu `Pipeline` scikit-learn (`ColumnTransformer` berisi `OneHotEncoder` untuk kategori dan `StandardScaler` untuk angka), lalu simpan dengan `joblib`. Consumer cukup memuat satu file ini.
4. Bagi data berdasarkan waktu, bukan acak, dan **as-of**: model hanya boleh belajar dari booking yang hasilnya sudah diketahui pada saat itu. Pada tanggal cut-off (7 Mar 2017), booking yang tamunya belum selesai menginap belum punya hasil akhir, jadi pool latih hanya berisi booking historis yang tanggal pulangnya (kedatangan + malam) sebelum cut-off: 86.975 dari 107.138. Pool diurutkan menurut `booking_date`; 20% terbaru (mulai 23 Agu 2016, 17.395 booking) jadi data validasi untuk memilih model dan mengecek ambang risk level. Data latih adalah 80% sisanya yang tanggal pulangnya sebelum awal validasi (56.759 booking). Model terpilih dilatih ulang dengan seluruh pool, lalu diuji pada data replay, yaitu persis booking yang dikirim lewat stream (12.070).
5. Laporkan precision, recall, F1, ROC-AUC, precision@10%, dan confusion matrix di laporan. Semuanya tersimpan di `model_metadata.json` dan tampil di halaman Info Model.

Precision menjawab "dari booking yang ditandai berisiko, berapa persen yang benar-benar batal". Recall menjawab "dari semua booking yang benar-benar batal, berapa persen yang berhasil ditandai".

| `risk_level` | `risk_score` | Saran tindakan untuk staf |
|---|---|---|
| Rendah | di bawah 0,4 | Tidak perlu tindakan |
| Sedang | 0,4 sampai di bawah 0,7 | Kirim email konfirmasi atau pengingat |
| Tinggi | 0,7 ke atas | Hubungi tamu, tawarkan deposit atau reschedule, pertimbangkan overbooking terukur |

Batas 0,4 dan 0,7 dicek pada data validasi: makin tinggi level, makin tinggi persentase yang benar-benar batal. Bisa diubah lewat `RISK_MEDIUM` dan `RISK_HIGH` di `.env`: training menyimpan ambang itu di metadata model, dan consumer memakai nilai `.env` kalau diisi (kalau kosong, memakai ambang dari metadata model). Setelah mengubahnya, jalankan `docker compose up -d consumer`.

**Hasil (model `20261208-182313`, 9 Des 2026):**

| | Logistic Regression | Random Forest (terpilih) |
|---|---|---|
| ROC-AUC validasi | 0,776 | 0,790 |
| Precision / recall validasi (ambang 0,23) | | 58% / 54% |
| ROC-AUC data replay | | 0,795 |
| Precision / recall / F1 replay (ambang 0,23) | | 51% / 71% / 0,59 |
| Precision@10% validasi / replay | | 78% / 66% |

| Risk level | Validasi: porsi booking | Validasi: benar-benar batal | Replay: porsi booking | Replay: benar-benar batal |
|---|---|---|---|---|
| Rendah | 88% | 21% | 82% | 21,5% |
| Sedang | 7% | 60% | 16% | 58,5% |
| Tinggi | 4% | 99,6% | 2% | 87% |

Fitur paling berpengaruh (feature importance Random Forest): `deposit_type` 25%, `country` 15%, `lead_time` 11%, `market_segment` 8%, `previous_cancellations` 8%, `total_of_special_requests` 7%.

Cara membaca hasil ini di laporan:

- Model sebelumnya (8 Des) mendapat ROC-AUC 0,895 di validasi dan 0,829 di replay, tetapi angka itu terlalu bagus karena dua kebocoran: kolom parkir, dan data latih yang memuat booking yang hasilnya belum bisa diketahui pada tanggal itu. Angka sekarang lebih rendah tapi jujur, dan validasi (0,790) kini sejalan dengan replay (0,795).
- Ambang evaluasi 0,23 dipakai karena hanya sekitar 29% booking batal dan pembatalan yang lolos lebih merugikan daripada telepon konfirmasi yang tidak perlu (recall diutamakan); pada ambang 0,5 recall replay hanya 29%. Pada ambang 0,23 model menangkap 71% booking yang batal, dengan precision 51%. Model sengaja dipakai untuk **mengurutkan prioritas**: dari 10% booking dengan skor tertinggi, 66% benar-benar batal, dua kali lipat cancellation rate rata-rata replay (28,7%). Booking Tinggi hampir pasti batal; booking Sedang perlu dicek.
- Halaman Info Model juga menampilkan evaluasi langsung: booking stream yang hasil akhirnya sudah dicatat service `outcomes`, dikelompokkan per risk level.

## Halaman aplikasi

Aplikasinya Streamlit dengan 8 halaman dalam 4 grup (gabungan halaman di brief dan di deck). Semua halaman meng-query Elasticsearch langsung dengan library `elasticsearch` untuk Python. Tabel ini juga jadi dasar bagian "deskripsi setiap halaman" di laporan.

Filter global di sidebar: tipe hotel, rentang tanggal kedatangan, market segment, dan sumber data (historis/stream). Keempatnya berlaku di halaman Ringkasan sampai Cari Booking (kecuali kotak status pipeline di Ringkasan, yang selalu menghitung seluruh index). Live Monitor hanya memakai tipe hotel dan segmen, karena isinya memang booking stream terbaru. Info Model tidak memakai filter.

Halaman 1 sampai 5 menampilkan catatan **data parsial** untuk kedatangan mulai 7 Mar 2017 (lihat Keterbatasan di bagian Dataset), dan grafik tren bulanan mengarsir bulan-bulan itu.

| Grup | Halaman | Isi | Interaksi dan drill-down |
|---|---|---|---|
| Ringkasan | 1. Ringkasan | Kartu KPI: total booking, cancellation rate, rata-rata ADR, estimasi revenue, room nights; grafik tren kecil; tabel per tipe hotel; status pipeline | Filter global |
| Ringkasan | 2. Tren & Musim | Booking vs batal per bulan, ADR per bulan (musim harga), room nights per bulan, pola musiman per bulan dalam setahun | Klik bar satu bulan untuk melihat daftar booking bulan itu, lalu klik satu booking untuk detailnya |
| Analisis | 3. Segmen Pasar | Volume, cancellation rate, rata-rata dan median ADR (kuartil 25 sampai 75%), revenue, dan porsi revenue per market segment / distribution channel / tipe customer / paket makan | Klik satu segmen untuk melihat bookingnya |
| Analisis | 4. Analisis Pembatalan | Cancellation rate per rentang lead time, jenis deposit, market segment, distribution channel, tipe customer, tamu baru vs berulang, riwayat batal | Klik satu kategori untuk melihat booking di kategori itu |
| Analisis | 5. Asal Tamu | Jumlah negara asal, peta dunia (choropleth, skala log) jumlah booking dan cancellation rate per negara, top 10 negara | Klik negara di peta, di grafik top 10, atau pilih di kotak untuk melihat tren dan daftar booking negara itu |
| Operasional | 6. Live Monitor | Feed booking terbaru dari stream yang refresh tiap 5 detik, jumlah booking masuk, sebaran risk level, booking masuk per menit (30 menit terakhir), revenue berisiko, status akhir kalau sudah tercatat, booking berisiko tinggi ditandai merah | Klik booking untuk melihat detail, skor, dan saran tindakan (refresh dijeda selama detail dibuka, lanjut lagi saat detail ditutup) |
| Operasional | 7. Cari Booking | Pencarian `booking_id` (persis atau awalan, mis. `CH-0401`), filter risk level / status / negara / deposit, paging, tombol download CSV semua hasil (PIT + `search_after`) | Klik baris untuk detail lengkap, termasuk prediksi vs hasil akhir dan dokumen JSON-nya |
| Model | 8. Info Model | Perbandingan model, cara data dibagi (as-of), metrik validasi dan replay, confusion matrix, feature importance, sebaran risk level, evaluasi langsung booking stream yang sudah punya hasil akhir, ciri khas booking berisiko tinggi (`significant_terms`) | Tidak ada |

Catatan teknis untuk yang membangun dashboard:

- Navigasi dan filter global ada di `app/Home.py` (`st.navigation`), jadi filter tetap tersimpan saat pindah halaman.
- Drill-down dibuat dengan `st.plotly_chart(..., on_select=callback)` dan `st.dataframe(..., on_select=callback)`. Callback menyimpan bar, negara, atau baris yang diklik di `st.session_state`, lalu nilainya dipakai sebagai filter query Elasticsearch berikutnya. Callback hanya jalan kalau pengguna benar-benar mengklik, jadi pilihan tidak hilang saat chart digambar ulang dengan angka baru dari stream. Tombol "Tutup pilihan" menutup drill-down, dan pindah halaman selalu mulai tanpa pilihan.
- Bagian Live Monitor dibungkus `st.fragment(run_every="5s")`, jadi hanya bagian itu yang refresh tiap 5 detik, bukan seluruh halaman.
- Hasil query di-cache 60 detik dengan `@st.cache_data(ttl=60)` supaya dashboard tidak lambat. Bagian yang harus selalu baru (Live Monitor, status pipeline, evaluasi langsung di Info Model) tidak di-cache.
- Halaman ada di `app/views/`, bukan `app/pages/`, supaya tidak tertukar dengan folder `pages/` bawaan Streamlit (menu otomatis); navigasi di sini diatur sendiri lewat `st.navigation`.
- Query DSL yang dipakai beberapa halaman dikumpulkan di `app/lib/queries.py`; query khusus satu halaman (mis. `cardinality`, `prefix`, PIT, `significant_terms`) ada di file halamannya.
- Kode negara `CN` dan `TMP` di dataset bukan ISO alpha-3, jadi diubah jadi `CHN` dan `TLS` saat ETL supaya muncul di peta.

## Struktur repository dan layanan Docker

Seluruh sistem jalan dengan satu perintah `docker compose up --build`; dataset sudah ikut di repo (`data/hotel_bookings.csv`). Ini penting karena source code wajib bisa dijalankan oleh penilai. Sudah diuji di laptop Yahya (8 sampai 9 Des 2026); uji di laptop bersih belum. Repo: [github.com/YatzuuValz/hotel-booking-analytics](https://github.com/YatzuuValz/hotel-booking-analytics).

```
hotel-booking-analytics/
├── docker-compose.yml
├── Dockerfile                # satu image Python untuk etl, producer, consumer, outcomes, app
├── requirements.txt
├── .env.example              # versi image, kecepatan stream, ambang risk level, FORCE_*
├── README.md                 # cara menjalankan, rancangan database, halaman
├── DEMO.md                   # naskah video demo dan demo langsung
├── data/
│   └── hotel_bookings.csv    # ikut di-commit (sumber: Kaggle, CC BY 4.0)
├── common/
│   ├── config.py             # semua pengaturan dari environment variable
│   ├── es.py                 # client Elasticsearch, baca mapping
│   └── storage.py            # helper S3 (boto3)
├── etl/
│   ├── transform.py          # cleaning + kolom turunan (dipakai ETL dan consumer)
│   ├── run_etl.py            # raw -> clean -> index baru -> pindah alias
│   └── es_mapping.json       # settings + mapping eksplisit (jadi index template)
├── ml/
│   ├── features.py           # daftar fitur model, kolom leakage, risk level
│   └── train_model.py        # latih model (as-of), simpan ke bucket models/
├── streaming/
│   ├── kafka_utils.py        # tunggu broker siap, buat topic
│   ├── producer.py           # replay booking ke Kafka
│   ├── consumer.py           # Kafka -> transform -> model -> Elasticsearch (+ DLQ)
│   ├── outcome_updater.py    # partial update hasil akhir booking stream
│   ├── reset_stream.py       # hapus dokumen stream untuk replay ulang
│   └── demo.py               # bantuan demo: info alias, uji mapping strict, pesan rusak ke DLQ
└── app/
    ├── Home.py               # navigasi + filter global
    ├── lib/                  # data.py, filters.py, queries.py, ui.py
    ├── static/               # world_110m.json: garis peta dunia, supaya peta jalan offline
    └── views/
        ├── 1_Ringkasan.py
        ├── 2_Tren_dan_Musim.py
        ├── 3_Segmen_Pasar.py
        ├── 4_Analisis_Pembatalan.py
        ├── 5_Asal_Tamu.py
        ├── 6_Live_Monitor.py
        ├── 7_Cari_Booking.py
        └── 8_Info_Model.py
```

| Service | Image | Fungsi | Catatan |
|---|---|---|---|
| `elasticsearch` | `docker.elastic.co/elasticsearch/elasticsearch:8.15.3` (resmi Elastic) | Database utama | `discovery.type=single-node`, `xpack.security.enabled=false` (khusus development), `ES_JAVA_OPTS=-Xms1g -Xmx1g`, port 9200 |
| `kibana` (opsional) | `docker.elastic.co/kibana/kibana:8.15.3` | Mengecek data dan mencoba query | Hanya jalan dengan `docker compose --profile kibana up`, port 5601 |
| `kafka` | `apache/kafka:3.8.0` (resmi) | Broker streaming | Mode KRaft, tidak perlu ZooKeeper; dari laptop lewat port 29092 |
| `storage` | `rustfs/rustfs:1.0.7` | Staging data (S3) | Pengganti MinIO; API S3 di port 9000, console di port 9001, login `rustfsadmin` / `rustfsadmin` |
| `etl` | Membangun `hotel-booking-analytics-python` dari `Dockerfile` | Menjalankan `run_etl.py` lalu `train_model.py` sekali | Tunggu Elasticsearch sehat (`depends_on` + healthcheck); tidak di-restart |
| `producer` | `hotel-booking-analytics-python` | Mengirim booking ke Kafka | Mulai setelah `etl` selesai; restart hanya kalau gagal |
| `consumer` | `hotel-booking-analytics-python` | Kafka ke model ke Elasticsearch | Mulai setelah `etl` selesai |
| `outcomes` | `hotel-booking-analytics-python` | Mencatat hasil akhir booking stream (partial update) | Mulai setelah `etl` selesai |
| `app` | `hotel-booking-analytics-python` | Dashboard Streamlit di port 8501 | Melayani `app/static/` (peta offline) |

Service yang harus terus hidup (`elasticsearch`, `kafka`, `storage`, `consumer`, `outcomes`, `app`) memakai `restart: unless-stopped`, jadi kembali sendiri kalau Docker Desktop di-restart atau container mati karena RAM.

Semua service Python memakai **satu image** yang dibangun sekali oleh service `etl`; service lain memakai image itu dengan `pull_policy: never`. Sebelumnya kelima service membangun image yang sama secara paralel, dan di laptop dengan RAM sempit proses itu macet lebih dari 20 menit. Semua port hanya dibuka di `127.0.0.1` (Elasticsearch tanpa password tidak boleh terbuka ke jaringan kampus) dan bisa diganti lewat `.env` (`APP_PORT`, `ES_PORT`, `S3_PORT`, `S3_CONSOLE_PORT`, `KAFKA_PORT`) kalau bentrok dengan aplikasi lain. Heap Kafka dibatasi 512 MB, dan batas disk Elasticsearch (`disk.threshold_enabled=false`) dimatikan supaya disk Docker yang hampir penuh tidak memblokir penulisan.

Hal yang perlu diwaspadai:

- **MinIO tidak bisa dipakai lagi.** MinIO Community Edition berhenti merilis image Docker sejak Oktober 2025, dan per Desember 2026 image-nya sudah tidak bisa di-pull sama sekali (quay.io menolak dengan 401, Docker Hub tidak punya repository-nya). Karena itu dipakai RustFS. Storage lain yang S3-compatible (SeaweedFS, Garage) juga bisa, cukup ganti service `storage`.
- **Kafka.** Banyak tutorial lama memakai image Bitnami. Pakai image resmi `apache/kafka`.
- **RAM.** Elasticsearch, Kafka, dan Streamlit sekaligus butuh kira-kira 4 GB RAM untuk Docker. Laptop 8 GB masih bisa asal aplikasi berat lain ditutup.
- **Internet** hanya perlu untuk build pertama (image sekitar 2 sampai 3 GB, paket Python). Setelah itu semuanya jalan offline, termasuk peta dunia.
- **Demo.** Replay penuh butuh sekitar 5 jam; setelah selesai, Live Monitor sepi. Sebelum merekam, putar ulang stream sesuai `DEMO.md`.
- **Kibana** harus memakai versi yang sama persis dengan Elasticsearch.

## Pembagian tugas dan tahapan

Ada empat peran untuk tiga anggota (Yahya, Fattan, Auriel), jadi satu orang memegang dua peran. Siapa memegang peran apa diputuskan bersama oleh kelompok.

| Peran | Tanggung jawab | Bagian laporan yang ditulis |
|---|---|---|
| A. Data & ETL | EDA, cleaning, `transform.py`, `run_etl.py`, mapping Elasticsearch, bucket storage | Dataset, rancangan database |
| B. Streaming & Model | `train_model.py`, producer, consumer, penentuan risk level | Model, alur streaming |
| C. Dashboard | Semua halaman Streamlit, query agregasi, filter, drill-down | Daftar fitur, deskripsi setiap halaman |
| D. Integrasi & Dokumentasi | `docker-compose.yml`, README, slide, video demo, menyatukan laporan | Pendahuluan, arsitektur, penutup |

Urutan kerja:

**Status 9 Des 2026:** tahap 1 sampai 4 sudah selesai (source code lengkap dan berjalan), repo GitHub sudah ada, dan clone bersih dari GitHub sudah diuji jalan dari nol sebagai project Docker terpisah. Deck sudah diberi slide pembaruan (11 sampai 13), dan naskah demo ada di `hotel-booking-analytics/DEMO.md`. Laporan sudah selesai (`Laporan_Hotel_Booking_Analytics.pdf`, 33 halaman, versi Word ikut disimpan). Slide presentasi akhir juga selesai (`Presentasi_Hotel_Booking_Analytics.pdf`, 18 slide, template deck pengajuan, catatan pembicara berisi alokasi waktu 18 menit). Yang tersisa: uji di laptop anggota lain dan video demo.

1. **Setup.** Buat repo GitHub, jalankan Elasticsearch, Kafka, RustFS (dan Kibana kalau perlu) lewat Docker Compose di laptop semua anggota, lalu download dataset.
2. **EDA dan ETL** (peran A). Bersihkan data, buat kolom turunan, load ke Elasticsearch, cek hasilnya di Kibana.
3. **Kerja paralel.** Setelah data ada di Elasticsearch, peran C mulai membuat halaman historis. Setelah data bersih ada di `clean/`, peran B mulai melatih model lalu membuat producer dan consumer.
4. **Integrasi** (peran D). Sambungkan Live Monitor ke stream, lalu uji `docker compose up --build` dari nol di laptop yang belum pernah menjalankan project.
5. **Dokumentasi.** Satukan laporan, buat slide untuk maksimal 20 menit, rekam video demo.
6. **Cek akhir** dengan checklist di bawah, lalu zip dan kumpulkan.

Checklist pengumpulan:

- [ ] Laporan: pendahuluan berisi masalah yang diselesaikan dan calon user
- [ ] Laporan: rancangan database dan data warehouse (lapisan, mapping, contoh dokumen, alasan memilih Elasticsearch)
- [ ] Laporan: diagram arsitektur pipeline
- [ ] Laporan: daftar fitur
- [ ] Laporan: deskripsi setiap halaman lengkap dengan screenshot
- [ ] Presentasi PDF untuk maksimal 20 menit
- [ ] Source code + README, bisa jalan dengan `docker compose up --build` di laptop bersih
- [ ] Video demo menunjukkan ETL, data di Elasticsearch, streaming live, filter, drill-down, dan pencarian
- [ ] File zip dikumpulkan di SCELE

## Istilah penting

| Istilah | Arti singkat |
|---|---|
| ADR (Average Daily Rate) | Rata-rata harga kamar per malam |
| Aggregation | Perhitungan ringkasan di Elasticsearch, mis. jumlah, rata-rata, atau pengelompokan per kategori |
| Alias | Nama tetap yang menunjuk ke satu index sungguhan; bisa dipindah ke index lain tanpa mengubah program |
| As-of | Melatih model hanya dengan data yang hasilnya sudah diketahui pada tanggal tertentu, supaya tidak "melihat masa depan" |
| Bucket | "Folder" utama tempat menyimpan file di object storage (S3, RustFS, MinIO) |
| Bulk API | Cara mengirim ribuan dokumen ke Elasticsearch dalam satu request |
| Cancellation rate | Persentase booking yang batal dari booking yang statusnya sudah diketahui |
| Consumer | Program yang membaca pesan dari Kafka lalu memprosesnya |
| Data leakage | Model memakai informasi yang seharusnya belum diketahui saat prediksi, sehingga hasilnya terlihat bagus padahal palsu |
| Dead letter queue (DLQ) | Topic khusus untuk pesan yang gagal diproses, supaya bisa diperiksa tanpa menghentikan consumer |
| Denormalisasi | Menyimpan semua data terkait dalam satu dokumen supaya tidak perlu JOIN |
| Docker Compose | Tool untuk menjalankan banyak container sekaligus dari satu file konfigurasi |
| Document | Satu record di Elasticsearch, berbentuk JSON (di sini: satu booking) |
| Drill-down | Masuk dari data ringkasan ke data yang lebih rinci, mis. dari bulan ke daftar booking |
| Elasticsearch | Database NoSQL berbasis dokumen yang unggul untuk pencarian dan agregasi cepat |
| ETL (Extract, Transform, Load) | Ambil data dari sumber, olah dan bersihkan, lalu muat ke database tujuan |
| Index | Kumpulan dokumen sejenis di Elasticsearch, mirip tabel di RDBMS |
| Index template | Settings dan mapping yang otomatis dipakai setiap index baru dengan pola nama tertentu |
| Kafka | Message broker: "antrean" yang menampung data streaming dari producer untuk dibaca consumer |
| KRaft | Mode Kafka yang tidak membutuhkan ZooKeeper, jadi setup lebih sederhana |
| Lead time | Jarak hari dari booking dibuat sampai tanggal kedatangan |
| Mapping | Definisi tipe setiap field dalam index, mirip skema tabel |
| MinIO | Object storage S3-compatible yang direncanakan untuk staging; diganti RustFS karena image-nya tidak tersedia lagi |
| Near real-time | Data baru bisa dicari dalam hitungan detik setelah masuk |
| Optimistic concurrency | Update hanya berhasil kalau dokumen belum diubah orang lain sejak dibaca (dicek lewat `if_seq_no` + `if_primary_term`), tanpa lock |
| Parquet | Format file data berbasis kolom yang ringkas dan cepat dibaca |
| Partial update | Mengubah sebagian field dokumen (`_update` dengan `doc`) tanpa mengirim ulang seluruh dokumen |
| PIT (point in time) + `search_after` | Cara membaca seluruh hasil query halaman demi halaman dari "foto" index yang tetap, tanpa batas 10.000 hasil |
| Producer | Program yang mengirim pesan ke Kafka |
| Replica | Salinan shard sebagai cadangan dan untuk membagi beban baca |
| RustFS | Object storage S3-compatible (open source, ditulis dengan Rust) yang dipakai sebagai staging |
| Room nights | Jumlah malam menginap yang terjual, dipakai sebagai pengganti okupansi |
| Shard | Potongan index yang bisa disebar ke beberapa server |
| Staging | Tempat penyimpanan sementara data mentah dan data bersih sebelum dimuat ke database utama |
| Streamlit | Framework Python untuk membuat aplikasi dashboard web tanpa menulis HTML/JavaScript |
| Topic | "Saluran" bernama di Kafka tempat pesan sejenis dikirim, di sini `new-bookings` |

## Sources

- PDF tugas "Project Basis Data Lanjut, Semester Gasal 2026/2027" dari dosen, dan sheet daftar kelompok project.
- [Antonio, de Almeida & Nunes (2019), Hotel booking demand datasets, Data in Brief](https://repositorio.iscte-iul.pt/bitstream/10071/16929/1/Hotelbookingdemanddatasets.pdf)
- [MinIO in maintenance mode: what it means for the Community Edition (DEV Community)](https://dev.to/alexandrev/minio-in-maintenance-mode-what-it-means-for-the-community-edition-oem-users-and-open-source-3o4j)
- [RAGFlow issue #13840: MinIO berhenti merilis image Docker](https://github.com/infiniflow/ragflow/issues/13840)
- Dataset: [Hotel Booking Demand (Kaggle)](https://www.kaggle.com/datasets/jessemostipak/hotel-booking-demand)

## Log perubahan

Perubahan dari rencana awal (versi PDF 6 Nov 2026). Isi di atas sudah memakai versi terbaru; kolom "Sebelumnya" mencatat rencana lamanya.

| Tanggal | Bagian | Sekarang | Sebelumnya | Alasan |
|---|---|---|---|---|
| 8 Des 2026 | Anggota | Yahya, Fattan, Auriel (3 orang) | 4 orang termasuk Qonita | Qonita keluar dari kelompok |
| 8 Des 2026 | Deck | NPM Yahya 2406415936, format "Nama / NPM" seragam | NPM tertulis 1406415936 | Salah ketik |
| 8 Des 2026 | Staging | RustFS 1.0.7 (`rustfs/rustfs:1.0.7`) | MinIO dengan tag lama yang di-pin | Image MinIO tidak bisa di-pull lagi (quay.io 401, Docker Hub tidak ada) |
| 8 Des 2026 | Halaman | 8 halaman dalam 4 grup | Brief: 6 + 1 opsional; deck: 6 halaman | Digabung: Segmen Pasar dari deck, Asal Tamu dan Cari Booking dari brief, Info Model jadi dibuat |
| 8 Des 2026 | Pembagian data | Tetap menurut `booking_date`, cut-off 7 Mar 2017 | Deck menulis "menurut tanggal kedatangan" | Stream harus memutar booking sesuai urutan dibuat; slide 4 deck perlu diperbaiki |
| 8 Des 2026 | Dokumen stream | Tanpa `is_canceled`, `reservation_status`, `assigned_room_type`, `booking_changes`; ada `revenue_at_risk` dan `model_version` | Contoh di brief memuat `is_canceled` pada dokumen stream | Hasil akhir belum diketahui saat booking masuk (sesuai deck) |
| 8 Des 2026 | Mapping | `dynamic: strict`; field tambahan `arrival_year`, `arrival_month`, `arrival_week` | Mapping eksplisit tanpa strict | Skema lebih terkontrol; `arrival_month` untuk pola musim |
| 8 Des 2026 | Evaluasi model | Latih 80% / validasi 20% historis, uji pada data replay; tambah precision@10% | Latih/uji menurut waktu | Ambang risk level dicek pada data validasi (sesuai deck); precision@k dari deck |
| 8 Des 2026 | Docker | Satu `Dockerfile` untuk semua service Python; Kibana jadi profile opsional | Build terpisah per folder | Model dilatih dan dimuat dengan versi library yang sama |
| 8 Des 2026 | Airflow | Tidak dipakai | Opsional | Berat di laptop; service `etl` cukup |
| 9 Des 2026 | Model | `required_car_parking_spaces` dibuang; training as-of (hanya booking yang sudah selesai sebelum cut-off); ROC-AUC validasi 0,790, replay 0,795 | Parkir dipakai sebagai fitur; latih 80% / validasi 20% semua data historis; ROC-AUC 0,895 / 0,829 | Review menemukan kebocoran: tidak ada booking berparkir yang batal, dan sebagian label belum diketahui pada tanggal cut-off |
| 9 Des 2026 | Database | Index template + index berversi di belakang alias `hotel-bookings`, `_reindex` dokumen stream, pindah alias atomik, `_meta` | Satu index `hotel-bookings`, dihapus dan dibuat ulang saat `FORCE_RELOAD` | Muat ulang tanpa downtime dan tanpa kehilangan data stream |
| 9 Des 2026 | Streaming | Service `outcomes`: hasil akhir booking stream lewat partial update + `if_seq_no`; script `reset_stream.py` (`_delete_by_query`) | Dokumen stream tidak pernah punya hasil akhir | Prediksi bisa dibandingkan dengan kenyataan; fitur NoSQL tambahan |
| 9 Des 2026 | Streaming | Pesan rusak ke topic `new-bookings-dlq`; tulis ke ES diulang; consumer memuat model baru sendiri; `RISK_*` di `.env` dipakai consumer | Pesan rusak menghentikan consumer; model hanya dimuat saat start | Demo tidak gampang mati |
| 9 Des 2026 | Docker | 8 service (tambah `outcomes`), `restart: unless-stopped` untuk service yang harus hidup | 7 service tanpa restart policy | Stack kembali sendiri setelah Docker Desktop di-restart |
| 9 Des 2026 | Dashboard | Folder `app/views/`; catatan dan arsiran data parsial 2017; `bucket_script`, `percentiles`, `cardinality`, `significant_terms`; download CSV lewat PIT + `search_after`; evaluasi langsung di Info Model | `app/pages/`; download CSV maksimal 10.000 baris | Data 2017 terlihat lebih batal dari kenyataan; menambah fitur Elasticsearch yang bisa didemokan |
| 9 Des 2026 | Booking ID | Contoh `RH-000123`, `CH-064910`; City Hotel mulai `CH-040061` | Contoh `CH-000001`, `CH-000123` | ID diambil dari nomor baris CSV global, dan CSV dimulai dengan Resort Hotel |
| 9 Des 2026 | Deck | Slide 4 sampai 10 belum disesuaikan | | Slide 4: MinIO, "tanggal kedatangan". Slide 5: `B-000123`, `room_nights`, "tinggi" huruf kecil. Slide 6: hanya LR dengan 4 fitur. Slide 7 sampai 10: 6 halaman, "Tren Bulanan", halaman "Detail Booking", MinIO |
| 9 Des 2026 | Deck | Ditambah slide 11 sampai 13 "Pembaruan": tabel perubahan + alasan, perbaikan model, fitur baru; slide 1 sampai 10 tetap | 10 slide versi pengajuan | Perubahan dijelaskan terbuka tanpa menghapus rancangan yang diajukan; |
| 9 Des 2026 | Docker | Satu image Python dibangun sekali oleh `etl` (`pull_policy: never` di service lain); port hanya di `127.0.0.1` dan bisa diganti lewat `.env`; heap Kafka 512 MB; batas disk ES dimatikan | Lima service membangun image sendiri-sendiri; port terbuka ke semua jaringan | Uji clone bersih: build paralel macet lebih dari 20 menit; Elasticsearch tanpa password tidak boleh terbuka ke Wi-Fi kampus |
| 9 Des 2026 | Dashboard | Klik di chart, tabel booking, dan Live Monitor disimpan lewat callback `on_select`; tombol "Tutup pilihan"; peta dunia dari `app/static/` (offline); hasil kosong metadata model tidak di-cache | Pilihan dibaca dari widget | Saat stream berjalan, klik baris Live Monitor tidak berfungsi dan drill-down hilang setelah cache 60 detik (terbukti saat uji); peta kosong tanpa internet; Info Model kosong 5 menit di run pertama |
| 9 Des 2026 | Streaming | Pesan tanpa `booking_id` atau ditolak ES (4xx) ke DLQ; ulang hanya untuk koneksi, 429, 5xx; model ditulis sebelum metadata; outcomes mencatat sisa hasil akhir setelah replay selesai; reset stream dengan producer dihentikan dulu; `streaming/demo.py` | Pesan seperti itu membuat consumer crash berulang; 225 booking tidak pernah punya hasil akhir | Review kode kedua (subagent) dan uji langsung |
| 9 Des 2026 | ETL | `_reindex` kedua (`op_type: create`) setelah alias dipindah; index sisa dihapus otomatis | Booking yang masuk selama `FORCE_RELOAD` bisa hilang | Tidak ada data stream yang hilang saat muat ulang |
| 9 Des 2026 | Dokumen | `hotel-booking-analytics/DEMO.md`: persiapan, urutan demo 13 langkah, demo langsung 6 menit, troubleshooting | Tidak ada naskah demo | Video demo dan demo presentasi |
| 9 Des 2026 | Dokumen | Laporan PDF dan Word: pendahuluan, arsitektur, rancangan database, daftar fitur, deskripsi 8 halaman dengan screenshot | Belum ada laporan | Deliverable wajib (isi sesuai ketentuan soal) |
| 10 Des 2026 | Dokumen | Slide presentasi akhir (PPTX + PDF) dengan template deck pengajuan, screenshot dashboard, dan catatan pembicara | Hanya ada deck pengajuan | Deliverable wajib: presentasi maksimal 20 menit |
| 13 Des 2026 | Dokumen | Review ulang dengan 4 pemeriksa (kepatuhan soal, akurasi angka, link, proofreading). Laporan: sitasi untuk semua pustaka, Daftar Pustaka urut abjad dengan link, logo UI di sampul, subbab skala data, ambang risk level, beberapa angka diberi keterangan "data historis". Slide: catatan pembicara diperbaiki (sebelumnya rusak), slide Referensi, 4 grup halaman, link bisa diklik. DEMO.md: video 16 langkah yang mencakup semua fitur Tabel 4.1, demo langsung 5 menit | Ada catatan rusak, klaim berlebihan, dan beberapa angka tidak presisi | Persiapan pengumpulan |
| 14 Des 2026 | Dokumen | Deck presentasi akhir dibuat ulang: 17 slide berfokus pada hasil (ringkasan hasil, empat temuan data dengan grafik native, waktu agregasi, hasil model per risk level, streaming), memakai template UI yang sama dengan deck pengajuan, sekitar 11 menit dengan demo 2,5 menit; DEMO.md bagian 4 disesuaikan. Review 4 pemeriksa: pembulatan ganda diperbaiki (mis. lead time 0–7 hari 9%, No Deposit 28%), 169 kode negara historis (bukan 177), alt text tanpa path lokal, sitasi di slide. Angka laporan disamakan dengan deck (Groups 62%, Portugal 59%, lead time 0 sampai 7 hari 9%) | Deck 18 slide dengan template deck pengajuan, sekitar 18 menit | Deck lama terasa mengulang deck pengajuan dan hampir tidak menampilkan temuan analitik |
| 14 Des 2026 | Model | Ambang evaluasi precision/recall/F1/confusion matrix diganti dari 0,5 ke 0,3 (`DECISION_THRESHOLD`). Model dan risk score tidak berubah; metrik di `model_metadata.json` dihitung ulang dari model yang sama (hasil 0,5 direproduksi persis). Replay: precision 60%, recall 50%, F1 0,54, akurasi 76% | Ambang 0,5, recall 29% | Ambang 0,5 tidak cocok untuk data dengan sekitar 29% booking batal |
| 14 Des 2026 | Model | Ambang evaluasi diturunkan lagi dari 0,3 ke 0,23 supaya recall sekitar 70%. Metrik di `model_metadata.json` dihitung ulang dari model yang sama (hasil 0,3 direproduksi persis). Replay: precision 51%, recall 71%, F1 0,59, akurasi 72%; validasi: precision 58%, recall 54%. Eksperimen pembanding (XGBoost, CatBoost, LightGBM, HistGradientBoosting) tidak lebih baik di validasi; terbaik di replay hanya +0,006 ROC-AUC, jadi Random Forest dipertahankan | Ambang 0,3, recall 50% | Kelompok mengutamakan recall: lebih baik telepon yang tidak perlu daripada pembatalan yang lolos |
