"""Batch path: CSV -> MinIO raw/ -> transform -> MinIO clean/ -> Elasticsearch.

Run with:  python -m etl.run_etl
Skips the load if the index already holds historical data, unless FORCE_RELOAD=1.
"""
import io
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from elasticsearch import helpers

from common import config, storage
from common.es import document_fields, es_client, load_index_definition, wait_for_es
from etl.transform import POST_BOOKING_COLUMNS, assign_booking_ids, to_documents, transform

RAW_COLUMNS_FOR_STREAM_DROP = POST_BOOKING_COLUMNS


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
    ordered = clean.sort_values(["booking_date", "booking_id"]).reset_index(drop=True)
    cut_index = int(len(ordered) * (1 - replay_fraction))
    cutoff = ordered.loc[cut_index, "booking_date"]
    historical = ordered[ordered["booking_date"] < cutoff].reset_index(drop=True)
    replay = ordered[ordered["booking_date"] >= cutoff].reset_index(drop=True)
    return historical, replay, cutoff


def create_index(es, force: bool) -> None:
    if es.indices.exists(index=config.ES_INDEX):
        if not force:
            return
        log(f"Membuat ulang index {config.ES_INDEX}")
        es.indices.delete(index=config.ES_INDEX)
    definition = load_index_definition()
    es.indices.create(
        index=config.ES_INDEX,
        settings=definition["settings"],
        mappings=definition["mappings"],
    )
    log(f"Index {config.ES_INDEX} dibuat dengan mapping eksplisit")


def bulk_load(es, docs) -> int:
    # Faster bulk indexing: no refresh while loading, then back to near real-time (1s).
    es.indices.put_settings(index=config.ES_INDEX, settings={"index": {"refresh_interval": "-1"}})
    try:
        ok, errors = helpers.bulk(
            es.options(request_timeout=120),
            ({"_index": config.ES_INDEX, "_id": d["booking_id"], "_source": d} for d in docs),
            chunk_size=2000,
            raise_on_error=False,
        )
        if errors:
            log(f"{len(errors)} dokumen gagal, contoh: {errors[:2]}")
    finally:
        es.indices.put_settings(index=config.ES_INDEX, settings={"index": {"refresh_interval": "1s"}})
        es.indices.refresh(index=config.ES_INDEX)
    return ok


def main() -> None:
    started = time.time()
    s3 = storage.s3_client()
    storage.wait_for_s3(s3)
    for bucket in (config.BUCKET_RAW, config.BUCKET_CLEAN, config.BUCKET_MODELS):
        storage.ensure_bucket(s3, bucket)

    es = es_client()
    wait_for_es(es)

    existing = historical_count(es)
    if existing and not config.FORCE_RELOAD:
        log(f"Index sudah berisi {existing} booking historis, ETL dilewati (set FORCE_RELOAD=1 untuk mengulang)")
        return

    # ---- Extract: put the untouched CSV in raw/ ----------------------------------
    data_path = Path(config.DATA_PATH)
    if not storage.exists(s3, config.BUCKET_RAW, config.RAW_KEY) or config.FORCE_RELOAD:
        if not data_path.exists():
            log(f"File {data_path} tidak ditemukan. Download hotel_bookings.csv dari Kaggle "
                "dan taruh di folder data/ (lihat README).")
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
    queue = queue.drop(columns=[c for c in RAW_COLUMNS_FOR_STREAM_DROP if c in queue.columns])
    storage.put_parquet(s3, config.BUCKET_CLEAN, config.REPLAY_QUEUE_KEY, queue)
    log(f"Data bersih disimpan di bucket {config.BUCKET_CLEAN}/ (Parquet)")

    # ---- Load: bulk into Elasticsearch --------------------------------------------
    create_index(es, force=True)  # only reached when there is no historical data or FORCE_RELOAD=1
    historical = historical.assign(source="historical")
    loaded = bulk_load(es, to_documents(historical, document_fields()))
    log(f"{loaded} dokumen dimuat ke index {config.ES_INDEX}")

    storage.put_json(s3, config.BUCKET_CLEAN, config.ETL_SUMMARY_KEY, {
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "raw_rows": len(raw),
        "clean_rows": len(clean),
        "dropped_rows": len(raw) - len(clean),
        "historical_rows": len(historical),
        "replay_rows": len(replay),
        "cutoff_booking_date": str(cutoff.date()),
        "indexed_documents": loaded,
        "seconds": round(time.time() - started, 1),
    })
    log(f"Selesai dalam {time.time() - started:.0f} detik")


if __name__ == "__main__":
    main()
