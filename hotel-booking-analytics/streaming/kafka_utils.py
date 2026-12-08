"""Kafka helpers: wait for the broker and make sure the topic exists."""
import time

from confluent_kafka import KafkaException
from confluent_kafka.admin import AdminClient, NewTopic

from common import config


def wait_for_kafka(timeout: int = 180) -> AdminClient:
    admin = AdminClient({"bootstrap.servers": config.KAFKA_BOOTSTRAP})
    deadline = time.time() + timeout
    while True:
        try:
            admin.list_topics(timeout=5)
            return admin
        except KafkaException as exc:
            if time.time() > deadline:
                raise RuntimeError(f"Kafka tidak bisa dihubungi: {exc}") from exc
            print("Menunggu Kafka siap...", flush=True)
            time.sleep(3)


def ensure_topic(admin: AdminClient, topic: str) -> None:
    if topic in admin.list_topics(timeout=10).topics:
        return
    futures = admin.create_topics([NewTopic(topic, num_partitions=1, replication_factor=1)])
    for future in futures.values():
        try:
            future.result()
        except KafkaException as exc:
            if "TOPIC_ALREADY_EXISTS" not in str(exc):
                raise
