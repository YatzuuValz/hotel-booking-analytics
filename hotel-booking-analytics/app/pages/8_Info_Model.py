"""Halaman 8 (opsional) - Info Model: metrik, confusion matrix, feature importance."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from lib.data import model_metadata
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
c[2].metric("Data latih (historis)", fmt_int(meta["rows"]["historical_total"]))
c[3].metric("Data uji (replay)", fmt_int(meta["rows"]["test_replay"]))

st.markdown("#### Perbandingan model (data validasi, ambang 0,5)")
rows = []
for kind, m in meta["validation"].items():
    rows.append({"Model": names.get(kind, kind), "ROC-AUC": m["roc_auc"], "Precision": m["precision"],
                 "Recall": m["recall"], "F1": m["f1"], "Precision@10%": m["precision_at_10pct"]})
st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
st.caption("Validasi = 20% data historis paling baru. Model dengan ROC-AUC tertinggi dipilih lalu dilatih ulang "
           "dengan seluruh data historis.")

t = meta["test_replay"]
st.markdown("#### Hasil pada data replay (booking yang dikirim lewat stream)")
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
    fig.update_layout(title="Confusion matrix (replay, ambang 0,5)", height=340, margin=dict(l=10, r=10, t=40, b=10),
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

with st.expander("Fitur yang dipakai dan yang dibuang"):
    st.write("**Dipakai:** " + ", ".join(meta["features"]))
    st.write("**Dibuang (data leakage, baru diketahui setelah booking dibuat):** "
             + ", ".join(meta["excluded_for_leakage"]))
