"""Gmail OAuth token load/refresh via S3 (Lambda headless mode)."""

from __future__ import annotations

import json
import logging

import boto3
from botocore.exceptions import ClientError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

from services.mailback.config import S3_BUCKET_NAME, S3_TOKEN_KEY, SCOPES

logger = logging.getLogger(__name__)


def _s3_client():
    return boto3.client("s3")


def load_credentials_from_s3() -> Credentials:
    """Load Gmail token from S3; refresh and persist if expired."""
    if not S3_BUCKET_NAME:
        raise RuntimeError("S3_BUCKET_NAME is not set")

    s3 = _s3_client()
    try:
        obj = s3.get_object(Bucket=S3_BUCKET_NAME, Key=S3_TOKEN_KEY)
        token_data = json.loads(obj["Body"].read().decode("utf-8"))
        creds = Credentials.from_authorized_user_info(token_data, SCOPES)
        logger.info("Gmail token loaded from s3://%s/%s", S3_BUCKET_NAME, S3_TOKEN_KEY)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "NoSuchKey":
            raise FileNotFoundError(
                f"Token file '{S3_TOKEN_KEY}' missing from S3 bucket '{S3_BUCKET_NAME}'. "
                "Run OAuth locally once, then: "
                f"aws s3 cp config/tokens/gmail.json s3://{S3_BUCKET_NAME}/{S3_TOKEN_KEY}"
            ) from exc
        raise

    if creds and creds.expired and creds.refresh_token:
        logger.info("Refreshing expired Gmail token")
        creds.refresh(Request())
        save_credentials_to_s3(creds)

    if not creds or not creds.valid:
        raise RuntimeError(
            "Gmail credentials from S3 are invalid. Re-upload token after local OAuth."
        )

    return creds


def save_credentials_to_s3(creds: Credentials) -> None:
    if not S3_BUCKET_NAME:
        raise RuntimeError("S3_BUCKET_NAME is not set")
    _s3_client().put_object(
        Bucket=S3_BUCKET_NAME,
        Key=S3_TOKEN_KEY,
        Body=creds.to_json(),
        ContentType="application/json",
    )
    logger.info("Refreshed Gmail token saved to s3://%s/%s", S3_BUCKET_NAME, S3_TOKEN_KEY)
