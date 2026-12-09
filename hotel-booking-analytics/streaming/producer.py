"""Stream path, step 1: replay the newest ~10% of bookings into Kafka.

Each message is one booking with only the columns known when the booking is made,
sent in booking_date order every 1-2 seconds so it feels like live traffic.

Run with:  python -m streaming.producer
When every booking has been sent the producer exits. To replay again from the start:
  docker compose stop producer
  docker compose run --rm producer python -m streaming.reset_stream
  docker compose start producer
"""
import json
import math
import random
import signal
import sys
import time

from confluent_kafka import Producer

from common import config, storage
from common.es import es_client, wait_for_es
from streaming.kafka_utils import ensure_topic, wait_for_kafka


def log(msg: str) -> None:
    print(f"[producer] {msg}", flush=True)


def clean_value(value):
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if hasattr(value, "item"):  # numpy scalar -> python
        value = value.item()
        if isinstance(value, float) and math.isnan(value):
            return None
    return value


def already_streamed() -> int:
    """How many stream bookings are already in Elasticsearch (resume after a restart).

    Errors are not swallowed: silently returning 0 would replay everything again.
    """
    es = es_client()
    wait_for_es(es)
    if not es.indices.exists(index=config.ES_INDEX):
        return 0
    return es.count(index=config.ES_INDEX, query={"term": {"source": "stream"}})["count"]


def on_delivery(err, msg):
    if err is not None:
        log(f"Gagal mengirim {msg.key()}: {err}")


def main() -> None:
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    s3 = storage.s3_client()
    storage.wait_for_s3(s3)
    storage.wait_for_object(s3, config.BUCKET_CLEAN, config.REPLAY_QUEUE_KEY)
    queue = storage.get_parquet(s3, config.BUCKET_CLEAN, config.REPLAY_QUEUE_KEY)
    records = queue.to_dict("records")

    start = already_streamed() if config.REPLAY_RESUME else 0
    end = len(records) if not config.REPLAY_LIMIT else min(len(records), start + config.REPLAY_LIMIT)
    log(f"{len(records)} booking di antrean replay, mulai dari #{start}")

    admin = wait_for_kafka()
    ensure_topic(admin, config.KAFKA_TOPIC)
    producer = Producer({"bootstrap.servers": config.KAFKA_BOOTSTRAP, "client.id": "replay-producer"})

    for i in range(start, end):
        record = {k: clean_value(v) for k, v in records[i].items()}
        producer.produce(
            config.KAFKA_TOPIC,
            key=record["booking_id"],
            value=json.dumps(record),
            on_delivery=on_delivery,
        )
        producer.poll(0)
        if (i - start) % 25 == 0:
            log(f"Terkirim #{i} {record['booking_id']} ({record['hotel']})")
        time.sleep(random.uniform(config.STREAM_DELAY_MIN, config.STREAM_DELAY_MAX))

    producer.flush(30)
    log("Semua booking replay sudah terkirim. Untuk mengulang dari awal: docker compose stop producer; "
        "docker compose run --rm producer python -m streaming.reset_stream; docker compose start producer")


if __name__ == "__main__":
    main()
