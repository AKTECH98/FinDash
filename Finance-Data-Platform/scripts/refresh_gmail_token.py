#!/usr/bin/env python3
"""
Refresh Gmail OAuth token for local runs and AWS Lambda (S3).

Lambda loads the token from s3://$S3_BUCKET_NAME/$S3_TOKEN_KEY (default
config/token.json). Run this script on your machine when Lambda fails with
auth errors (expired token, invalid_grant, missing refresh_token).

Examples:
  python scripts/refresh_gmail_token.py --s3
  python scripts/refresh_gmail_token.py --local --upload
  python scripts/refresh_gmail_token.py --oauth --upload
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow


def _refresh_creds(creds: Credentials, *, force: bool) -> Credentials:
    if not creds.refresh_token:
        raise RuntimeError(
            "Token has no refresh_token. Re-authenticate with --oauth."
        )
    if force or creds.expired or not creds.valid:
        print("Refreshing access token with Google...")
        creds.refresh(Request())
    else:
        print("Token is already valid (use --force to refresh anyway).")
    return creds


def _load_local_creds() -> Credentials | None:
    from services.mailback.config import SCOPES, TOKEN_FILE

    path = Path(TOKEN_FILE)
    if not path.is_file():
        return None
    return Credentials.from_authorized_user_file(str(path), SCOPES)


def _save_local(creds: Credentials) -> Path:
    from services.mailback.config import TOKEN_FILE

    path = Path(TOKEN_FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(creds.to_json(), encoding="utf-8")
    print(f"Saved local token: {path}")
    return path


def _run_oauth() -> Credentials:
    from services.mailback.config import CLIENT_SECRET_FILE, SCOPES

    secret = Path(CLIENT_SECRET_FILE)
    if not secret.is_file():
        raise FileNotFoundError(
            f"Gmail client secret not found: {secret}\n"
            "Place client_secret*.json in config/ or set GMAIL_CLIENT_SECRET_FILE."
        )
    print("Opening browser for Google sign-in...")
    flow = InstalledAppFlow.from_client_secrets_file(str(secret), SCOPES)
    creds = flow.run_local_server(port=0)
    return creds


def _refresh_local(*, force: bool, oauth: bool) -> Credentials:
    if oauth:
        creds = _run_oauth()
        _save_local(creds)
        return creds

    creds = _load_local_creds()
    if creds is None:
        raise FileNotFoundError(
            "No local token at config/tokens/gmail.json. "
            "Run once with --oauth or complete local pipeline OAuth."
        )
    creds = _refresh_creds(creds, force=force)
    _save_local(creds)
    return creds


def _refresh_s3(*, force: bool) -> Credentials:
    from services.mailback.aws.s3_token import load_credentials_from_s3, save_credentials_to_s3
    from services.mailback.config import S3_BUCKET_NAME, S3_TOKEN_KEY

    if not S3_BUCKET_NAME:
        raise RuntimeError(
            "S3_BUCKET_NAME is not set. Add it to config/.env for --s3 / --upload."
        )

    # Temporarily bypass auto-refresh inside load if we want --force on a still-valid token
    if force:
        import boto3

        from services.mailback.config import SCOPES

        s3 = boto3.client("s3")
        obj = s3.get_object(Bucket=S3_BUCKET_NAME, Key=S3_TOKEN_KEY)
        token_data = json.loads(obj["Body"].read().decode("utf-8"))
        creds = Credentials.from_authorized_user_info(token_data, SCOPES)
        creds = _refresh_creds(creds, force=True)
        save_credentials_to_s3(creds)
        print(f"Uploaded refreshed token to s3://{S3_BUCKET_NAME}/{S3_TOKEN_KEY}")
        return creds

    creds = load_credentials_from_s3()
    print(f"S3 token OK at s3://{S3_BUCKET_NAME}/{S3_TOKEN_KEY}")
    return creds


def _upload_local_to_s3(creds: Credentials) -> None:
    from services.mailback.aws.s3_token import save_credentials_to_s3
    from services.mailback.config import S3_BUCKET_NAME, S3_TOKEN_KEY

    if not S3_BUCKET_NAME:
        raise RuntimeError("S3_BUCKET_NAME is not set; cannot --upload.")
    save_credentials_to_s3(creds)
    print(f"Uploaded token to s3://{S3_BUCKET_NAME}/{S3_TOKEN_KEY}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--local",
        action="store_true",
        help="Refresh config/tokens/gmail.json only (ignore S3)",
    )
    mode.add_argument(
        "--s3",
        action="store_true",
        help="Load token from S3, refresh if needed, save back to S3",
    )
    parser.add_argument(
        "--upload",
        action="store_true",
        help="After --local/--oauth, push token to S3 (requires S3_BUCKET_NAME)",
    )
    parser.add_argument(
        "--oauth",
        action="store_true",
        help="Browser sign-in; writes new token locally (use with --upload for Lambda)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Call Google refresh even if access token still looks valid",
    )
    args = parser.parse_args()

    try:
        if args.s3:
            _refresh_s3(force=args.force)
            return 0

        if args.local or args.oauth:
            creds = _refresh_local(force=args.force, oauth=args.oauth)
        elif os.getenv("S3_BUCKET_NAME", "").strip():
            creds = _refresh_s3(force=args.force)
        else:
            creds = _refresh_local(force=args.force, oauth=False)

        if args.upload:
            _upload_local_to_s3(creds)

        return 0
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(
            "\nIf refresh failed with invalid_grant, run:\n"
            "  python scripts/refresh_gmail_token.py --oauth --upload",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
