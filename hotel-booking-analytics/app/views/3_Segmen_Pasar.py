"""Halaman 3 - Segmen Pasar: perbandingan antarsegmen untuk revenue manager."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from lib import queries
from lib.data import search
from lib.filters import current, query
from lib.ui import COLORS, bar_chart, booking_list, fmt_eur, fmt_int, fmt_pct, partial_note, show_query

DIMENSIONS = {
    "Market segment": "market_segment",
    "Distribution channel": "distribution_channel",
    "Tipe customer": "customer_type",
    "Paket makan": "meal",
}

st.title("Segmen Pasar")
st.caption("Bandingkan volume, pembatalan, harga, dan revenue per segmen. Klik satu batang untuk melihat bookingnya.")

f = current()
partial_note(f)
dim_label = st.radio("Kelompokkan menurut", list(DIMENSIONS), horizontal=True)
field = DIMENSIONS[dim_label]
body = queries.by_terms(query(f), field)
df = queries.buckets_frame(search(body)["aggregations"]["groups"]["buckets"])
if df.empty:
    st.info("Tidak ada data untuk filter ini.")
    st.stop()

c1, c2 = st.columns(2)
with c1:
    clicked = bar_chart(df, [("bookings", "Booking", COLORS["bookings"])], key=f"seg_{field}",
                        title=f"Jumlah booking per {dim_label.lower()}", horizontal=True)
with c2:
    rate = df.dropna(subset=["cancel_rate"]).sort_values("cancel_rate", ascending=False)
    fig = go.Figure(go.Bar(y=rate["label"], x=rate["cancel_rate"], orientation="h", marker_color=COLORS["canceled"]))
    fig.update_layout(title="Cancellation rate", height=360, margin=dict(l=10, r=10, t=40, b=10),
                      xaxis_tickformat=".0%", yaxis=dict(autorange="reversed", type="category"))
    st.plotly_chart(fig, use_container_width=True)

total_revenue = df["revenue"].sum() or 1
table = pd.DataFrame({
    dim_label: df["label"],
    "Booking": df["bookings"].map(fmt_int),
    "Cancel rate": df["cancel_rate"].map(fmt_pct),
    "Rata-rata ADR": df["avg_adr"].map(fmt_eur),
    "ADR median (p25-p75)": [f"{fmt_eur(m)} ({p25:.0f}-{p75:.0f})" for m, p25, p75 in
                             zip(df["adr_p50"], df["adr_p25"], df["adr_p75"])],
    "Estimasi revenue": df["revenue"].map(fmt_eur),
    "Porsi revenue": (df["revenue"] / total_revenue).map(fmt_pct),
    "Room nights": df["room_nights"].map(fmt_int),
})
st.dataframe(table, hide_index=True, use_container_width=True)
st.caption("Cancel rate per kelompok dihitung di Elasticsearch (bucket_script); ADR median dan kuartil dari agregasi percentiles.")
show_query(body)

if clicked:
    st.divider()
    booking_list(query(f, [{"term": {field: clicked}}]), key=f"seg_list_{field}",
                 title=f"Booking dengan {dim_label.lower()} = {clicked}")
