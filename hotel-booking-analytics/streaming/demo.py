"""Small helpers for the demo video and the live demo (see DEMO.md).

Run them inside the running consumer container, the same way in PowerShell and bash:
  docker compose exec consumer python -m streaming.demo info     # alias -> index, _meta, documents per source
  docker compose exec consumer python -m streaming.demo strict   # dynamic: strict rejects an unknown field
  docker compose exec consumer python -m streaming.demo dlq      # 2 broken messages -> new-bookings-dlq
"""
import json
import sys
import time
import uuid

from confluent_kafka import Consumer, Producer
from elasticsearch import ApiError

from common import config
from common.es import es_client

DLQ_TOPIC = f"{config.KAFKA_TOPIC}-dlq"


def info(es) -> None:
    alias = es.indices.get_alias(name=config.ES_INDEX).body
    index = next(iter(alias))
    meta = es.indices.get_mapping(index=index).body[index]["mappings"].get("_meta", {})
    template = es.indices.get_index_template(name=f"{config.ES_INDEX}-template").body["index_templates"][0]
    res = es.search(index=config.ES_INDEX, size=0, track_total_hits=True,
                    aggs={"per_source": {"terms": {"field": "source"}},
                          "with_outcome": {"filter": {"bool": {"filter": [{"term": {"source": "stream"}},
                                                                          {"exists": {"field": "is_canceled"}}]}}}})
    print(f"Alias            : {config.ES_INDEX} -> {index}")
    print(f"Index template   : {template['name']} (pola {', '.join(template['index_template']['index_patterns'])})")
    print(f"_meta            : {json.dumps(meta)}")
    print(f"Total dokumen    : {res['hits']['total']['value']:,}".replace(",", "."))
    for b in res["aggregations"]["per_source"]["buckets"]:
        print(f"  source={b['key']:<10}: {b['doc_count']:,}".replace(",", "."))
    print(f"  stream dengan status akhir (partial update): {res['aggregations']['with_outcome']['doc_count']:,}"
          .replace(",", "."))


def strict(es) -> None:
    doc = {"booking_id": "DEMO-STRICT", "hotel": "City Hotel", "field_asing": "tidak ada di mapping"}
    print(f"Mengirim dokumen dengan field yang tidak terdaftar:\n  {json.dumps(doc)}")
    try:
        es.index(index=config.ES_INDEX, id="DEMO-STRICT", document=doc)
        print("Diterima (seharusnya tidak terjadi dengan dynamic: strict)")
    except ApiError as exc:
        error = exc.body.get("error", {}) if isinstance(exc.body, dict) else {}
        print(f"Ditolak Elasticsearch, HTTP {exc.meta.status}: {error.get('type')}")
        print(f"  {error.get('reason')}")


def dlq() -> None:
    producer = Producer({"bootstrap.servers": config.KAFKA_BOOTSTRAP})
    broken = [b"ini bukan JSON", json.dumps({"hotel": "City Hotel", "adults": 2}).encode()]
    for value in broken:
        producer.produce(config.KAFKA_TOPIC, value=value)
    producer.flush(10)
    print(f"2 pesan rusak dikirim ke {config.KAFKA_TOPIC}. Menunggu consumer...")
    time.sleep(5)

    consumer = Consumer({"bootstrap.servers": config.KAFKA_BOOTSTRAP, "group.id": f"demo-{uuid.uuid4()}",
                         "auto.offset.reset": "earliest", "enable.auto.commit": False})
    consumer.subscribe([DLQ_TOPIC])
    messages, deadline = [], time.time() + 10
    while time.time() < deadline:
        msg = consumer.poll(1.0)
        if msg is not None and not msg.error():
            messages.append(msg)
    consumer.close()
    print(f"Isi topic {DLQ_TOPIC}: {len(messages)} pesan. Dua terakhir:")
    for msg in messages[-2:]:
        error = dict(msg.headers() or []).get("error", b"").decode()
        print(f"  pesan: {msg.value()[:60]!r}\n  alasan: {error}")


def main() -> None:
    action = sys.argv[1] if len(sys.argv) > 1 else "info"
    if action == "dlq":
        dlq()
    elif action in ("info", "strict"):
        es = es_client()
        info(es) if action == "info" else strict(es)
    else:
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
