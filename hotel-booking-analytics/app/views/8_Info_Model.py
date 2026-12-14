"""Halaman 8 - Info Model: metrik, confusion matrix, feature importance, evaluasi live, significant_terms."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from lib.data import model_metadata, search
from lib.ui import COLORS, fmt_int, fmt_pct

st.title("Info Model")
st.caption("Model prediksi pembatalan yang dipakai consumer untuk memberi risk_score pada booking baru.")

meta = model_metadata()
if not meta:
    st.info("Metadata model belum ada di storage (bucket models/). Tunggu service etl selesai melatih model.")
    st.stop()

names = {"logistic_regression": "Logistic Regression", "random_forest": "Random Forest"}
c = st.columns(4)
c[0].markdown(f"**Model terpilih**  \n### {names.get(meta['model_type'], meta['model_type'])}")
c[1].markdown(f"**Versi**  \n{meta['version']}")
c[2].metric("Data latih (as-of)", fmt_int(meta["rows"].get("training_pool", meta["rows"]["historical_total"])),
            help="Booking historis yang menginapnya selesai sebelum cut-off, jadi status akhirnya sudah diketahui")
c[3].metric("Data uji (replay)", fmt_int(meta["rows"]["test_replay"]))

def ambang(m: dict) -> str:
    return f"{m.get('threshold', 0.5):.2f}".rstrip("0").rstrip(".").replace(".", ",")


st.markdown(f"#### Perbandingan model (data validasi, ambang {ambang(next(iter(meta['validation'].values())))})")
rows = []
for kind, m in meta["validation"].items():
    rows.append({"Model": names.get(kind, kind), "ROC-AUC": m["roc_auc"], "Precision": m["precision"],
                 "Recall": m["recall"], "F1": m["f1"], "Precision@10%": m["precision_at_10pct"]})
st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
st.caption("Hanya status akhir yang sudah diketahui saat itu yang dipakai (as-of): latih = 80% booking terlama, "
           "validasi = 20% berikutnya. Model dengan ROC-AUC tertinggi dipilih lalu dilatih ulang dengan seluruh "
           f"data latih. Cut-off replay: {meta.get('cutoff_booking_date', '-')}.")

t = meta["test_replay"]
st.markdown(f"#### Hasil pada data replay (booking yang dikirim lewat stream, ambang {ambang(t)})")
c = st.columns(5)
c[0].metric("ROC-AUC", f"{t['roc_auc']:.3f}")
c[1].metric("Precision", fmt_pct(t["precision"]), help="Dari booking yang ditandai berisiko, berapa persen benar-benar batal")
c[2].metric("Recall", fmt_pct(t["recall"]), help="Dari semua booking yang batal, berapa persen berhasil ditandai")
c[3].metric("F1", f"{t['f1']:.3f}")
c[4].metric("Precision@10%", fmt_pct(t["precision_at_10pct"]), help="Ketepatan pada 10% booking dengan skor tertinggi")

left, right = st.columns(2)
with left:
    cm = t["confusion_matrix"]
    fig = go.Figure(go.Heatmap(
        z=[[cm["tn"], cm["fp"]], [cm["fn"], cm["tp"]]],
        x=["Prediksi: tidak batal", "Prediksi: batal"], y=["Aktual: tidak batal", "Aktual: batal"],
        text=[[cm["tn"], cm["fp"]], [cm["fn"], cm["tp"]]], texttemplate="%{text}", colorscale="Blues", showscale=False,
    ))
    fig.update_layout(title=f"Confusion matrix (replay, ambang {ambang(t)})", height=340, margin=dict(l=10, r=10, t=40, b=10),
                      yaxis_autorange="reversed")
    st.plotly_chart(fig, use_container_width=True)
with right:
    fi = pd.DataFrame(meta["feature_importance"]).head(12)
    fig = go.Figure(go.Bar(y=fi["feature"], x=fi["importance"], orientation="h", marker_color=COLORS["bookings"]))
    fig.update_layout(title="Feature importance (12 teratas)", height=340, margin=dict(l=10, r=10, t=40, b=10),
                      yaxis_autorange="reversed", xaxis_tickformat=".0%")
    st.plotly_chart(fig, use_container_width=True)

st.markdown("#### Risk level")
th = meta["thresholds"]
st.write(f"Rendah: skor < {th['medium']} · Sedang: {th['medium']} sampai < {th['high']} · Tinggi: ≥ {th['high']}")
bands = []
for label, key in (("Validasi", "risk_bands_validation"), ("Replay", "risk_bands_test_replay")):
    for b in meta[key]:
        bands.append({"Data": label, "Risk level": b["risk_level"], "Booking": fmt_int(b["bookings"]),
                      "Porsi": fmt_pct(b["share"]), "Yang benar-benar batal": fmt_pct(b["actual_cancel_rate"])})
st.dataframe(pd.DataFrame(bands), hide_index=True, use_container_width=True)
st.caption("Ambang dicek pada data validasi: makin tinggi level, makin tinggi persentase yang benar-benar batal.")

st.markdown("#### Evaluasi live pada booking stream")
live_body = {
    "size": 0, "query": {"bool": {"filter": [{"term": {"source": "stream"}}, {"exists": {"field": "is_canceled"}}]}},
    "aggs": {"levels": {"terms": {"field": "risk_level"}, "aggs": {
        "canceled": {"filter": {"term": {"is_canceled": True}}},
        "avg_score": {"avg": {"field": "risk_score"}},
    }}},
}
live = search(live_body, cache=False)
buckets = live["aggregations"]["levels"]["buckets"]
if buckets:
    order = {"Rendah": 0, "Sedang": 1, "Tinggi": 2}
    st.dataframe(pd.DataFrame([{
        "Risk level": b["key"], "Booking dengan status akhir": fmt_int(b["doc_count"]),
        "Rata-rata skor": f"{b['avg_score']['value']:.2f}",
        "Yang benar-benar batal": fmt_pct(b["canceled"]["doc_count"] / b["doc_count"]),
    } for b in sorted(buckets, key=lambda b: order.get(b["key"], 9))]), hide_index=True, use_container_width=True)
    st.caption("Status akhir booking stream dicatat belakangan oleh service outcomes (partial update dengan "
               "if_seq_no). Tabel ini membandingkan prediksi saat booking masuk dengan kenyataannya.")
else:
    st.caption("Belum ada booking stream yang status akhirnya sudah tercatat.")

st.markdown("#### Apa yang khas dari booking stream berisiko Tinggi?")
sig_fields = {"market_segment": "Market segment", "deposit_type": "Jenis deposit", "country": "Negara",
              "customer_type": "Tipe customer", "distribution_channel": "Channel"}
sig_body = {
    "size": 0, "query": {"bool": {"filter": [{"term": {"source": "stream"}}, {"term": {"risk_level": "Tinggi"}}]}},
    "aggs": {f: {"significant_terms": {"field": f, "size": 3, "min_doc_count": 5,
                                       "background_filter": {"term": {"source": "stream"}}}}
             for f in sig_fields},
}
sig = search(sig_body, cache=False)
rows = []
for f, label in sig_fields.items():
    for b in sig["aggregations"][f]["buckets"]:
        rows.append({"Field": label, "Nilai": b["key"],
                     "Porsi di risiko Tinggi": fmt_pct(b["doc_count"] / max(sig["aggregations"][f]["doc_count"], 1)),
                     "Porsi di semua stream": fmt_pct(b["bg_count"] / max(sig["aggregations"][f]["bg_count"], 1))})
if rows:
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    st.caption("Agregasi significant_terms: nilai yang jauh lebih sering muncul di booking berisiko Tinggi "
               "dibanding di semua booking stream.")
else:
    st.caption("Belum cukup booking stream berisiko Tinggi untuk dianalisis.")
with st.expander("Query Elasticsearch: evaluasi live dan significant_terms"):
    st.json({"evaluasi_live": live_body, "significant_terms": sig_body}, expanded=False)

with st.expander("Fitur yang dipakai dan yang dibuang"):
    st.write("**Dipakai:** " + ", ".join(meta["features"]))
    st.write("**Dibuang (data leakage, baru diketahui setelah booking dibuat):** "
             + ", ".join(meta["excluded_for_leakage"]))
