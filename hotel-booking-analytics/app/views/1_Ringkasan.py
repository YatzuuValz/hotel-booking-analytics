"""Halaman 1 - Ringkasan: KPI utama untuk manajemen hotel."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from common import config
from lib import queries
from lib.data import model_metadata, search
from lib.filters import current, query
from lib.ui import COLORS, LEGEND, fmt_eur, fmt_eur_short, fmt_int, fmt_pct, partial_note, show_query

st.title("Ringkasan")
st.caption("Performa booking secara singkat. Semua angka dihitung dengan agregasi Elasticsearch.")

f = current()
partial_note(f)
body = queries.kpi(query(f))
res = search(body)
aggs = res["aggregations"]
total = res["hits"]["total"]["value"]
m = queries.metrics(aggs, doc_count=total)

c = st.columns(5)
c[0].metric("Total booking", fmt_int(m["bookings"]))
c[1].metric("Cancellation rate", fmt_pct(m["cancel_rate"]), help="Batal / booking historis yang statusnya diketahui")
c[2].metric("Rata-rata ADR", fmt_eur(m["avg_adr"]), help="Average Daily Rate: harga kamar rata-rata per malam")
c[3].metric("Estimasi revenue", fmt_eur_short(m["revenue"]),
            help=f"{fmt_eur(m['revenue'])}. ADR x jumlah malam, hanya booking yang tidak batal")
c[4].metric("Room nights", fmt_int(m["room_nights"]), help="Jumlah malam terjual (pengganti okupansi)")

left, right = st.columns([3, 2])
with left:
    months = aggs["per_month"]["buckets"]
    df = pd.DataFrame({
        "month": [b["key_as_string"] for b in months],
        "bookings": [b["doc_count"] for b in months],
        "canceled": [b["canceled"]["doc_count"] for b in months],
    })
    fig = go.Figure()
    fig.add_scatter(x=df["month"], y=df["bookings"], name="Booking", line_color=COLORS["bookings"], fill="tozeroy")
    fig.add_scatter(x=df["month"], y=df["canceled"], name="Batal", line_color=COLORS["canceled"])
    fig.update_layout(title="Tren booking per bulan kedatangan", height=320,
                      margin=dict(l=10, r=10, t=70, b=10), legend=LEGEND)
    st.plotly_chart(fig, use_container_width=True)
with right:
    rows = []
    for b in aggs["per_hotel"]["buckets"]:
        hm = queries.metrics(b)
        rows.append({
            "Hotel": b["key"], "Booking": fmt_int(hm["bookings"]), "Cancel rate": fmt_pct(hm["cancel_rate"]),
            "ADR": fmt_eur(hm["avg_adr"]), "Revenue": fmt_eur_short(hm["revenue"]), "Room nights": fmt_int(hm["room_nights"]),
        })
    st.markdown("##### Per tipe hotel")
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

show_query(body)

st.divider()
st.markdown("##### Status pipeline")
status = search({
    "size": 0,
    "aggs": {
        "per_source": {"terms": {"field": "source"}},
        "last_stream": {"filter": {"term": {"source": "stream"}},
                        "aggs": {"last": {"max": {"field": "ingested_at"}}}},
    },
}, cache=False)
counts = {b["key"]: b["doc_count"] for b in status["aggregations"]["per_source"]["buckets"]}
last = status["aggregations"]["last_stream"]["last"].get("value_as_string")
meta = model_metadata()
c = st.columns(4)
c[0].metric("Dokumen historis", fmt_int(counts.get("historical", 0)))
c[1].metric("Dokumen dari stream", fmt_int(counts.get("stream", 0)))
c[2].markdown(f"**Stream terakhir masuk**  \n{(last or '-').replace('T', ' ')[:19]} UTC")
c[3].markdown(f"**Versi model**  \n{meta['version'] if meta else '-'}")
st.caption(f"Index `{config.ES_INDEX}` · 1 dokumen = 1 booking · filter sidebar tidak berlaku untuk status ini")
