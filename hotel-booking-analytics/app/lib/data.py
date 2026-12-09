"""Access to Elasticsearch (and the model metadata in S3 storage) for the dashboard."""
import json
from datetime import date, timedelta

import streamlit as st

from common import config, storage
from common.es import es_client


@st.cache_resource
def get_es():
    return es_client()


def _search(body: dict) -> dict:
    kwargs = dict(body)
    if "from" in kwargs:  # the Python client calls it from_
        kwargs["from_"] = kwargs.pop("from")
    return get_es().search(index=config.ES_INDEX, **kwargs).body


@st.cache_data(ttl=60, show_spinner=False)
def _cached_search(body_json: str) -> dict:
    return _search(json.loads(body_json))


def search(body: dict, cache: bool = True) -> dict:
    """Run a Query DSL body. Historical aggregations are cached for 60 s."""
    if cache:
        return _cached_search(json.dumps(body, sort_keys=True, default=str))
    return _search(body)


def get_document(booking_id: str) -> dict | None:
    res = get_es().options(ignore_status=404).get(index=config.ES_INDEX, id=booking_id)
    return res.body.get("_source") if res.body.get("found") else None


def index_status() -> tuple[bool, str]:
    try:
        es = get_es()
        es.info()
    except Exception as exc:
        return False, f"Elasticsearch belum bisa dihubungi ({config.ES_URL}): {exc}"
    if not es.indices.exists(index=config.ES_INDEX):
        return False, f"Index `{config.ES_INDEX}` belum ada. Tunggu service `etl` selesai memuat data."
    if es.count(index=config.ES_INDEX)["count"] == 0:
        return False, f"Index `{config.ES_INDEX}` masih kosong. Tunggu service `etl` selesai."
    return True, ""


@st.cache_data(ttl=300, show_spinner=False)
def cutoff_date() -> date | None:
    """Replay cut-off: bookings made on/after this date arrive through the stream.

    Read from the index mapping's _meta (written by the ETL); falls back to the newest
    historical booking_date + 1 day.
    """
    try:
        mapping = get_es().indices.get_mapping(index=config.ES_INDEX).body
        for index in mapping.values():
            value = index["mappings"].get("_meta", {}).get("cutoff_booking_date")
            if value:
                return date.fromisoformat(value)
        res = _search({"size": 0, "query": {"term": {"source": "historical"}},
                       "aggs": {"m": {"max": {"field": "booking_date", "format": "yyyy-MM-dd"}}}})
        value = res["aggregations"]["m"].get("value_as_string")
        return date.fromisoformat(value) + timedelta(days=1) if value else None
    except Exception:
        return None


@st.cache_data(ttl=300, show_spinner=False)
def _model_metadata() -> dict:
    # raises while the model is still being trained; st.cache_data never caches an exception
    return storage.get_json(storage.s3_client(), config.BUCKET_MODELS, config.MODEL_META_KEY)


def model_metadata() -> dict | None:
    """Model metadata from storage, cached 5 minutes once it exists (a miss is not cached)."""
    try:
        return _model_metadata()
    except Exception:
        return None
