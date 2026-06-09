> **Current deployment:** Lambda downloads Gmail attachments to S3 (catalog skip, `.zip.meta.json` sidecars, timestamped `_runs/<timestamp>.json` manifests). Local sync + extract builds `reports.db`. See [aws_lambda_setup_guide.md](aws_lambda_setup_guide.md) and [aws_mailback_runbook.md](aws_mailback_runbook.md).
>
> **Historical blueprint:** The sections below describe the original migration plan (SQLite-on-S3, layers, in-Lambda extract). Some details are **superseded** — use the setup guide for what we run today.

---

# AWS Lambda Migration Blueprint: Mailback Service (historical)

This document provides a comprehensive refactoring and deployment guide to migrate the standalone **Mailback Service** pipeline (`Gmail Search` $\rightarrow$ `Filter` $\rightarrow$ `ProcessStage`) from a local machine environment to a serverless, **Always-Free tier** architecture on AWS.

---

## 1. Architectural Strategy: Local vs. Serverless AWS

AWS Lambda operates inside a completely stateless, read-only container environment with access to a temporary execution partition under `/tmp`. To preserve your current architecture layout without losing pipeline tracking data, we pivot state handling to **Amazon S3**:

```mermaid
flowchart TD
    subgraph S3 Bucket (Persistent Storage)
        db_s3[(database/reports.db)]
        token_s3[config/token.json]
        reports_s3([delivered_reports/])
    end

    subgraph AWS Lambda /tmp (Ephemeral Compute)
        direction LR
        init[1. Pull DB & Token] --> run[2. Execute build_pipeline] --> sync[3. Push DB, Token & Files]
    end

    S3_BUCKET_NAME --> init
    init -->|Local /tmp/mailback.db| run
    run -->|Process & Extract| sync
    sync --> db_s3
    sync --> token_s3
    sync --> reports_s3

```

### Core design rules (historical — see setup guide for current)

1. ~~**The SQLite Shift:**~~ **Current:** Lambda does not sync `reports.db`; metadata is in `.zip.meta.json` sidecars. Local extract writes `reports.db`.
2. **File paths override:** Downloads use `/tmp/downloads/` on Lambda (`MAILBACK_DOWNLOAD_DIR`).
3. ~~**External Dependencies via layers:**~~ **Current:** Single fat zip, zero layers (`scripts/package_lambda_linux.sh`).

---

## 2. Mandatory Codebase Changes

### Change 1: Dynamic Database & Download Paths

Locate where your database connection string and storage roots are initialized (typically inside `services/mailback/config.py` or `services/mailback/pipeline/runner.py`). Ensure they fall back to dynamic values or environment variables rather than hardcoded relative directories:

```python
# Refactor example inside your config configuration
import os
from pathlib import Path

# Fallback to Lambda's writable folder if executing in cloud
BASE_DOWNLOAD_DIR = os.environ.get("MAILBACK_DOWNLOAD_DIR", "data/mailback_aws/downloads/")
DATABASE_PATH = os.environ.get("MAILBACK_DB_PATH", "databases/mailback/mailback.db")

OUT_DIR = Path(BASE_DOWNLOAD_DIR)

```

### Change 2: Cloud-Optimized Gmail Authentication

Your local authentication flow triggers an interactive `flow.run_local_server()`, which blocks headless serverless runners. Modify your auth script to use `boto3` to fetch, validate, refresh, and save your credentials token over an S3 runtime connection:

```python
"""Google OAuth2 for Gmail API (token cached securely via Amazon S3)."""

import os
import json
import boto3
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

S3_BUCKET_NAME = os.environ.get("S3_BUCKET_NAME")
TOKEN_S3_KEY = "config/token.json"
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']

def authenticate() -> Credentials:
    """
    Serverless authentication for AWS Lambda.
    Loads the Gmail token from S3, refreshes it if expired, 
    and saves the refreshed token back to S3.
    """
    s3_client = boto3.client("s3")
    creds = None

    # 1. Pull token straight from S3 bucket storage
    try:
        s3_object = s3_client.get_object(Bucket=S3_BUCKET_NAME, Key=TOKEN_S3_KEY)
        token_data = json.loads(s3_object['Body'].read().decode('utf-8'))
        creds = Credentials.from_authorized_user_info(token_data, SCOPES)
        print("✅ Gmail token successfully retrieved from S3.")
    except s3_client.exceptions.NoSuchKey:
        raise FileNotFoundError(
            f"Token file '{TOKEN_S3_KEY}' missing from S3 bucket '{S3_BUCKET_NAME}'. "
            "Please run the authentication locally once and upload your token.json."
        )

    # 2. Silently refresh expired credentials without browser dependencies
    if creds and creds.expired and creds.refresh_token:
        print("🔄 Token expired. Refreshing OAuth2 session...")
        try:
            creds.refresh(Request())
            # Save the new version instantly back to S3 for tomorrow's run
            s3_client.put_object(
                Bucket=S3_BUCKET_NAME,
                Key=TOKEN_S3_KEY,
                Body=creds.to_json(),
                ContentType="application/json"
            )
            print("✅ Refreshed token updated successfully in S3.")
        except Exception as e:
            raise RuntimeError(f"Failed to auto-refresh and cache OAuth token: {str(e)}")

    return creds

```

### Change 3: Creating the Lambda Entry Point

The Lambda handler lives in [`services/AWS-Lambda-Service/lambda_function.py`](../services/AWS-Lambda-Service/lambda_function.py). Local work uses [`scripts/run_mailback.py`](../scripts/run_mailback.py) (S3 sync + extract).

```python
import os
import sys
from pathlib import Path
import boto3

# Match module search context with the Lambda task directory root
sys.path.append(os.path.abspath(os.path.dirname(__file__)))

from services.mailback.pipeline.runner import build_pipeline
from services.mailback.gmail.auth import authenticate

S3_BUCKET = os.environ.get("S3_BUCKET_NAME")
LOCAL_DB_PATH = "/tmp/mailback.db"
S3_DB_KEY = "database/mailback.db"
LOCAL_DOWNLOAD_DIR = "/tmp/downloads"

def sync_state_from_s3():
    """Download existing pipeline database tracker state."""
    s3 = boto3.client("s3")
    try:
        s3.download_file(S3_BUCKET, S3_DB_KEY, LOCAL_DB_PATH)
        print("✅ Synced latest SQLite database state down from S3.")
    except Exception:
        print("ℹ️ No remote database found in S3. Pipeline will initialize schema.")

def sync_state_to_s3():
    """Persist modified database state tracker back to cloud storage."""
    s3 = boto3.client("s3")
    if os.path.exists(LOCAL_DB_PATH):
        s3.upload_file(LOCAL_DB_PATH, S3_BUCKET, S3_DB_KEY)
        print("✅ Synced updated SQLite database state back to S3 storage.")

def upload_extracted_reports():
    """Traverse local temporary extraction folders and push assets to target S3 storage."""
    s3 = boto3.client("s3")
    root_path = Path(LOCAL_DOWNLOAD_DIR)
    if not root_path.exists():
        return

    print("📤 Uploading processed download targets to persistent S3 repository...")
    for file_path in root_path.rglob("*"):
        if file_path.is_file() and not file_path.name.endswith(".tmp"):
            # Constructs path target inside S3 bucket
            relative_key = f"delivered_reports/{file_path.name}"
            s3.upload_file(str(file_path), S3_BUCKET, relative_key)
            print(f" -> Copied: {relative_key}")

def lambda_handler(event, context):
    """Core entry loop mapped to AWS EventBridge Cloud Cron."""
    # Enforce runtime variables inside Lambda container env namespaces
    os.environ["MAILBACK_DB_PATH"] = LOCAL_DB_PATH
    os.environ["MAILBACK_DOWNLOAD_DIR"] = LOCAL_DOWNLOAD_DIR

    try:
        # Step 1: Synchronize tracking history
        sync_state_from_s3()

        # Step 2: Establish credentials
        creds = authenticate()

        # Step 3: Instantiate core processing pipeline stages
        pipeline = build_pipeline(
            credentials=creds,
            database_path=LOCAL_DB_PATH,
            download_dir=LOCAL_DOWNLOAD_DIR
        )

        # Step 4: Execute underlying fetch, filter, and extract cycle
        print("🚀 Executing Mailback Processing Loop...")
        pipeline.run()

        # Step 5: Relocate downloads out of temporary runtime space
        upload_extracted_reports()

        # Step 6: Backup tracking state changes for subsequent invocations
        sync_state_to_s3()

        return {
            "statusCode": 200,
            "body": "Mailback pipeline processing loop completed successfully."
        }

    except Exception as error:
        print(f"❌ Execution Fault Context: {str(error)}")
        return {
            "statusCode": 500,
            "body": f"Pipeline termination crash event: {str(error)}"
        }

```

---

## 3. Google API Developer Console Adjustments

To prevent your refresh tokens from self-destructing every 7 days, you must bypass Google's "Testing Mode" policy window:

1. Open the [Google Cloud Console](https://console.cloud.google.com/).
2. Navigate to **APIs & Services** $\rightarrow$ **OAuth consent screen**.
3. Under the **Publishing status** configuration section, click **PUBLISH APP**.
4. Confirm the promotion to **In Production**.
* *Note:* You do **not** need to complete or submit the formal Verification profile. Verification is only necessary if outside users access the web client. Your personal OAuth connection is unaffected by an unverified production status.



---

## 4. Step-by-Step AWS Infrastructure Deployment

### Step 1: Provision Your S3 Infrastructure

1. Open the Amazon S3 Console and select **Create bucket**.
2. Assign it a global name (e.g., `mailback-service-data-repository`).
3. Set the region selection strictly to **Asia Pacific (Mumbai) `ap-south-1**` to preserve geographical geo-fencing workarounds.
4. Leave all default blocking settings checked (keeping data securely isolated from public read access) and select **Create bucket**.
5. Within the newly created bucket, create a folder named `config/` and upload your locally verified `token.json` file into it.

### Step 2: Provision Your Identity and Access (IAM) Policies

Your Lambda function requires authorization to manipulate items inside your S3 bucket.

1. Navigate to the **IAM Console** $\rightarrow$ **Roles** $\rightarrow$ **Create role**.
2. Select **AWS Service** and map the use case to **Lambda**.
3. Under the permissions configurations, attach the default system policy `AWSLambdaBasicExecutionRole` (grants permission to output tracking logs directly to CloudWatch).
4. Finish creating the role (e.g., name it `MailbackExecutionRole`).
5. Open the newly built role, click **Add permissions** $\rightarrow$ **Create inline policy**, select the **JSON** tab, and copy this resource layout:

```json
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Action": "s3:ListBucket",
            "Resource": "arn:aws:s3:::your-bucket-name-here"
        },
        {
            "Effect": "Allow",
            "Action": [
                "s3:GetObject",
                "s3:PutObject",
                "s3:DeleteObject"
            ],
            "Resource": "arn:aws:s3:::your-bucket-name-here/*"
        }
    ]
}

```

`ListBucket` on the bucket ARN is required for `S3Catalog.load()` (`ListObjectsV2` under `delivered_reports/`).

### Step 3: Instantiate and Configure Your Lambda Instance

1. Head to the **AWS Lambda Console** and select **Create function**.
2. Name it `mailback-runner-service`, choose **Python 3.11** or **Python 3.12** as the target language environment, and switch execution roles to use your `MailbackExecutionRole`.
3. In the Function Panel, move to **Configuration** $\rightarrow$ **General configuration** $\rightarrow$ **Edit**:
* Change the execution **Timeout** limit window to **5 minutes 0 seconds** (giving the pipeline space to execute unzipping routines and email scraping steps).
* Change ephemeral storage capacity allocation if your daily down-streaming load approaches 100+ MB files.


4. Move to **Configuration** $\rightarrow$ **Environment variables**:
* Add a key named `S3_BUCKET_NAME` mapped directly to your bucket's name value.



### Step 4: Deploy code (fat zip — no layers)

We deploy **one zip** with app code and dependencies (see [setup guide](docs/aws_lambda_setup_guide.md#why-we-shifted-from-layers-to-fat-zip)). Do **not** use separate Klayers/CloudShell layers for Python 3.11.

On your Mac:

```bash
./scripts/package_lambda_linux.sh
```

Upload **`dist/mailback-lambda-fat.zip`** in the Lambda **Code** tab. Leave **Layers** empty. Handler: `lambda_function.lambda_handler`.

### Step 5: Map Out Your Daily Execution Schedule via Amazon EventBridge

1. Open the **Amazon EventBridge Console** $\rightarrow$ **Schedules** $\rightarrow$ **Create schedule**.
2. Assign a target execution cadence name (e.g., `daily-mailback-trigger`).
3. Set your execution schedule frequency pattern using a Cron expression. To trigger daily at 8:00 AM Indian Standard Time (02:30 UTC), paste:
```text
cron(30 2 * * ? *)

```


4. Define the **Target** downstream destination choice as **AWS Lambda**, selecting your `mailback-runner-service` function name from the matching parameters listing. Save and exit.

---

## 5. Local dashboard sync

Pipeline runs on Lambda; the Streamlit UI runs **locally** after pulling S3 state.

1. Install AWS CLI and run `aws configure` (region `ap-south-1`, IAM user with `s3:GetObject` + `s3:ListBucket` on your bucket).
2. Set `S3_BUCKET_NAME` in `config/.env` (see `config/.env.example`).
3. Sync and open dashboard:

```bash
./scripts/sync_dashboard.sh
```

Sync only: `./scripts/sync_dashboard.sh --no-ui`