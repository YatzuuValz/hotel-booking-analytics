"""Stream path, step 3: record the real outcome of streamed bookings once it is known.

A stream booking is indexed without is_canceled, because nobody knows yet whether the
guest will come. In a real hotel the outcome arrives later (cancellation, check-out or
no-show). This service simulates that: the replay "clock" is the booking_date of the newest
streamed booking, and every stream booking whose reservation_status_date has passed that
clock gets its outcome written into its existing document.

Elasticsearch features shown here:
* partial update (_update with "doc"): only the outcome fields are added, the rest stays
* optimistic concurrency (if_seq_no + if_primary_term): if the consumer rewrote the same
  document in between, the update is rejected with 409 and simply retried next round
* bulk update API

Run with:  python -m streaming.outcome_updater          (loop, every OUTCOME_INTERVAL seconds)
           python -m streaming.outcome_updater --all    (once: record every outcome now, for demos)
"""
import os
import signal
import sys
import time
from datetime import datetime, timezone

import pandas as pd
from elasticsearch import helpers

from common import config, storage
from common.es import es_client, wait_for_es
from etl.transform import to_documents

INTERVAL = float(os.environ.get("OUTCOME_INTERVAL", "20"))
OUTCOME_FIELDS = ["is_canceled", "reservation_status", "reservation_status_date", "assigned_room_type",
                  "booking_changes", "required_car_parking_spaces", "est_revenue"]


def log(msg: str) -> None:
    print(f"[outcomes] {msg}", flush=True)


def load_outcomes(s3) -> dict[str, dict]:
    storage.wait_for_object(s3, config.BUCKET_CLEAN, config.REPLAY_KEY)
    replay = storage.get_parquet(s3, config.BUCKET_CLEAN, config.REPLAY_KEY)
    docs = to_documents(replay[["booking_id"] + OUTCOME_FIELDS], ["booking_id"] + OUTCOME_FIELDS)
    return {d.pop("booking_id"): d for d in docs}


def replay_clock(es, replay_size: int) -> str | None:
    """Newest booking_date the stream has reached (the simulated 'today').

    Once every replay booking has been streamed, time runs on past the last booking
    date, so the remaining outcomes (check-outs in the weeks after it) are recorded too.
    """
    res = es.search(index=config.ES_INDEX, size=0, query={"term": {"source": "stream"}},
                    aggs={"now": {"max": {"field": "booking_date", "format": "yyyy-MM-dd"}}},
                    track_total_hits=True)
    if res["hits"]["total"]["value"] >= replay_size:
        return "9999-12-31"
    return res["aggregations"]["now"].get("value_as_string")


def record_outcomes(es, outcomes: dict[str, dict], clock: str) -> tuple[int, int]:
    pending = helpers.scan(
        es, index=config.ES_INDEX, seq_no_primary_term=True,
        query={"query": {"bool": {"filter": [{"term": {"source": "stream"}}],
                                  "must_not": [{"exists": {"field": "is_canceled"}}]}}},
    )
    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    actions = []
    for hit in pending:
        outcome = outcomes.get(hit["_id"])
        if not outcome or outcome.get("reservation_status_date", "9999") > clock:
            continue  # outcome not known yet at the replay clock
        actions.append({
            "_op_type": "update", "_index": hit["_index"], "_id": hit["_id"],
            "if_seq_no": hit["_seq_no"], "if_primary_term": hit["_primary_term"],
            "doc": {**outcome, "outcome_recorded_at": now},
        })
    if not actions:
        return 0, 0
    ok, errors = helpers.bulk(es, actions, raise_on_error=False, refresh="wait_for")
    conflicts = sum(1 for e in errors if e.get("update", {}).get("status") == 409)
    if len(errors) > conflicts:
        log(f"{len(errors) - conflicts} update gagal, contoh: {errors[:1]}")
    return ok, conflicts


def main() -> None:
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    s3 = storage.s3_client()
    storage.wait_for_s3(s3)
    outcomes = load_outcomes(s3)
    es = es_client()
    wait_for_es(es)
    once = "--all" in sys.argv
    log(f"{len(outcomes)} status akhir siap; " + ("mode --all" if once else f"cek tiap {INTERVAL:.0f} detik"))
    while True:
        clock = "9999-12-31" if once else replay_clock(es, len(outcomes))
        if clock:
            updated, conflicts = record_outcomes(es, outcomes, clock)
            if updated or conflicts:
                log(f"jam replay {clock}: {updated} booking diberi status akhir"
                    + (f", {conflicts} konflik versi (dicoba lagi nanti)" if conflicts else ""))
        if once:
            return
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
