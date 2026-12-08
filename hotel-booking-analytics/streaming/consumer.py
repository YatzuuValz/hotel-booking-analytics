"""Stream path, step 2: Kafka -> same transform as the batch path -> model -> Elasticsearch.

Every booking gets risk_score (0-1), risk_level (Rendah/Sedang/Tinggi) and
ingested_at, and is indexed with source = "stream". The booking_id is the
document _id, so a message read twice overwrites instead of duplicating.

Run with:  python -m streaming.consumer
"""
import io
import json
import os
from datetime import datetime, timezone

import joblib
import pandas as pd
from confluent_kafka import Consumer, KafkaError

from common import config, storage
from common.es import document_fields, es_client, wait_for_es
from etl.transform import to_documents, transform
from ml.features import feature_frame, risk_level
from streaming.kafka_utils import ensure_topic, wait_for_kafka


def log(msg: str) -> None:
    print(f"[consumer] {msg}", flush=True)


def load_model(s3):
    storage.wait_for_object(s3, config.BUCKET_MODELS, config.MODEL_KEY)
    model = joblib.load(io.BytesIO(storage.get_bytes(s3, config.BUCKET_MODELS, config.MODEL_KEY)))
    meta = storage.get_json(s3, config.BUCKET_MODELS, config.MODEL_META_KEY)
    return model, meta


def score_booking(raw: dict, model, meta: dict, medium: float, high: float) -> dict | None:
    df = transform(pd.DataFrame([raw]))
    if df.empty:  # invalid booking (0 guests, negative adr, ...): same rule as the batch path
        return None
    score = float(model.predict_proba(feature_frame(df))[0, 1])
    doc = next(to_documents(df, document_fields()))
    nights_value = float(df.loc[0, "adr"]) * int(df.loc[0, "total_nights"])
    doc.update({
        "source": "stream",
        "risk_score": round(score, 4),
        "risk_level": risk_level(score, medium, high),
        "revenue_at_risk": round(nights_value * score, 2),
        "model_version": meta["version"],
        "ingested_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
    })
    return doc


def main() -> None:
    s3 = storage.s3_client()
    storage.wait_for_s3(s3)
    model, meta = load_model(s3)
    medium = float(os.environ.get("RISK_MEDIUM", meta["thresholds"]["medium"]))
    high = float(os.environ.get("RISK_HIGH", meta["thresholds"]["high"]))
    log(f"Model {meta['version']} ({meta['model_type']}) dimuat, ambang Sedang {medium}, Tinggi {high}")

    es = es_client()
    wait_for_es(es)
    admin = wait_for_kafka()
    ensure_topic(admin, config.KAFKA_TOPIC)

    consumer = Consumer({
        "bootstrap.servers": config.KAFKA_BOOTSTRAP,
        "group.id": config.KAFKA_GROUP,
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
    })
    consumer.subscribe([config.KAFKA_TOPIC])
    log(f"Mendengarkan topic {config.KAFKA_TOPIC}")

    processed = 0
    try:
        while True:
            msg = consumer.poll(1.0)
            if msg is None:
                continue
            if msg.error():
                if msg.error().code() != KafkaError._PARTITION_EOF:
                    log(f"Error Kafka: {msg.error()}")
                continue
            raw = json.loads(msg.value())
            doc = score_booking(raw, model, meta, medium, high)
            if doc is None:
                log(f"{raw.get('booking_id')} tidak valid, dilewati")
            else:
                es.index(index=config.ES_INDEX, id=doc["booking_id"], document=doc)
                processed += 1
                if doc["risk_level"] == "Tinggi" or processed % 25 == 0:
                    log(f"{doc['booking_id']} skor {doc['risk_score']:.2f} -> {doc['risk_level']}")
            consumer.commit(message=msg, asynchronous=False)
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
