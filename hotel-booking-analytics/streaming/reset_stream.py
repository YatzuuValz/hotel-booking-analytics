"""Remove every stream booking so the replay can start again from the first booking.

Run with:  docker compose run --rm producer python -m streaming.reset_stream
then:      docker compose restart producer

Uses _delete_by_query: historical documents are untouched.
"""
from common import config
from common.es import es_client, wait_for_es


def main() -> None:
    es = es_client()
    wait_for_es(es)
    res = es.delete_by_query(index=config.ES_INDEX, query={"term": {"source": "stream"}},
                             refresh=True, conflicts="proceed")
    print(f"[reset] {res['deleted']} dokumen stream dihapus. Jalankan: docker compose restart producer", flush=True)


if __name__ == "__main__":
    main()
