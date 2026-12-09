"""Halaman 5 - Asal Tamu: peta dunia jumlah booking dan cancellation rate per negara.

The map outline (world_110m.json) is served from app/static, so the map also works offline.
"""
import functools

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from lib import queries
from lib.data import search
from lib.filters import current, query
from lib.ui import (COLORS, LEGEND, bar_chart, booking_list, clear_button, fmt_int, fmt_pct, partial_note,
                    remember_click, show_query, widget_key)

ss = st.session_state
PICK = "country_pick"  # last country clicked on the map or the top-10 bars, or chosen in the box


def map_location(state) -> str | None:
    points = (state or {}).get("selection", {}).get("points", [])
    return points[0].get("location") if points else None


def on_click_country(key: str, extract=None) -> None:
    remember_click(key, PICK, extract)
    ss["country_box"] = "-"  # a click replaces the choice in the box


def on_box() -> None:
    ss[PICK] = None if ss["country_box"] == "-" else ss["country_box"]

st.title("Asal Tamu")
st.caption("Klik negara di peta atau di grafik top 10 (atau pilih di kotak) untuk melihat tren dan daftar bookingnya.")

f = current()
partial_note(f)
body = queries.by_country(query(f))
df = queries.buckets_frame(search(body)["aggregations"]["groups"]["buckets"])
df = df[df["key"] != "Unknown"]
if df.empty:
    st.info("Tidak ada data untuk filter ini.")
    st.stop()

count_body = {"size": 0, "query": {"bool": {"filter": [query(f)], "must_not": [{"term": {"country": "Unknown"}}]}},
              "aggs": {"countries": {"cardinality": {"field": "country"}}}}
n_countries = search(count_body)["aggregations"]["countries"]["value"]
st.metric("Jumlah negara asal", fmt_int(n_countries), help="Agregasi cardinality di Elasticsearch (perkiraan HyperLogLog++)")
metric = st.radio("Warna peta", ["Jumlah booking", "Cancellation rate"], horizontal=True)
col = "bookings" if metric == "Jumlah booking" else "cancel_rate"
map_df = df if col == "bookings" else df[df["labeled"] >= 30]  # rate of tiny countries is noise
if col == "bookings":
    # Portugal alone has ~45% of bookings, so a log scale keeps the other countries visible.
    ticks = [10 ** i for i in range(0, 6) if 10 ** i <= map_df["bookings"].max() * 10]
    trace = go.Choropleth(
        locations=map_df["key"], z=np.log10(map_df["bookings"]), customdata=map_df["bookings"],
        colorscale="Blues", colorbar=dict(title="Booking", tickvals=np.log10(ticks), ticktext=[fmt_int(t) for t in ticks]),
        hovertemplate="%{location}: %{customdata:,} booking<extra></extra>",
    )
else:
    trace = go.Choropleth(
        locations=map_df["key"], z=map_df["cancel_rate"], customdata=map_df["bookings"], colorscale="Reds",
        colorbar=dict(title="Cancel rate", tickformat=".0%"),
        hovertemplate="%{location}: %{z:.1%} dari %{customdata:,} booking<extra></extra>",
    )
trace.update(locationmode="ISO-3", marker_line_color="#555", marker_line_width=0.4)
fig = go.Figure(trace)
fig.update_layout(height=430, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor="rgba(0,0,0,0)",
                  geo=dict(showframe=False, projection_type="natural earth", bgcolor="rgba(0,0,0,0)",
                           showland=True, landcolor="#3a3f4b", showcountries=True, countrycolor="#555",
                           showcoastlines=False))
st.plotly_chart(fig, use_container_width=True, key=widget_key("country_map"), selection_mode="points",
                on_select=functools.partial(on_click_country, "country_map", map_location),
                config={"topojsonURL": "/app/static/"})  # local copy of the map outline
if col == "cancel_rate":
    st.caption("Cancellation rate hanya untuk negara dengan minimal 30 booking historis.")

top = df.sort_values("bookings", ascending=False).head(10)
c1, c2 = st.columns([3, 2])
with c1:
    bar_chart(top, [("bookings", "Booking", COLORS["bookings"])], key="country_top", pick_key=PICK,
              title="Top 10 negara asal tamu", horizontal=True, height=380, show_clear=False,
              on_pick=lambda key, _pick: on_click_country(key))
with c2:
    st.markdown("##### Top 10")
    st.dataframe(top.assign(**{
        "Negara": top["key"], "Booking": top["bookings"].map(fmt_int), "Cancel rate": top["cancel_rate"].map(fmt_pct),
    })[["Negara", "Booking", "Cancel rate"]], hide_index=True, use_container_width=True)
show_query(body)

choices = ["-"] + df.sort_values("bookings", ascending=False)["key"].tolist()
ss.setdefault("country_box", "-")
if ss["country_box"] not in choices or ss.get(PICK) is None:  # filtered away, or "Tutup pilihan"
    ss["country_box"] = "-"
st.selectbox("Atau pilih negara", choices, key="country_box", on_change=on_box)
# Whatever the user did last wins: a click on the map, a click on a bar, or the box.
country = ss.get(PICK)
clear_button(PICK, "country_map", "country_top", hint="tren dan daftar booking ada di bawah")

if country:
    st.divider()
    st.subheader(f"Negara: {country}")
    cq = query(f, [{"term": {"country": country}}])
    trend_body = queries.monthly(cq)
    trend = queries.buckets_frame(search(trend_body)["aggregations"]["per_month"]["buckets"])
    if not trend.empty:
        fig = go.Figure()
        fig.add_bar(x=trend["label"], y=trend["bookings"], name="Booking", marker_color=COLORS["bookings"])
        fig.add_bar(x=trend["label"], y=trend["canceled"], name="Batal", marker_color=COLORS["canceled"])
        fig.update_layout(title=f"Tren booking dari {country}", height=300, barmode="group",
                          margin=dict(l=10, r=10, t=70, b=10), legend=LEGEND)
        st.plotly_chart(fig, use_container_width=True)
        show_query(trend_body)
    booking_list(cq, key=f"country_list_{country}", title=f"Booking dari {country}")
