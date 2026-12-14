"""Settings shared by every service, read from environment variables.

The defaults point at localhost so scripts can also be run outside Docker
(with the ports published by docker-compose.yml).
"""
import os


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


# Elasticsearch (main NoSQL database)
ES_URL = _env("ES_URL", "http://localhost:9200")
ES_INDEX = _env("ES_INDEX", "hotel-bookings")

# S3-compatible storage for staging (RustFS in docker-compose; MinIO, SeaweedFS or AWS S3 also work)
S3_ENDPOINT = _env("S3_ENDPOINT", "http://localhost:9000")
S3_ACCESS_KEY = _env("S3_ACCESS_KEY", "rustfsadmin")
S3_SECRET_KEY = _env("S3_SECRET_KEY", "rustfsadmin")
BUCKET_RAW = _env("BUCKET_RAW", "raw")
BUCKET_CLEAN = _env("BUCKET_CLEAN", "clean")
BUCKET_MODELS = _env("BUCKET_MODELS", "models")

# Object keys inside the buckets
RAW_KEY = "hotel_bookings.csv"
HISTORICAL_KEY = "historical.parquet"      # clean, batch part (90%)
REPLAY_KEY = "replay.parquet"              # clean, stream part with labels (evaluation only)
REPLAY_QUEUE_KEY = "replay_queue.parquet"  # raw booking-time columns the producer sends
ETL_SUMMARY_KEY = "etl_summary.json"
MODEL_KEY = "cancel_model.joblib"
MODEL_META_KEY = "model_metadata.json"

# Kafka (streaming)
KAFKA_BOOTSTRAP = _env("KAFKA_BOOTSTRAP", "localhost:29092")
KAFKA_TOPIC = _env("KAFKA_TOPIC", "new-bookings")
KAFKA_GROUP = _env("KAFKA_GROUP", "risk-scorer")

# ETL
DATA_PATH = _env("DATA_PATH", "data/hotel_bookings.csv")
REPLAY_FRACTION = float(_env("REPLAY_FRACTION", "0.10"))
FORCE_RELOAD = _env("FORCE_RELOAD", "0") == "1"    # rebuild the index (and retrain)
FORCE_RETRAIN = _env("FORCE_RETRAIN", "0") == "1"  # retrain the model only

# Streaming speed
STREAM_DELAY_MIN = float(_env("STREAM_DELAY_MIN", "1"))
STREAM_DELAY_MAX = float(_env("STREAM_DELAY_MAX", "2"))
REPLAY_LIMIT = int(_env("REPLAY_LIMIT", "0"))  # 0 = send everything
REPLAY_RESUME = _env("REPLAY_RESUME", "1") == "1"

# Risk levels (starting points, checked on validation data by train_model.py)
RISK_MEDIUM = float(_env("RISK_MEDIUM", "") or "0.4")  # empty value in compose = default
RISK_HIGH = float(_env("RISK_HIGH", "") or "0.7")
# Score at or above this counts as "predicted to cancel" when precision, recall, F1 and the
# confusion matrix are computed. Low on purpose: only about 29% of bookings cancel, and a missed
# cancellation costs the hotel more than an extra confirmation call (recall over precision).
DECISION_THRESHOLD = float(_env("DECISION_THRESHOLD", "") or "0.23")
