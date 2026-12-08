"""Halaman 2 - Tren & Musim: booking vs batal, ADR dan room nights per bulan."""
import plotly.graph_objects as go
import streamlit as st

from lib import queries
from lib.data import cutoff_date, search
from lib.filters import current, query
from lib.ui import COLORS, LEGEND, MONTH_NAMES, bar_chart, booking_list, fmt_eur, partial_note, show_query

st.title("Tren & Musim")
st.caption("Klik satu bulan pada grafik pertama untuk melihat daftar booking bulan itu, lalu klik satu booking.")

f = current()
partial_note(f)
body = queries.monthly(query(f))
df = queries.buckets_frame(search(body)["aggregations"]["per_month"]["buckets"])
if df.empty:
    st.info("Tidak ada data untuk filter ini.")
    st.stop()

clicked = bar_chart(
    df, [("bookings", "Booking", COLORS["bookings"]), ("canceled", "Batal", COLORS["canceled"])],
    key="trend_month", title="Booking vs batal per bulan kedatangan", y_title="Jumlah booking",
    shade_from=cutoff_date().strftime("%Y-%m") if cutoff_date() else None,
)

c1, c2 = st.columns(2)
with c1:
    fig = go.Figure(go.Scatter(x=df["label"], y=df["avg_adr"], mode="lines+markers", line_color=COLORS["line"]))
    fig.update_layout(title="Rata-rata ADR per bulan (musim harga)", height=300, yaxis_title="EUR",
                      margin=dict(l=10, r=10, t=40, b=10))
    st.plotly_chart(fig, use_container_width=True)
with c2:
    fig = go.Figure(go.Bar(x=df["label"], y=df["room_nights"], marker_color=COLORS["neutral"]))
    fig.update_layout(title="Room nights terjual per bulan", height=300, margin=dict(l=10, r=10, t=40, b=10))
    st.plotly_chart(fig, use_container_width=True)
show_query(body)

st.markdown("#### Pola musiman (semua tahun digabung)")
season_body = queries.seasonality(query(f))
season = queries.buckets_frame(search(season_body)["aggregations"]["per_calendar_month"]["buckets"],
                               label=lambda k: MONTH_NAMES[int(k) - 1])
fig = go.Figure()
fig.add_bar(x=season["label"], y=season["bookings"], name="Booking", marker_color=COLORS["bookings"])
fig.add_scatter(x=season["label"], y=season["avg_adr"], name="ADR (EUR)", yaxis="y2", line_color=COLORS["line"])
fig.update_layout(height=340, margin=dict(l=10, r=10, t=70, b=10), legend=LEGEND,
                  yaxis2=dict(overlaying="y", side="right", title="ADR"))
st.plotly_chart(fig, use_container_width=True)
peak = season.loc[season["avg_adr"].idxmax()]
st.caption(f"ADR tertinggi di bulan {peak['label']} ({fmt_eur(peak['avg_adr'])}).")
show_query(season_body)

if clicked:
    st.divider()
    booking_list(query(f, [queries.month_clause(str(clicked))]), key="trend_list",
                 title=f"Booking dengan kedatangan {clicked}")
