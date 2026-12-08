"""Access to Elasticsearch (and the model metadata in S3 storage) for the dashboard."""
import json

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
def model_metadata() -> dict | None:
    try:
        s3 = storage.s3_client()
        return storage.get_json(s3, config.BUCKET_MODELS, config.MODEL_META_KEY)
    except Exception:
        return None
