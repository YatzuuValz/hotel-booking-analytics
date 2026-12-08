"""Halaman 6 - Live Monitor: booking baru dari Kafka yang sudah diberi skor risiko.

Only this part refreshes every 5 seconds (st.fragment). Selecting a row pauses
the refresh so the detail stays on the same booking.
"""
from datetime import datetime, timezone

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from lib.data import search
from lib.filters import current, query
from lib.ui import LEGEND, RISK_COLORS, booking_detail, fmt_eur, fmt_eur_short, fmt_int, risk_badge_style, show_query

FEED_SIZE = 30
FEED_COLUMNS = ["ingested_at", "booking_id", "hotel", "arrival_date", "lead_time", "market_segment",
                "deposit_type", "country", "adr", "risk_score", "risk_level"]

st.title("Live Monitor")
st.caption("Booking baru dari stream Kafka, langsung diberi skor risiko pembatalan oleh model.")

ss = st.session_state
ss.setdefault("live_paused", False)
ss.setdefault("live_table_key", 0)

f = current()
only_high = st.toggle("Hanya tampilkan risiko Tinggi", key="live_only_high")
# Arrival dates of replayed bookings are in the past, so the date filter is not applied here.
stream_q = query(f, [{"term": {"source": "stream"}}], dates=False, sources=False)
feed_q = query(f, [{"term": {"source": "stream"}}] + ([{"term": {"risk_level": "Tinggi"}}] if only_high else []),
               dates=False, sources=False)


def fetch() -> dict:
    stats_body = {
        "size": 0, "query": stream_q,
        "aggs": {
            "last_5_min": {"filter": {"range": {"ingested_at": {"gte": "now-5m"}}}},
            "levels": {"terms": {"field": "risk_level"}},
            "avg_score": {"avg": {"field": "risk_score"}},
            "at_risk": {"sum": {"field": "revenue_at_risk"}},
            "per_minute": {"date_histogram": {"field": "ingested_at", "fixed_interval": "1m",
                                              "min_doc_count": 0},
                           "aggs": {"high": {"filter": {"term": {"risk_level": "Tinggi"}}}}},
        },
        "track_total_hits": True,
    }
    feed_body = {"query": feed_q, "size": FEED_SIZE, "sort": [{"ingested_at": "desc"}]}
    stats = search(stats_body, cache=False)
    feed = search(feed_body, cache=False)
    return {
        "stats_body": stats_body, "feed_body": feed_body,
        "total": stats["hits"]["total"]["value"],
        "aggs": stats["aggregations"],
        "docs": [h["_source"] for h in feed["hits"]["hits"]],
        "at": datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
    }


def render() -> None:
    if ss.live_paused and "live_snapshot" in ss:
        snap = ss.live_snapshot
    else:
        snap = fetch()
        ss.live_snapshot = snap

    aggs = snap["aggs"]
    levels = {b["key"]: b["doc_count"] for b in aggs["levels"]["buckets"]}
    c = st.columns(5)
    c[0].metric("Booking masuk", fmt_int(snap["total"]))
    c[1].metric("5 menit terakhir", fmt_int(aggs["last_5_min"]["doc_count"]))
    c[2].metric("Risiko Tinggi", fmt_int(levels.get("Tinggi", 0)))
    c[3].metric("Rata-rata skor", "-" if aggs["avg_score"]["value"] is None else f"{aggs['avg_score']['value']:.2f}")
    c[4].metric("Revenue berisiko", fmt_eur_short(aggs["at_risk"]["value"]),
                help=f"{fmt_eur(aggs['at_risk']['value'])} = Σ ADR × malam × skor risiko")

    if not snap["total"]:
        st.info("Belum ada booking dari stream. Pastikan service `producer` dan `consumer` berjalan.")
        return

    left, right = st.columns([1, 2])
    with left:
        names = ["Rendah", "Sedang", "Tinggi"]
        fig = go.Figure(go.Pie(labels=names, values=[levels.get(n, 0) for n in names], hole=0.5, sort=False, textinfo="percent", textposition="inside",
                               marker_colors=[RISK_COLORS[n] for n in names]))
        fig.update_layout(title="Sebaran risk level", height=280, margin=dict(l=10, r=10, t=40, b=10),
                          legend=dict(orientation="h", yanchor="top", y=-0.02, x=0.5, xanchor="center"))
        st.plotly_chart(fig, use_container_width=True)
    with right:
        minutes = aggs["per_minute"]["buckets"][-30:]
        fig = go.Figure()
        fig.add_bar(x=[b["key_as_string"][11:16] for b in minutes], y=[b["doc_count"] for b in minutes],
                    name="Semua", marker_color="#2E5EAA")
        fig.add_bar(x=[b["key_as_string"][11:16] for b in minutes], y=[b["high"]["doc_count"] for b in minutes],
                    name="Tinggi", marker_color=RISK_COLORS["Tinggi"])
        fig.update_layout(title="Booking masuk per menit (UTC)", height=280, barmode="overlay",
                          margin=dict(l=10, r=10, t=70, b=10), legend=LEGEND)
        st.plotly_chart(fig, use_container_width=True)

    docs = snap["docs"]
    status = "⏸ dijeda" if ss.live_paused else "🟢 live, refresh tiap 5 detik"
    st.markdown(f"#### Feed booking terbaru · {status} · data {snap['at']}")
    if not docs:
        st.info("Belum ada booking yang cocok.")
        return
    df = pd.DataFrame(docs)
    df = df[[c for c in FEED_COLUMNS if c in df.columns]]
    df["ingested_at"] = df["ingested_at"].str.replace("T", " ").str[:19]
    event = st.dataframe(risk_badge_style(df), use_container_width=True, hide_index=True, on_select="rerun",
                         selection_mode="single-row", key=f"live_table_{ss.live_table_key}")
    rows = event.selection.rows if event else []
    if rows and not ss.live_paused:
        ss.live_paused = True  # freeze the feed so the selected row keeps pointing at the same booking
        st.rerun()
    if ss.live_paused:
        if st.button("▶ Lanjutkan live", type="primary"):
            ss.live_paused = False
            ss.live_table_key += 1  # new table key clears the selection
            st.rerun()
        if rows:
            booking_detail(docs[rows[0]])
    show_query(snap["feed_body"], "Query Elasticsearch: feed")
    show_query(snap["stats_body"], "Query Elasticsearch: statistik live")


st.fragment(run_every=None if ss.live_paused else "5s")(render)()
