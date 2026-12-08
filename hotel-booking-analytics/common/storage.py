"""Small helpers around boto3 for the S3-compatible staging storage (RustFS, MinIO, ...).

Only the plain S3 API is used, so the storage can be swapped for MinIO, SeaweedFS,
Garage, RustFS or AWS S3 by changing S3_ENDPOINT.
"""
import io
import json
import time

import boto3
import pandas as pd
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError

from common import config


def s3_client():
    return boto3.client(
        "s3",
        endpoint_url=config.S3_ENDPOINT,
        aws_access_key_id=config.S3_ACCESS_KEY,
        aws_secret_access_key=config.S3_SECRET_KEY,
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def wait_for_s3(client, timeout: int = 180) -> None:
    deadline = time.time() + timeout
    while True:
        try:
            client.list_buckets()
            return
        except (BotoCoreError, ClientError) as exc:
            if time.time() > deadline:
                raise RuntimeError(f"Storage S3 tidak bisa dihubungi: {exc}") from exc
            print("Menunggu storage S3 siap...", flush=True)
            time.sleep(3)


def ensure_bucket(client, bucket: str) -> None:
    try:
        client.head_bucket(Bucket=bucket)
    except ClientError:
        client.create_bucket(Bucket=bucket)


def exists(client, bucket: str, key: str) -> bool:
    try:
        client.head_object(Bucket=bucket, Key=key)
        return True
    except ClientError:
        return False


def put_bytes(client, bucket: str, key: str, data: bytes) -> None:
    client.put_object(Bucket=bucket, Key=key, Body=data)


def get_bytes(client, bucket: str, key: str) -> bytes:
    return client.get_object(Bucket=bucket, Key=key)["Body"].read()


def put_parquet(client, bucket: str, key: str, df: pd.DataFrame) -> None:
    buf = io.BytesIO()
    df.to_parquet(buf, index=False)
    put_bytes(client, bucket, key, buf.getvalue())


def get_parquet(client, bucket: str, key: str) -> pd.DataFrame:
    return pd.read_parquet(io.BytesIO(get_bytes(client, bucket, key)))


def put_json(client, bucket: str, key: str, obj) -> None:
    put_bytes(client, bucket, key, json.dumps(obj, indent=2, default=str).encode("utf-8"))


def get_json(client, bucket: str, key: str):
    return json.loads(get_bytes(client, bucket, key))


def wait_for_object(client, bucket: str, key: str, timeout: int = 3600) -> None:
    deadline = time.time() + timeout
    while not exists(client, bucket, key):
        if time.time() > deadline:
            raise RuntimeError(f"{bucket}/{key} tidak muncul di storage")
        print(f"Menunggu {bucket}/{key} dibuat oleh service etl...", flush=True)
        time.sleep(5)
