"""Shared dashboard pieces: number formats, clickable charts, booking list and detail.

Clicks are remembered in st.session_state by on_select callbacks. A callback only runs
when the user changes a selection, so a click survives when the chart or table is redrawn
with new numbers (stream bookings keep arriving, and a redrawn widget loses its own
selection in Streamlit 1.39).
"""
import functools
import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from lib import queries
from lib.data import cutoff_date, search

COLORS = {"bookings": "#2E5EAA", "canceled": "#D1495B", "neutral": "#7A8B99", "line": "#EDAE49"}
RISK_COLORS = {"Rendah": "#3C9D5D", "Sedang": "#EDAE49", "Tinggi": "#D1495B"}
RISK_ACTIONS = {
    "Rendah": "Tidak perlu tindakan.",
    "Sedang": "Kirim email konfirmasi atau pengingat ke tamu.",
    "Tinggi": "Hubungi tamu, tawarkan deposit atau reschedule, pertimbangkan overbooking terukur.",
}
# Legend on its own line between the title and the plot (needs margin t=70).
LEGEND = dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0)

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]

LIST_COLUMNS = [
    "booking_id", "hotel", "arrival_date", "booking_date", "lead_time", "total_nights", "total_guests",
    "country", "market_segment", "deposit_type", "adr", "is_canceled", "risk_score", "risk_level", "source",
]


# ---- formatting ---------------------------------------------------------------------

def fmt_int(value) -> str:
    return "-" if value is None else f"{value:,.0f}".replace(",", ".")


def fmt_pct(value) -> str:
    return "-" if value is None else f"{value * 100:.1f}%".replace(".", ",")


def fmt_eur_short(value) -> str:
    """Large amounts for KPI cards: € 22,37 jt (juta) / € 1,2 M (miliar)."""
    if value is None:
        return "-"
    for size, unit in ((1e9, "M"), (1e6, "jt"), (1e3, "rb")):
        if abs(value) >= size:
            return f"€ {value / size:.2f} {unit}".replace(".", ",")
    return fmt_eur(value)


def fmt_eur(value) -> str:
    return "-" if value is None else "€ " + f"{value:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


# ---- building blocks -------------------------------------------------------------------

def show_query(body: dict, label: str = "Query Elasticsearch (Query DSL)") -> None:
    with st.expander(label):
        st.code(json.dumps(body, indent=2, default=str), language="json")


def partial_note(f) -> None:
    """Warn when the selected arrival dates reach past the replay cut-off.

    Bookings made after the cut-off come in through the stream and only count towards
    cancellation rates once their real outcome is recorded (service outcomes). Until then
    those arrival months hold mostly long-lead historical bookings, which cancel more.
    """
    cutoff = cutoff_date()
    if cutoff and (f.date_to is None or f.date_to >= cutoff):
        st.info(f"Kedatangan mulai {cutoff.strftime('%d/%m/%Y')} belum lengkap: booking yang dibuat sejak tanggal "
                "itu masuk lewat stream dan baru ikut dihitung setelah status akhirnya tercatat. Cancellation rate "
                "dan jumlah booking bulan-bulan itu bisa menyimpang (bulan yang diarsir pada grafik).",
                icon=":material/info:")


def widget_key(key: str) -> str:
    """Current key of a clickable widget; clear_pick() bumps it to drop the highlight too."""
    return f"{key}_v{st.session_state.get(f'{key}_ver', 0)}"


def remember_click(key: str, pick_key: str, extract=None) -> None:
    """on_select callback: store the clicked value under pick_key (None when deselected)."""
    value = (extract or clicked_key)(st.session_state.get(widget_key(key)))
    st.session_state[pick_key] = value


def clear_pick(pick_key: str, *keys: str) -> None:
    st.session_state[pick_key] = None
    for key in keys:
        st.session_state[f"{key}_ver"] = st.session_state.get(f"{key}_ver", 0) + 1


def clear_button(pick_key: str, *keys: str, hint: str = "daftar booking ada di bawah") -> None:
    value = st.session_state.get(pick_key)
    if value is None:
        return
    c1, c2 = st.columns([5, 1])
    c1.caption(f"Dipilih: **{value}** · {hint}")
    c2.button("✕ Tutup pilihan", key=f"{pick_key}_clear", on_click=clear_pick, args=(pick_key, *keys),
              use_container_width=True)


def bar_chart(df: pd.DataFrame, series: list[tuple[str, str, str]], key: str, *, title: str = "",
              y_title: str = "", percent: bool = False, height: int = 360, horizontal: bool = False,
              shade_from: str | None = None, pick_key: str | None = None, show_clear: bool = True,
              on_pick=None):
    """Grouped bar chart whose bars can be clicked. Returns the clicked category key (or None).

    series = [(column, legend name, color), ...]; df needs columns "key" and "label".
    The click is kept in st.session_state[pick_key] (default f"{key}_pick"); on_pick(key, pick_key)
    replaces the default callback (remember_click) when a page needs to do more on a click.
    """
    pick_key = pick_key or f"{key}_pick"
    fig = go.Figure()
    for col, name, color in series:
        if horizontal:
            fig.add_bar(y=df["label"], x=df[col], name=name, marker_color=color, customdata=df["key"],
                        orientation="h")
        else:
            fig.add_bar(x=df["label"], y=df[col], name=name, marker_color=color, customdata=df["key"])
    many = len(series) > 1
    fig.update_layout(title=title, barmode="group", height=height, showlegend=many, legend=LEGEND,
                      margin=dict(l=10, r=10, t=70 if many else 40, b=10), clickmode="event+select")
    if shade_from is not None and not horizontal and shade_from in list(df["label"]):
        start = list(df["label"]).index(shade_from)
        fig.add_vrect(x0=start - 0.5, x1=len(df) - 0.5, fillcolor="#999", opacity=0.15, line_width=0,
                      annotation_text="data parsial", annotation_position="top left")
    axis = fig.update_xaxes if horizontal else fig.update_yaxes
    axis(title=y_title, tickformat=".0%" if percent else None)
    if horizontal:
        fig.update_yaxes(autorange="reversed", type="category")
    else:
        fig.update_xaxes(type="category")
    st.plotly_chart(fig, use_container_width=True, key=widget_key(key), selection_mode="points",
                    on_select=functools.partial(on_pick or remember_click, key, pick_key))
    if show_clear:
        clear_button(pick_key, key)
    return st.session_state.get(pick_key)


def clicked_key(event):
    points = (event or {}).get("selection", {}).get("points", []) if isinstance(event, dict) else \
        getattr(getattr(event, "selection", None), "points", [])
    if not points:
        return None
    p = points[0]
    data = p.get("customdata")
    if isinstance(data, list):
        data = data[0] if data else None
    return data if data is not None else p.get("x", p.get("location"))


# ---- booking list + detail ------------------------------------------------------------

def remember_row(table_key: str, key: str, context: str) -> None:
    """on_select callback of a booking table: keep the selected booking for this list + page."""
    state = st.session_state.get(table_key) or {}
    rows = state.get("selection", {}).get("rows", [])
    docs = st.session_state.get(f"{key}_docs", [])
    st.session_state[f"{key}_detail"] = (
        {"context": context, "doc": docs[rows[0]]} if rows and rows[0] < len(docs) else None)


def booking_list(q: dict, key: str, title: str, page_size: int = 20, sort: list | None = None) -> None:
    """Paged table of bookings matching q; clicking a row opens its detail (drill-down)."""
    st.markdown(f"#### {title}")
    page_key = f"{key}_page_input"
    page = max(0, int(st.session_state.get(page_key, 1)) - 1)
    body = queries.booking_list(q, page, page_size, sort)
    res = search(body)
    total = res["hits"]["total"]["value"]
    # from + size cannot go past 10.000 hits (index.max_result_window)
    pages = max(1, min((total + page_size - 1) // page_size, 10_000 // page_size))
    if page >= pages:
        page = 0
        st.session_state[page_key] = 1
        body = queries.booking_list(q, page, page_size, sort)
        res = search(body)

    docs = [h["_source"] for h in res["hits"]["hits"]]
    if not docs:
        st.info("Tidak ada booking yang cocok.")
        return
    df = pd.DataFrame(docs)
    df = df[[c for c in LIST_COLUMNS if c in df.columns]]
    c1, c2 = st.columns([3, 1])
    c1.caption(f"{fmt_int(total)} booking · halaman {page + 1} dari {fmt_int(pages)} · klik baris untuk detail")
    c2.number_input("Halaman", min_value=1, max_value=pages, step=1, key=page_key, label_visibility="collapsed")

    # The detail belongs to this exact list and page: another month, filter or page closes it.
    context = json.dumps([q, sort, page], sort_keys=True, default=str)
    st.session_state[f"{key}_docs"] = docs
    table_key = f"{key}_table_{page}"
    st.dataframe(df, use_container_width=True, hide_index=True, selection_mode="single-row", key=table_key,
                 on_select=functools.partial(remember_row, table_key, key, context))
    show_query(body)
    detail = st.session_state.get(f"{key}_detail")
    if detail and detail["context"] == context:
        booking_detail(detail["doc"])


def booking_detail(doc: dict) -> None:
    with st.container(border=True):
        st.markdown(f"### Detail booking `{doc.get('booking_id')}`")
        source = "stream (live)" if doc.get("source") == "stream" else "historis"
        st.caption(f"{doc.get('hotel')} · sumber {source}")

        level = doc.get("risk_level")
        if level:
            color = RISK_COLORS.get(level, "#999")
            st.markdown(
                f"<div style='padding:10px 14px;border-radius:8px;background:{color}22;"
                f"border-left:6px solid {color}'><b>Risiko batal: {level}</b> "
                f"(skor {doc.get('risk_score', 0):.2f})<br>Saran tindakan: {RISK_ACTIONS.get(level, '-')}</div>",
                unsafe_allow_html=True,
            )
            st.write("")

        c = st.columns(4)
        c[0].metric("Tanggal datang", doc.get("arrival_date", "-"))
        c[1].metric("Dipesan", doc.get("booking_date", "-"), f"lead time {doc.get('lead_time', '-')} hari",
                    delta_color="off")
        c[2].metric("Malam / tamu", f"{doc.get('total_nights', '-')} / {doc.get('total_guests', '-')}")
        c[3].metric("ADR", fmt_eur(doc.get("adr")))
        c = st.columns(4)
        c[0].metric("Negara", doc.get("country", "-"))
        c[1].metric("Segmen", doc.get("market_segment", "-"))
        c[2].metric("Deposit", doc.get("deposit_type", "-"))
        if "is_canceled" in doc:
            c[3].metric("Status akhir", doc.get("reservation_status", "Batal" if doc["is_canceled"] else "Tidak batal"))
        else:
            c[3].metric("Revenue berisiko", fmt_eur(doc.get("revenue_at_risk")))
        if level and "is_canceled" in doc:
            hit = (doc["is_canceled"] and level == "Tinggi") or (not doc["is_canceled"] and level == "Rendah")
            st.caption(f"Status akhir tercatat {str(doc.get('outcome_recorded_at', ''))[:19].replace('T', ' ')} UTC "
                       f"(partial update). Prediksi {level} → kenyataan "
                       f"{'batal' if doc['is_canceled'] else 'tidak batal'}{' ✓' if hit else ''}.")
        with st.expander("Dokumen JSON lengkap di Elasticsearch"):
            st.json(doc)


def risk_badge_style(df: pd.DataFrame):
    """Pandas Styler: high-risk rows in red."""
    def style_row(row):
        color = RISK_COLORS.get(row.get("risk_level"))
        if row.get("risk_level") == "Tinggi":
            return [f"background-color: {color}33; color: #8B0000; font-weight: 600"] * len(row)
        return [""] * len(row)
    return df.style.apply(style_row, axis=1).format({"risk_score": "{:.2f}", "adr": "{:.2f}"}, na_rep="-")
