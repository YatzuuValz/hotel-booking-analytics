"""Halaman 4 - Analisis Pembatalan: faktor apa yang membuat booking batal."""
import streamlit as st

from lib import queries
from lib.data import search
from lib.filters import current, query
from lib.ui import COLORS, bar_chart, booking_list, fmt_int, fmt_pct, partial_note, show_query

st.title("Analisis Pembatalan")
st.caption("Cancellation rate menurut berbagai faktor (data historis). Klik satu batang untuk melihat bookingnya.")

f = current()
partial_note(f)
q = query(f)

overall = search({"size": 0, "query": q, "aggs": queries.METRIC_AGGS})
om = queries.metrics(overall["aggregations"], doc_count=0)
c = st.columns(3)
c[0].metric("Cancellation rate keseluruhan", fmt_pct(om["cancel_rate"]))
c[1].metric("Booking batal", fmt_int(om["canceled"]))
c[2].metric("Booking dengan status diketahui", fmt_int(om["labeled"]))

FACTORS = {
    "Lead time": ("lead_time", None),
    "Jenis deposit": ("deposit_type", None),
    "Market segment": ("market_segment", None),
    "Distribution channel": ("distribution_channel", None),
    "Tipe customer": ("customer_type", None),
    "Tamu baru vs berulang": ("is_repeated_guest", {"true": "Tamu berulang", "false": "Tamu baru"}),
    "Riwayat batal sebelumnya": ("previous_cancellations", None),
}
factor = st.selectbox("Faktor", list(FACTORS))
field, names = FACTORS[factor]

if field == "lead_time":
    body = queries.by_lead_time(q)
elif field == "previous_cancellations":
    body = {"size": 0, "query": q, "aggs": {"groups": {"range": {"field": "previous_cancellations", "ranges": [
        {"key": "Belum pernah batal", "to": 1}, {"key": "Pernah batal 1x", "from": 1, "to": 2},
        {"key": "Pernah batal 2x atau lebih", "from": 2}]}, "aggs": queries.BUCKET_METRIC_AGGS}}}
else:
    body = queries.by_terms(q, field)

buckets = search(body)["aggregations"]["groups"]["buckets"]
df = queries.buckets_frame(buckets, label=(lambda k: names.get(str(k).lower(), k)) if names else None)
df = df[df["labeled"] > 0]
if df.empty:
    st.info("Tidak ada booking historis untuk filter ini.")
    st.stop()
if field not in ("lead_time", "previous_cancellations"):
    df = df.sort_values("cancel_rate", ascending=False)

clicked = bar_chart(df, [("cancel_rate", "Cancellation rate", COLORS["canceled"])], key=f"cancel_{field}",
                    title=f"Cancellation rate menurut {factor.lower()}", percent=True)
st.caption(" · ".join(f"{r.label}: {fmt_int(r.bookings)} booking" for r in df.itertuples()))
show_query(body)

if clicked is not None:
    if field == "lead_time":
        clause = queries.lead_time_clause(clicked)
    elif field == "previous_cancellations":
        clause = {"range": {"previous_cancellations": {
            "Belum pernah batal": {"lt": 1}, "Pernah batal 1x": {"gte": 1, "lt": 2},
            "Pernah batal 2x atau lebih": {"gte": 2}}[clicked]}}
    elif field == "is_repeated_guest":
        clause = {"term": {field: str(clicked).lower() in ("true", "1")}}
    else:
        clause = {"term": {field: clicked}}
    st.divider()
    booking_list(query(f, [clause]), key=f"cancel_list_{field}", title=f"Booking: {factor.lower()} = {clicked}")
