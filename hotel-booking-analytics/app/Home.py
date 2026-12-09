"""Entry point of the Streamlit app: page navigation + global sidebar filters.

Run with:  streamlit run app/Home.py
"""
import streamlit as st

st.set_page_config(page_title="Hotel Booking Analytics", page_icon="🏨", layout="wide")

from lib.data import index_status  # noqa: E402  (after set_page_config)
from lib.filters import render_sidebar  # noqa: E402

pages = {
    "Ringkasan": [
        st.Page("views/1_Ringkasan.py", title="Ringkasan", icon=":material/dashboard:", default=True),
        st.Page("views/2_Tren_dan_Musim.py", title="Tren & Musim", icon=":material/calendar_month:"),
    ],
    "Analisis": [
        st.Page("views/3_Segmen_Pasar.py", title="Segmen Pasar", icon=":material/groups:"),
        st.Page("views/4_Analisis_Pembatalan.py", title="Analisis Pembatalan", icon=":material/event_busy:"),
        st.Page("views/5_Asal_Tamu.py", title="Asal Tamu", icon=":material/public:"),
    ],
    "Operasional": [
        st.Page("views/6_Live_Monitor.py", title="Live Monitor", icon=":material/sensors:"),
        st.Page("views/7_Cari_Booking.py", title="Cari Booking", icon=":material/search:"),
    ],
    "Model": [
        st.Page("views/8_Info_Model.py", title="Info Model", icon=":material/model_training:"),
    ],
}
nav = st.navigation(pages)

st.sidebar.markdown("## 🏨 Hotel Booking Analytics")
st.sidebar.caption("Elasticsearch · Kafka · RustFS (S3) · Streamlit")

# Metric cards: smaller value text that wraps instead of being cut off with "...".
st.markdown("""<style>
[data-testid="stMetricValue"] { font-size: 1.7rem; }
[data-testid="stMetricValue"] > div { white-space: normal; overflow: visible; text-overflow: clip; }
[data-testid="stMetricLabel"] p { white-space: normal; }
</style>""", unsafe_allow_html=True)

ready, message = index_status()
if not ready:
    st.title("Hotel Booking Analytics")
    st.warning(message)
    st.caption("Halaman ini akan bisa dipakai setelah data selesai dimuat. Muat ulang halaman sebentar lagi.")
    st.stop()

render_sidebar()
# Remember the previous page (Live Monitor un-pauses when you come back to it).
st.session_state["_prev_page"] = st.session_state.get("_cur_page")
st.session_state["_cur_page"] = nav.title
if st.session_state["_prev_page"] != nav.title:
    # A page always opens fresh: no chart click or open booking detail left from an earlier visit.
    for k in [k for k in st.session_state if str(k).endswith(("_pick", "_detail"))]:
        del st.session_state[k]
nav.run()
