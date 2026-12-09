"""Remove every stream booking so the replay can start again from the first booking.

Run with (three steps, the producer must be stopped first):
  docker compose stop producer
  docker compose run --rm producer python -m streaming.reset_stream
  docker compose start producer

The script first waits until the consumer has written the last messages still in Kafka
(the number of stream documents stops changing), then deletes the stream documents with
_delete_by_query. Historical documents are untouched. If the number keeps growing, the
producer is still running and nothing is deleted.
"""
import sys
import time

from common import config
from common.es import es_client, wait_for_es

STREAM = {"term": {"source": "stream"}}


def log(msg: str) -> None:
    print(f"[reset] {msg}", flush=True)


def stream_count(es) -> int:
    es.indices.refresh(index=config.ES_INDEX)
    return es.count(index=config.ES_INDEX, query=STREAM)["count"]


def wait_until_quiet(es, quiet: int = 6, timeout: int = 60) -> bool:
    """True once the stream count has not changed for `quiet` seconds."""
    last, changed_at, started = stream_count(es), time.time(), time.time()
    while time.time() - started < timeout:
        time.sleep(1)
        now = stream_count(es)
        if now != last:
            last, changed_at = now, time.time()
        elif time.time() - changed_at >= quiet:
            return True
    return False


def main() -> None:
    es = es_client()
    wait_for_es(es)
    log("Menunggu consumer selesai menulis pesan terakhir...")
    if not wait_until_quiet(es):
        log("Jumlah booking stream masih terus bertambah: producer masih berjalan. "
            "Jalankan dulu: docker compose stop producer")
        sys.exit(1)
    res = es.delete_by_query(index=config.ES_INDEX, query=STREAM, refresh=True, conflicts="proceed")
    log(f"{res['deleted']} dokumen stream dihapus. Lanjutkan dengan: docker compose start producer")


if __name__ == "__main__":
    main()
