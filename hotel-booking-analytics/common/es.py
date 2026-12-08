"""Elasticsearch client helpers."""
import json
import time
from pathlib import Path

from elasticsearch import Elasticsearch

from common import config

MAPPING_PATH = Path(__file__).resolve().parent.parent / "etl" / "es_mapping.json"


def es_client() -> Elasticsearch:
    return Elasticsearch(config.ES_URL, request_timeout=60)


def wait_for_es(es: Elasticsearch, timeout: int = 300) -> None:
    deadline = time.time() + timeout
    while True:
        try:
            es.cluster.health(wait_for_status="yellow", timeout="5s")
            return
        except Exception as exc:  # connection refused, timeout, ...
            if time.time() > deadline:
                raise RuntimeError(f"Elasticsearch tidak bisa dihubungi: {exc}") from exc
            print("Menunggu Elasticsearch siap...", flush=True)
            time.sleep(3)


def load_index_definition() -> dict:
    """Settings + explicit mapping of the hotel-bookings index."""
    return json.loads(MAPPING_PATH.read_text(encoding="utf-8"))


def document_fields() -> list[str]:
    """Every field allowed in a document (the mapping is dynamic: strict)."""
    return list(load_index_definition()["mappings"]["properties"].keys())
