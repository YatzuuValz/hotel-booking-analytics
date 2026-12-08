"""Global sidebar filters, rendered once in Home.py and used by every page."""
from dataclasses import dataclass, field
from datetime import date

import streamlit as st

from lib.data import search

SOURCE_LABELS = {"historical": "Historis (batch)", "stream": "Stream (live)"}


@dataclass
class Filters:
    hotels: list = field(default_factory=list)
    segments: list = field(default_factory=list)
    sources: list = field(default_factory=list)
    date_from: date | None = None
    date_to: date | None = None


@st.cache_data(ttl=300, show_spinner=False)
def _options() -> dict:
    res = search({
        "size": 0,
        "aggs": {
            "hotels": {"terms": {"field": "hotel", "size": 10}},
            "segments": {"terms": {"field": "market_segment", "size": 20}},
            "sources": {"terms": {"field": "source", "size": 5}},
            "min_date": {"min": {"field": "arrival_date", "format": "yyyy-MM-dd"}},
            "max_date": {"max": {"field": "arrival_date", "format": "yyyy-MM-dd"}},
        },
    }, cache=False)
    aggs = res["aggregations"]
    keys = lambda name: sorted(b["key"] for b in aggs[name]["buckets"])  # noqa: E731
    return {
        "hotels": keys("hotels"),
        "segments": keys("segments"),
        "sources": sorted(set(keys("sources")) | {"historical", "stream"}),
        "min_date": date.fromisoformat(aggs["min_date"]["value_as_string"]),
        "max_date": date.fromisoformat(aggs["max_date"]["value_as_string"]),
    }


def render_sidebar() -> Filters:
    opts = _options()
    with st.sidebar:
        st.markdown("### Filter global")
        hotels = st.multiselect("Tipe hotel", opts["hotels"], placeholder="Semua hotel", key="f_hotels")
        dates = st.date_input(
            "Rentang tanggal kedatangan",
            value=(opts["min_date"], opts["max_date"]),
            min_value=opts["min_date"], max_value=opts["max_date"],
            format="DD/MM/YYYY", key="f_dates",
        )
        segments = st.multiselect("Market segment", opts["segments"], placeholder="Semua segmen", key="f_segments")
        sources = st.multiselect(
            "Sumber data", opts["sources"], format_func=lambda s: SOURCE_LABELS.get(s, s),
            placeholder="Historis + stream", key="f_sources",
        )
        st.caption("Kosong = semua. Berlaku di halaman Ringkasan sampai Cari Booking; Live Monitor hanya memakai "
                   "tipe hotel dan segmen; Info Model tidak memakai filter.")
    date_from, date_to = (dates[0], dates[1]) if isinstance(dates, (tuple, list)) and len(dates) == 2 else (None, None)
    filters = Filters(hotels, segments, sources, date_from, date_to)
    st.session_state["filters"] = filters
    return filters


def current() -> Filters:
    return st.session_state.get("filters", Filters())


def clauses(f: Filters, *, dates: bool = True, sources: bool = True) -> list[dict]:
    """Translate the sidebar into Elasticsearch filter clauses (no scoring, cacheable)."""
    out = []
    if f.hotels:
        out.append({"terms": {"hotel": f.hotels}})
    if f.segments:
        out.append({"terms": {"market_segment": f.segments}})
    if sources and f.sources:
        out.append({"terms": {"source": f.sources}})
    if dates and f.date_from and f.date_to:
        out.append({"range": {"arrival_date": {
            "gte": f.date_from.isoformat(), "lte": f.date_to.isoformat(), "format": "yyyy-MM-dd"}}})
    return out


def query(f: Filters, extra: list[dict] | None = None, **kwargs) -> dict:
    return {"bool": {"filter": clauses(f, **kwargs) + (extra or [])}}
