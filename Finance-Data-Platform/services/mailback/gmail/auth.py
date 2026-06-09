"""Google OAuth2 for Gmail API (local file or S3 token cache)."""

from __future__ import annotations

import os

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

from services.mailback.config import (
    CLIENT_SECRET_FILE,
    S3_BUCKET_NAME,
    SCOPES,
    TOKEN_FILE,
)


def authenticate_local() -> Credentials:
    """
    Authenticate with Gmail using the local token file only.

    Uses config/tokens/gmail.json; refreshes or opens a browser on first run.
    Ignores S3_BUCKET_NAME so local scripts do not hit AWS.
    """
    creds = None

    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            print("🔄 Refreshing expired token...")
            creds.refresh(Request())
        else:
            if not os.path.exists(CLIENT_SECRET_FILE):
                raise FileNotFoundError(
                    f"Gmail client secret not found: {CLIENT_SECRET_FILE}\n"
                    "Place client_secret*.json in config/ or set GMAIL_CLIENT_SECRET_FILE."
                )

            print("🌐 Opening browser for Google sign-in...")
            flow = InstalledAppFlow.from_client_secrets_file(
                CLIENT_SECRET_FILE, SCOPES
            )
            creds = flow.run_local_server(port=0)

        os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
        with open(TOKEN_FILE, "w") as f:
            f.write(creds.to_json())
        print("✅ Token saved for future use.\n")

    return creds


def authenticate() -> Credentials:
    """
    Authenticate with Gmail using OAuth2 and return credentials.

    Local (default): cached token in config/tokens/gmail.json; browser on first run.
    Lambda: when S3_BUCKET_NAME is set, load/refresh token from S3 (no browser).
    """
    if S3_BUCKET_NAME:
        from services.mailback.aws.s3_token import load_credentials_from_s3

        return load_credentials_from_s3()

    return authenticate_local()
