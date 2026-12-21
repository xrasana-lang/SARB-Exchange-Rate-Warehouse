"""Helpers for storing raw API responses as objects in S3-compatible storage.

Key layout: raw/sarb/<series_code>/<yyyy>/<mm>/<dd>/<load_id>.json
The date is the load date; the load_id makes every key unique, so a rerun can
never overwrite an earlier object.
"""

import os
import re
from datetime import date
from uuid import UUID

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

KEY_PREFIX = "raw/sarb"

# Letters and digits only: a "/" or ".." would silently add folder levels.
SERIES_CODE_PATTERN = re.compile(r"[A-Za-z0-9]+")


def build_object_key(series_code: str, load_date: date, load_id: UUID | str) -> str:
    """Return the object key for one series' response in one load. Pure."""
    if not SERIES_CODE_PATTERN.fullmatch(series_code):
        raise ValueError(f"Invalid series code for an object key: {series_code!r}")
    return f"{KEY_PREFIX}/{series_code}/{load_date:%Y/%m/%d}/{load_id}.json"


DEFAULT_REGION = "us-east-1"
MISSING_BUCKET_CODES = {"404", "NoSuchBucket", "NotFound"}


def client_settings(env) -> dict:
    """Turn S3_* settings into boto3.client keyword arguments. Pure.

    S3_ENDPOINT_URL set: a local S3-compatible server, so use path-style
    addressing and only add checksums when required. Not set: real AWS.
    No keys set: boto3 finds credentials itself (for example an IAM role).
    """
    settings = {
        "service_name": "s3",
        "region_name": env.get("S3_REGION") or DEFAULT_REGION,
    }
    endpoint = env.get("S3_ENDPOINT_URL")
    if endpoint:
        settings["endpoint_url"] = endpoint
        settings["config"] = Config(
            s3={"addressing_style": "path"},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        )
    access_key = env.get("S3_ACCESS_KEY")
    secret_key = env.get("S3_SECRET_KEY")
    if bool(access_key) != bool(secret_key):
        raise ValueError("Set both S3_ACCESS_KEY and S3_SECRET_KEY, or neither")
    if access_key:
        settings["aws_access_key_id"] = access_key
        settings["aws_secret_access_key"] = secret_key
    return settings


def make_client(env=None):
    """Build a boto3 S3 client from the environment (or a given mapping)."""
    return boto3.client(**client_settings(os.environ if env is None else env))


def ensure_bucket(client, bucket: str, region: str) -> bool:
    """Create the bucket if it is missing. True if created, False if it existed.

    Only a "not found" answer leads to creation; any other error (for example
    403 Forbidden) is raised, so a permission problem is never hidden.
    """
    try:
        client.head_bucket(Bucket=bucket)
        return False
    except ClientError as error:
        code = str(error.response.get("Error", {}).get("Code", ""))
        if code not in MISSING_BUCKET_CODES:
            raise
    kwargs = {"Bucket": bucket}
    if region != DEFAULT_REGION:
        kwargs["CreateBucketConfiguration"] = {"LocationConstraint": region}
    client.create_bucket(**kwargs)
    return True


def upload_response(client, bucket: str, key: str, body: str) -> None:
    """Store one API response, exactly as received, as a JSON object."""
    client.put_object(
        Bucket=bucket,
        Key=key,
        Body=body.encode("utf-8"),
        ContentType="application/json",
    )
