"""Batch path: CSV -> storage raw/ -> transform -> storage clean/ -> Elasticsearch.

Run with:  python -m etl.run_etl
Skips the load if the index already holds historical data, unless FORCE_RELOAD=1.

Elasticsearch layout (zero-downtime reload):
* index template  hotel-bookings-template  -> settings + strict mapping for hotel-bookings*
* concrete index  hotel-bookings-<version>  (one per load)
* alias           hotel-bookings           -> what the dashboard, producer and consumer use
A reload builds a new index, copies the stream documents across with _reindex, then moves
the alias in one atomic _aliases call, so the dashboard never sees an empty index.
"""
import io
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
from elasticsearch import helpers

from common import config, storage
from common.es import document_fields, es_client, load_index_definition, wait_for_es
from etl.transform import POST_BOOKING_COLUMNS, assign_booking_ids, to_documents, transform

TEMPLATE_NAME = f"{config.ES_INDEX}-template"


def log(msg: str) -> None:
    print(f"[etl] {msg}", flush=True)


def historical_count(es) -> int:
    if not es.indices.exists(index=config.ES_INDEX):
        return 0
    return es.count(index=config.ES_INDEX, query={"term": {"source": "historical"}})["count"]


def split_by_booking_date(clean: pd.DataFrame, replay_fraction: float):
    """Oldest ~90% (by booking_date) -> batch, newest ~10% -> stream replay.

    The cut is on a whole date so one day is never split across both parts.
    """
    if not 0 < replay_fraction < 1:
        raise ValueError(f"REPLAY_FRACTION harus di antara 0 dan 1, bukan {replay_fraction}")
    ordered = clean.sort_values(["booking_date", "booking_id"]).reset_index(drop=True)
    cut_index = int(len(ordered) * (1 - replay_fraction))
    cutoff = ordered.loc[cut_index, "booking_date"]
    historical = ordered[ordered["booking_date"] < cutoff].reset_index(drop=True)
    replay = ordered[ordered["booking_date"] >= cutoff].reset_index(drop=True)
    return historical, replay, cutoff


def put_template(es) -> None:
    """Every index named hotel-bookings or hotel-bookings-* gets the strict mapping,
    even one Elasticsearch auto-creates by accident."""
    definition = load_index_definition()
    es.indices.put_index_template(
        name=TEMPLATE_NAME,
        index_patterns=[config.ES_INDEX, f"{config.ES_INDEX}-*"],
        priority=100,
        template={"settings": definition["settings"], "mappings": definition["mappings"]},
    )


def current_indices(es) -> tuple[list[str], bool]:
    """Indices behind the alias now, and whether 'hotel-bookings' is a plain index (old layout)."""
    if es.indices.exists_alias(name=config.ES_INDEX):
        return list(es.indices.get_alias(name=config.ES_INDEX).body.keys()), False
    if es.indices.exists(index=config.ES_INDEX):
        return [config.ES_INDEX], True
    return [], False


def bulk_load(es, index: str, docs) -> int:
    # Faster bulk indexing: no refresh while loading, then back to near real-time (1s).
    es.indices.put_settings(index=index, settings={"index": {"refresh_interval": "-1"}})
    try:
        ok, errors = helpers.bulk(
            es.options(request_timeout=120),
            ({"_index": index, "_id": d["booking_id"], "_source": d} for d in docs),
            chunk_size=2000,
            raise_on_error=False,
        )
    finally:
        es.indices.put_settings(index=index, settings={"index": {"refresh_interval": "1s"}})
        es.indices.refresh(index=index)
    if errors:
        raise RuntimeError(f"{len(errors)} dokumen gagal dimuat, contoh: {errors[:2]}")
    return ok


def copy_stream_docs(es, source: str, dest: str, since: str | None = None) -> int:
    """_reindex the stream documents of one index into another (only missing ones if since is set)."""
    query = {"bool": {"filter": [{"term": {"source": "stream"}}]
                      + ([{"range": {"ingested_at": {"gte": since}}}] if since else [])}}
    res = es.options(request_timeout=600).reindex(
        source={"index": source, "query": query},
        # catch-up pass: create only, never overwrite a document the new index already has
        dest={"index": dest, **({"op_type": "create"} if since else {})},
        conflicts="proceed" if since else "abort",
        refresh=True,
        wait_for_completion=True,
    )
    return res["created"] + res["updated"]


def switch_alias(es, new_index: str, old: list[str], legacy: bool) -> int:
    """Copy stream documents into the new index, then point the alias at it.

    The consumer keeps writing through the alias (into the old index) until the swap, so
    after the swap a second, create-only pass copies what arrived in the meantime.
    """
    started = (datetime.now(timezone.utc) - timedelta(seconds=30)).isoformat(timespec="seconds")
    copied = sum(copy_stream_docs(es, index, new_index) for index in old)
    if legacy:  # an index can't share its name with an alias: remove the old plain index first
        es.indices.refresh(index=config.ES_INDEX)
        copied += copy_stream_docs(es, config.ES_INDEX, new_index, since=started)
        es.indices.delete(index=config.ES_INDEX)
        es.indices.put_alias(index=new_index, name=config.ES_INDEX, is_write_index=True)
    else:
        actions = [{"remove": {"index": i, "alias": config.ES_INDEX}} for i in old]
        actions.append({"add": {"index": new_index, "alias": config.ES_INDEX, "is_write_index": True}})
        es.indices.update_aliases(actions=actions)  # atomic
        for index in old:
            es.indices.refresh(index=index)
            copied += copy_stream_docs(es, index, new_index, since=started)
            es.indices.delete(index=index)
    return copied


def remove_orphans(es, keep: list[str]) -> None:
    """Delete hotel-bookings-* indices left behind by an interrupted earlier load."""
    for index in es.indices.get(index=f"{config.ES_INDEX}-*").body:
        if index not in keep:
            es.indices.delete(index=index)
            log(f"Index sisa {index} (tidak di belakang alias) dihapus")


def main() -> None:
    started = time.time()
    s3 = storage.s3_client()
    storage.wait_for_s3(s3)
    for bucket in (config.BUCKET_RAW, config.BUCKET_CLEAN, config.BUCKET_MODELS):
        storage.ensure_bucket(s3, bucket)

    es = es_client()
    wait_for_es(es)
    put_template(es)

    existing = historical_count(es)
    if existing and not config.FORCE_RELOAD:
        log(f"Index sudah berisi {existing} booking historis, ETL dilewati (set FORCE_RELOAD=1 untuk mengulang)")
        return

    # ---- Extract: put the untouched CSV in raw/ ----------------------------------
    data_path = Path(config.DATA_PATH)
    if not storage.exists(s3, config.BUCKET_RAW, config.RAW_KEY) or config.FORCE_RELOAD:
        if not data_path.exists():
            log(f"File {data_path} tidak ditemukan. Taruh hotel_bookings.csv di folder data/ (lihat README).")
            sys.exit(1)
        storage.put_bytes(s3, config.BUCKET_RAW, config.RAW_KEY, data_path.read_bytes())
        log(f"Upload {data_path.name} ke bucket {config.BUCKET_RAW}/")

    # ---- Transform: read back from staging, clean, derive ------------------------
    raw = pd.read_csv(io.BytesIO(storage.get_bytes(s3, config.BUCKET_RAW, config.RAW_KEY)))
    raw = assign_booking_ids(raw)
    clean = transform(raw)
    log(f"Baris mentah: {len(raw)}, setelah cleaning: {len(clean)} (dibuang {len(raw) - len(clean)})")

    historical, replay, cutoff = split_by_booking_date(clean, config.REPLAY_FRACTION)
    log(f"Cut-off booking_date {cutoff.date()}: historis {len(historical)}, replay {len(replay)}")

    storage.put_parquet(s3, config.BUCKET_CLEAN, config.HISTORICAL_KEY, historical)
    storage.put_parquet(s3, config.BUCKET_CLEAN, config.REPLAY_KEY, replay)

    # What the producer will send: raw columns known at booking time, in booking order.
    queue = raw.set_index("booking_id").loc[replay["booking_id"]].reset_index()
    queue = queue.drop(columns=[c for c in POST_BOOKING_COLUMNS if c in queue.columns])
    storage.put_parquet(s3, config.BUCKET_CLEAN, config.REPLAY_QUEUE_KEY, queue)
    log(f"Data bersih disimpan di bucket {config.BUCKET_CLEAN}/ (Parquet)")

    # ---- Load: new versioned index, bulk, then move the alias ----------------------
    version = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    new_index = f"{config.ES_INDEX}-{version}"
    old, legacy = current_indices(es)
    remove_orphans(es, keep=old)
    es.indices.create(index=new_index)  # settings + mapping come from the index template
    # _meta travels with the mapping: the dashboard reads the cut-off date from here.
    es.indices.put_mapping(index=new_index, meta={
        "cutoff_booking_date": str(cutoff.date()), "etl_version": version, "source_file": config.RAW_KEY,
    })
    try:
        loaded = bulk_load(es, new_index, to_documents(historical.assign(source="historical"), document_fields()))
    except Exception:
        es.indices.delete(index=new_index)  # the alias still points at the old, complete index
        raise
    log(f"{loaded} dokumen dimuat ke index {new_index}")
    copied = switch_alias(es, new_index, old, legacy)
    log(f"Alias {config.ES_INDEX} -> {new_index}" + (f" ({copied} dokumen stream disalin dengan _reindex)" if old else ""))

    storage.put_json(s3, config.BUCKET_CLEAN, config.ETL_SUMMARY_KEY, {
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "raw_rows": len(raw),
        "clean_rows": len(clean),
        "dropped_rows": len(raw) - len(clean),
        "historical_rows": len(historical),
        "replay_rows": len(replay),
        "cutoff_booking_date": str(cutoff.date()),
        "index": new_index,
        "indexed_documents": loaded,
        "stream_documents_copied": copied,
        "seconds": round(time.time() - started, 1),
    })
    log(f"Selesai dalam {time.time() - started:.0f} detik")


if __name__ == "__main__":
    main()
