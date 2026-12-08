"""Model features, shared by train_model.py and the stream consumer.

Only information known when the booking is made. Never used (data leakage):
is_canceled, reservation_status, reservation_status_date, assigned_room_type, booking_changes,
and required_car_parking_spaces (recorded at check-in: 0 of 7,416 bookings with parking were cancelled).
"""
import pandas as pd

CATEGORICAL = [
    "hotel", "arrival_month", "meal", "country", "market_segment", "distribution_channel",
    "reserved_room_type", "deposit_type", "customer_type",
]
NUMERIC = [
    "lead_time", "arrival_week", "total_nights", "adults", "children", "babies",
    "is_repeated_guest", "previous_cancellations", "previous_bookings_not_canceled", "adr",
    "days_in_waiting_list", "total_of_special_requests",
]
LEAKAGE_COLUMNS = [
    "is_canceled", "reservation_status", "reservation_status_date", "assigned_room_type",
    "booking_changes", "required_car_parking_spaces",
]
FEATURES = CATEGORICAL + NUMERIC


def feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Take transformed rows (etl.transform.transform) and return model input."""
    X = df[FEATURES].copy()
    for col in CATEGORICAL:
        X[col] = X[col].astype(str)
    for col in NUMERIC:
        X[col] = pd.to_numeric(X[col], errors="coerce").fillna(0).astype(float)
    return X


def risk_level(score: float, medium: float, high: float) -> str:
    if score >= high:
        return "Tinggi"
    if score >= medium:
        return "Sedang"
    return "Rendah"
