"""Elasticsearch Query DSL used by the dashboard.

Every chart is one search request with aggregations, so the counting happens
inside Elasticsearch (doc values), not in Python. The bodies are shown in the
app under "Query Elasticsearch" so they can be explained in the demo.
"""
import pandas as pd

# Sub-aggregations reused for every bucket (month, segment, country, ...).
METRIC_AGGS = {
    "labeled": {"filter": {"exists": {"field": "is_canceled"}}},
    "canceled": {"filter": {"term": {"is_canceled": True}}},
    "avg_adr": {"avg": {"field": "adr"}},
    "realized": {
        "filter": {"term": {"is_canceled": False}},
        "aggs": {
            "revenue": {"sum": {"field": "est_revenue"}},
            "room_nights": {"sum": {"field": "total_nights"}},
        },
    },
}

# Inside multi-bucket aggregations (months, segments, countries, ...) the cancellation rate is
# computed by Elasticsearch itself with a bucket_script pipeline aggregation.
CANCEL_RATE_SCRIPT = {
    "bucket_script": {
        "buckets_path": {"canceled": "canceled>_count", "labeled": "labeled>_count"},
        "script": "params.labeled > 0 ? params.canceled / params.labeled : null",
    }
}
BUCKET_METRIC_AGGS = {**METRIC_AGGS, "cancel_rate": CANCEL_RATE_SCRIPT}

LEAD_TIME_RANGES = [
    ("0-7 hari", 0, 8), ("8-30 hari", 8, 31), ("31-90 hari", 31, 91),
    ("91-180 hari", 91, 181), ("181-365 hari", 181, 366), ("> 365 hari", 366, None),
]


def metrics(bucket: dict, doc_count: int | None = None) -> dict:
    """Read METRIC_AGGS from one bucket (or from the top-level aggregations).

    Uses the bucket_script result when Elasticsearch computed it (multi-bucket aggs);
    at the top level, where pipeline aggs are not allowed, it divides in Python.
    """
    labeled = bucket["labeled"]["doc_count"]
    canceled = bucket["canceled"]["doc_count"]
    if "cancel_rate" in bucket:
        rate = bucket["cancel_rate"].get("value")
    else:
        rate = canceled / labeled if labeled else None
    out = {
        "bookings": bucket.get("doc_count", doc_count) if doc_count is None else doc_count,
        "labeled": labeled,
        "canceled": canceled,
        "cancel_rate": rate,
        "avg_adr": bucket["avg_adr"]["value"],
        "revenue": bucket["realized"]["revenue"]["value"],
        "room_nights": bucket["realized"]["room_nights"]["value"],
    }
    if "adr_pct" in bucket:
        values = bucket["adr_pct"]["values"]
        out.update(adr_p25=values.get("25.0"), adr_p50=values.get("50.0"), adr_p75=values.get("75.0"))
    return out


def buckets_frame(buckets: list[dict], key: str = "key", label=None) -> pd.DataFrame:
    rows = []
    for b in buckets:
        row = {"key": b.get("key_as_string", b[key]) if key == "key" else b[key]}
        row["label"] = label(row["key"]) if label else row["key"]
        row.update(metrics(b))
        rows.append(row)
    return pd.DataFrame(rows)


# ---- request bodies -----------------------------------------------------------------

def kpi(q: dict) -> dict:
    return {
        "size": 0, "track_total_hits": True, "query": q,
        "aggs": {
            **METRIC_AGGS,
            "per_hotel": {"terms": {"field": "hotel", "size": 5}, "aggs": BUCKET_METRIC_AGGS},
            "per_month": {
                "date_histogram": {"field": "arrival_date", "calendar_interval": "month", "format": "yyyy-MM"},
                "aggs": {"canceled": METRIC_AGGS["canceled"]},
            },
        },
    }


def monthly(q: dict) -> dict:
    return {
        "size": 0, "query": q,
        "aggs": {"per_month": {
            "date_histogram": {"field": "arrival_date", "calendar_interval": "month", "format": "yyyy-MM"},
            "aggs": BUCKET_METRIC_AGGS,
        }},
    }


def seasonality(q: dict) -> dict:
    return {
        "size": 0, "query": q,
        "aggs": {"per_calendar_month": {
            "terms": {"field": "arrival_month", "size": 12, "order": {"_key": "asc"}},
            "aggs": BUCKET_METRIC_AGGS,
        }},
    }


def by_terms(q: dict, field: str, size: int = 20) -> dict:
    return {
        "size": 0, "query": q,
        "aggs": {"groups": {"terms": {"field": field, "size": size}, "aggs": {
            **BUCKET_METRIC_AGGS,
            "adr_pct": {"percentiles": {"field": "adr", "percents": [25, 50, 75]}},
        }}},
    }


def by_lead_time(q: dict) -> dict:
    ranges = []
    for label, lo, hi in LEAD_TIME_RANGES:
        r = {"key": label, "from": lo}
        if hi is not None:
            r["to"] = hi
        ranges.append(r)
    return {
        "size": 0, "query": q,
        "aggs": {"groups": {"range": {"field": "lead_time", "ranges": ranges}, "aggs": BUCKET_METRIC_AGGS}},
    }


def lead_time_clause(label: str) -> dict:
    for name, lo, hi in LEAD_TIME_RANGES:
        if name == label:
            rng = {"gte": lo}
            if hi is not None:
                rng["lt"] = hi
            return {"range": {"lead_time": rng}}
    raise KeyError(label)


def by_country(q: dict) -> dict:
    return {
        "size": 0, "query": q,
        "aggs": {"groups": {"terms": {"field": "country", "size": 250}, "aggs": BUCKET_METRIC_AGGS}},
    }


def booking_list(q: dict, page: int, size: int, sort: list | None = None) -> dict:
    return {
        "query": q, "from": page * size, "size": size, "track_total_hits": True,
        "sort": sort or [{"arrival_date": "desc"}, {"booking_id": "asc"}],
    }


def month_clause(month: str) -> dict:
    """'2016-07' -> every arrival in that month."""
    return {"range": {"arrival_date": {"gte": f"{month}-01", "lt": f"{month}-01||+1M", "format": "yyyy-MM-dd"}}}
