"""Stream path, step 2: Kafka -> same transform as the batch path -> model -> Elasticsearch.

Every booking gets risk_score (0-1), risk_level (Rendah/Sedang/Tinggi) and
ingested_at, and is indexed with source = "stream". The booking_id is the
document _id, so a message read twice overwrites instead of duplicating.

* A message that cannot be parsed or scored goes to the dead-letter topic
  (new-bookings-dlq) and is skipped, so one bad message never blocks the stream.
* If Elasticsearch is unreachable the same message is retried (offset not committed).
* The model is reloaded automatically when a new version appears in storage.

Run with:  python -m streaming.consumer
"""
import io
import json
import os
import signal
import sys
import time
from datetime import datetime, timezone

import joblib
import pandas as pd
from confluent_kafka import Consumer, KafkaError, Producer

from common import config, storage
from common.es import document_fields, es_client, wait_for_es
from etl.transform import to_documents, transform
from ml.features import feature_frame, risk_level
from streaming.kafka_utils import ensure_topic, wait_for_kafka

DLQ_TOPIC = f"{config.KAFKA_TOPIC}-dlq"
MODEL_CHECK_SECONDS = 60


def log(msg: str) -> None:
    print(f"[consumer] {msg}", flush=True)


class ModelHolder:
    """Current model + thresholds; reloads when model_metadata.json gets a new version."""

    def __init__(self, s3):
        self.s3 = s3
        self.version = None
        self.checked = 0.0
        self.refresh(force=True)

    def refresh(self, force: bool = False) -> None:
        if not force and time.time() - self.checked < MODEL_CHECK_SECONDS:
            return
        self.checked = time.time()
        storage.wait_for_object(self.s3, config.BUCKET_MODELS, config.MODEL_KEY)
        meta = storage.get_json(self.s3, config.BUCKET_MODELS, config.MODEL_META_KEY)
        if meta["version"] == self.version:
            return
        self.model = joblib.load(io.BytesIO(storage.get_bytes(self.s3, config.BUCKET_MODELS, config.MODEL_KEY)))
        self.meta = meta
        self.version = meta["version"]
        # .env values win when set; otherwise the thresholds stored with the model
        self.medium = float(os.environ.get("RISK_MEDIUM") or meta["thresholds"]["medium"])
        self.high = float(os.environ.get("RISK_HIGH") or meta["thresholds"]["high"])
        log(f"Model {self.version} ({meta['model_type']}) dimuat, ambang Sedang {self.medium}, Tinggi {self.high}")


def score_booking(raw: dict, holder: ModelHolder) -> dict | None:
    df = transform(pd.DataFrame([raw]))
    if df.empty:  # invalid booking (0 guests, negative adr, ...): same rule as the batch path
        return None
    score = float(holder.model.predict_proba(feature_frame(df))[0, 1])
    doc = next(to_documents(df, document_fields()))
    stay_value = float(df.loc[0, "adr"]) * int(df.loc[0, "total_nights"])
    doc.update({
        "source": "stream",
        "risk_score": round(score, 4),
        "risk_level": risk_level(score, holder.medium, holder.high),
        "revenue_at_risk": round(stay_value * score, 2),
        "model_version": holder.version,
        "ingested_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
    })
    return doc


def index_with_retry(es, doc: dict) -> None:
    while True:
        try:
            es.index(index=config.ES_INDEX, id=doc["booking_id"], document=doc)
            return
        except Exception as exc:  # ES down or restarting: keep the message, try again
            log(f"Gagal menulis {doc['booking_id']} ke Elasticsearch ({exc.__class__.__name__}), coba lagi 5 dtk")
            time.sleep(5)


def main() -> None:
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # so finally: consumer.close() runs
    s3 = storage.s3_client()
    storage.wait_for_s3(s3)
    holder = ModelHolder(s3)

    es = es_client()
    wait_for_es(es)
    admin = wait_for_kafka()
    ensure_topic(admin, config.KAFKA_TOPIC)
    ensure_topic(admin, DLQ_TOPIC)
    dlq = Producer({"bootstrap.servers": config.KAFKA_BOOTSTRAP, "client.id": "risk-scorer-dlq"})

    consumer = Consumer({
        "bootstrap.servers": config.KAFKA_BOOTSTRAP,
        "group.id": config.KAFKA_GROUP,
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
    })
    consumer.subscribe([config.KAFKA_TOPIC])
    log(f"Mendengarkan topic {config.KAFKA_TOPIC} (pesan rusak -> {DLQ_TOPIC})")

    processed = 0
    try:
        while True:
            holder.refresh()
            msg = consumer.poll(1.0)
            if msg is None:
                continue
            if msg.error():
                if msg.error().code() != KafkaError._PARTITION_EOF:
                    log(f"Error Kafka: {msg.error()}")
                continue
            try:
                raw = json.loads(msg.value())
                doc = score_booking(raw, holder)
            except Exception as exc:  # bad message: park it, never block the stream
                log(f"Pesan offset {msg.offset()} rusak ({exc}), dikirim ke {DLQ_TOPIC}")
                dlq.produce(DLQ_TOPIC, key=msg.key(), value=msg.value(),
                            headers={"error": str(exc)[:500]})
                dlq.flush(10)
                consumer.commit(message=msg, asynchronous=False)
                continue
            if doc is None:
                log(f"{raw.get('booking_id')} tidak valid, dilewati")
            else:
                index_with_retry(es, doc)
                processed += 1
                if doc["risk_level"] == "Tinggi" or processed % 25 == 0:
                    log(f"{doc['booking_id']} skor {doc['risk_score']:.2f} -> {doc['risk_level']}")
            consumer.commit(message=msg, asynchronous=False)
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
