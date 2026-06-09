"""Tests for MAILBACK_* environment overrides in config."""

from __future__ import annotations

import importlib
import os


def test_mailback_path_env_overrides(monkeypatch) -> None:
    monkeypatch.setenv("MAILBACK_DB_PATH", "/tmp/test-reports.db")
    monkeypatch.setenv("MAILBACK_DOWNLOAD_DIR", "/tmp/test-downloads")
    monkeypatch.setenv("GMAIL_QUERY", "from:test subject:mailback")

    import services.mailback.config as config

    importlib.reload(config)

    assert config.DB_PATH == "/tmp/test-reports.db"
    assert config.DOWNLOAD_DIR == "/tmp/test-downloads"
    assert config.S3_TOKEN_KEY == "config/token.json"

    importlib.reload(config)


def test_config_import_on_lambda_without_writable_data_dir(monkeypatch) -> None:
    """Lambda must not mkdir under read-only /var/task/data at import time."""
    monkeypatch.setenv("MAILBACK_DOWNLOAD_DIR", "/tmp/lambda-downloads")
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "mailback-runner")
    monkeypatch.setenv("GMAIL_QUERY", "from:test subject:mailback")
    monkeypatch.delenv("MAILBACK_DB_PATH", raising=False)

    import services.mailback.config as config

    importlib.reload(config)

    assert config.DOWNLOAD_DIR == "/tmp/lambda-downloads"
    assert config.DB_PATH.endswith("data/mailback_aws/reports.db")

    importlib.reload(config)
