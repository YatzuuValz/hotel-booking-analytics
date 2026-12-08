"""Cleaning and derived columns, written once and used by BOTH paths:

* etl/run_etl.py   -> the whole CSV (batch)
* streaming/consumer.py -> one booking at a time (stream)

Using one function keeps the batch data and the scored stream data
consistent, so the model sees the same features in both paths.
"""
import math

import numpy as np
import pandas as pd

MONTHS = {
    name: i
    for i, name in enumerate(
        ["January", "February", "March", "April", "May", "June", "July",
         "August", "September", "October", "November", "December"],
        start=1,
    )
}

# Codes in the dataset that are not ISO 3166-1 alpha-3 (Plotly maps need alpha-3).
COUNTRY_FIXES = {"CN": "CHN", "TMP": "TLS"}

ADR_MAX = 1000.0  # one booking has adr = 5400; anything above this is treated as an error

# Known only after the booking is made. The producer never sends them,
# and the model never uses them (data leakage).
OUTCOME_COLUMNS = ["is_canceled", "reservation_status", "reservation_status_date"]
# Also unknown at booking time: the room actually given, later changes, and parking
# (recorded at check-in; no cancelled booking ever has it).
POST_BOOKING_COLUMNS = OUTCOME_COLUMNS + ["assigned_room_type", "booking_changes", "required_car_parking_spaces"]

# Every booking (batch row or Kafka message) must have these, otherwise it is rejected.
REQUIRED_COLUMNS = [
    "hotel", "lead_time", "arrival_date_year", "arrival_date_month", "arrival_date_week_number",
    "arrival_date_day_of_month", "stays_in_weekend_nights", "stays_in_week_nights", "adults", "children",
    "babies", "meal", "country", "market_segment", "distribution_channel", "is_repeated_guest",
    "previous_cancellations", "previous_bookings_not_canceled", "reserved_room_type", "deposit_type",
    "agent", "company", "days_in_waiting_list", "customer_type", "adr", "total_of_special_requests",
]

INT_COLUMNS = [
    "lead_time", "arrival_date_year", "arrival_date_week_number", "arrival_date_day_of_month",
    "stays_in_weekend_nights", "stays_in_week_nights", "adults", "children", "babies",
    "previous_cancellations", "previous_bookings_not_canceled", "booking_changes",
    "days_in_waiting_list", "required_car_parking_spaces", "total_of_special_requests",
]
CATEGORY_COLUMNS = [
    "hotel", "meal", "market_segment", "distribution_channel", "reserved_room_type",
    "assigned_room_type", "deposit_type", "customer_type", "reservation_status",
]
_MISSING_TEXT = {"", "NULL", "NA", "N/A", "NAN", "NONE", "UNDEFINED_NULL"}


def _is_missing(value) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    try:
        if pd.isna(value):
            return True
    except (TypeError, ValueError):
        pass
    return str(value).strip().upper() in _MISSING_TEXT


def _text(series: pd.Series, missing: str) -> pd.Series:
    return series.astype("object").map(lambda v: missing if _is_missing(v) else str(v).strip())


def _id_text(value) -> str:
    """agent / company: '9', 9 and 9.0 all become '9'; missing becomes 'None' (no agent)."""
    if _is_missing(value):
        return "None"
    try:
        return str(int(float(value)))
    except (TypeError, ValueError):
        return str(value).strip()


def _month_number(value) -> int:
    if _is_missing(value):
        return 0
    text = str(value).strip()
    if text.isdigit():
        return int(text)
    return MONTHS.get(text.capitalize(), 0)


def assign_booking_ids(raw: pd.DataFrame) -> pd.DataFrame:
    """Stable id from the CSV row number (one counter for both hotels).

    The CSV lists Resort Hotel first, so the ids are RH-000001 .. RH-040060 and then
    CH-040061 .. CH-119390. Example: RH-000123, CH-064910.
    """
    raw = raw.copy()
    prefix = np.where(raw["hotel"].astype(str).str.startswith("City"), "CH", "RH")
    raw["booking_id"] = [f"{p}-{i:06d}" for p, i in zip(prefix, range(1, len(raw) + 1))]
    return raw


def transform(df: pd.DataFrame, drop_invalid: bool = True) -> pd.DataFrame:
    """Clean raw rows and add derived columns.

    Works on the full CSV and on a one-row frame built from a Kafka message.
    Columns in POST_BOOKING_COLUMNS are optional (stream messages do not have them).
    Raises ValueError when a required column is missing.
    """
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"kolom wajib tidak ada: {missing}")
    df = df.copy()

    # --- numbers -----------------------------------------------------------
    for col in INT_COLUMNS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype("int64")
    df["adr"] = pd.to_numeric(df["adr"], errors="coerce").astype("float64")

    # --- categories ----------------------------------------------------------
    for col in CATEGORY_COLUMNS:
        if col in df.columns:
            df[col] = _text(df[col], "Unknown")
    df["meal"] = df["meal"].replace({"Undefined": "SC"})  # both mean "no meal package"
    df["country"] = _text(df["country"], "Unknown").replace(COUNTRY_FIXES)
    df["agent"] = df["agent"].astype("object").map(_id_text)
    df["company"] = df["company"].astype("object").map(_id_text)
    df["is_repeated_guest"] = pd.to_numeric(df["is_repeated_guest"], errors="coerce").fillna(0).astype(int).astype(bool)

    # --- dates -----------------------------------------------------------------
    df["arrival_year"] = df["arrival_date_year"]
    df["arrival_month"] = df["arrival_date_month"].map(_month_number).astype("int64")
    df["arrival_week"] = df["arrival_date_week_number"]
    df["arrival_date"] = pd.to_datetime(
        pd.DataFrame({
            "year": df["arrival_date_year"],
            "month": df["arrival_month"],
            "day": df["arrival_date_day_of_month"],
        }),
        errors="coerce",
    )
    df["booking_date"] = df["arrival_date"] - pd.to_timedelta(df["lead_time"], unit="D")

    # --- derived numbers ---------------------------------------------------------
    df["total_nights"] = df["stays_in_weekend_nights"] + df["stays_in_week_nights"]
    df["total_guests"] = df["adults"] + df["children"] + df["babies"]

    # --- outcome (historical data only) -----------------------------------------
    if "is_canceled" in df.columns:
        df["is_canceled"] = pd.to_numeric(df["is_canceled"], errors="coerce").fillna(0).astype(int).astype(bool)
        revenue = (df["adr"] * df["total_nights"]).round(2)
        df["est_revenue"] = revenue.where(~df["is_canceled"])
    if "reservation_status_date" in df.columns:
        df["reservation_status_date"] = pd.to_datetime(
            df["reservation_status_date"], errors="coerce", format="mixed"
        )

    if drop_invalid:
        valid = (
            (df["total_guests"] > 0)
            & df["adr"].notna()
            & (df["adr"] >= 0)
            & (df["adr"] <= ADR_MAX)
            & df["arrival_date"].notna()
        )
        df = df[valid]

    return df.reset_index(drop=True)


def _to_python(value, as_date: bool = False):
    if _is_missing(value) and not isinstance(value, str):
        return None
    if isinstance(value, pd.Timestamp):
        return value.strftime("%Y-%m-%d") if as_date else value.isoformat()
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return round(float(value), 4)
    return value


DATE_FIELDS = {"arrival_date", "booking_date", "reservation_status_date"}


def to_documents(df: pd.DataFrame, fields: list[str]):
    """Turn transformed rows into Elasticsearch documents (only mapped fields, no NaN)."""
    present = [f for f in fields if f in df.columns]
    for record in df[present].to_dict("records"):
        doc = {}
        for key, value in record.items():
            value = _to_python(value, as_date=key in DATE_FIELDS)
            if value is not None:
                doc[key] = value
        yield doc
