"""Halaman 7 - Cari Booking: cari booking_id, filter tambahan, paging, download CSV."""
import pandas as pd
import streamlit as st

from common import config
from lib.data import get_document, get_es, search
from lib.filters import current, query
from lib.ui import LIST_COLUMNS, booking_detail, booking_list

st.title("Cari Booking")
st.caption("Cari satu booking lewat ID, atau persempit daftar dengan filter. Klik baris untuk detail lengkap.")

f = current()
booking_id = st.text_input("Booking ID", placeholder="contoh: CH-000123 atau sebagian, mis. RH-0401").strip().upper()

c = st.columns(4)
risk = c[0].multiselect("Risk level (stream)", ["Tinggi", "Sedang", "Rendah"], placeholder="Semua")
status = c[1].selectbox("Status pembatalan", ["Semua", "Batal", "Tidak batal", "Belum diketahui (stream)"])
countries = search({"size": 0, "aggs": {"c": {"terms": {"field": "country", "size": 250}}}})
country = c[2].multiselect("Negara", sorted(b["key"] for b in countries["aggregations"]["c"]["buckets"]),
                           placeholder="Semua")
deposit = c[3].multiselect("Jenis deposit", ["No Deposit", "Non Refund", "Refundable"], placeholder="Semua")

extra = []
if booking_id:
    exact = get_document(booking_id)
    if exact:
        st.success(f"Booking {booking_id} ditemukan (GET by _id).")
        booking_detail(exact)
        st.divider()
    extra.append({"prefix": {"booking_id": booking_id}})
if risk:
    extra.append({"terms": {"risk_level": risk}})
if status == "Batal":
    extra.append({"term": {"is_canceled": True}})
elif status == "Tidak batal":
    extra.append({"term": {"is_canceled": False}})
elif status == "Belum diketahui (stream)":
    extra.append({"bool": {"must_not": {"exists": {"field": "is_canceled"}}}})
if country:
    extra.append({"terms": {"country": country}})
if deposit:
    extra.append({"terms": {"deposit_type": deposit}})

q = query(f, extra)
booking_list(q, key="search", title="Hasil pencarian", page_size=25)

st.divider()
st.markdown("#### Download CSV")
st.caption("Maksimal 10.000 baris pertama sesuai filter di atas.")
if st.button("Siapkan file CSV"):
    res = get_es().search(index=config.ES_INDEX, query=q, size=10_000,
                          sort=[{"arrival_date": "desc"}, {"booking_id": "asc"}])
    df = pd.DataFrame([h["_source"] for h in res["hits"]["hits"]])
    if df.empty:
        st.info("Tidak ada data untuk diunduh.")
    else:
        cols = LIST_COLUMNS + [c for c in df.columns if c not in LIST_COLUMNS]
        csv = df[[c for c in cols if c in df.columns]].to_csv(index=False).encode("utf-8")
        st.download_button(f"Download {len(df)} baris", csv, file_name="hotel_bookings_filtered.csv",
                           mime="text/csv", type="primary")
