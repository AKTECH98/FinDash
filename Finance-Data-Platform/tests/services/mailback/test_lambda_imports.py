"""Lambda packaging must not import ZIP extractor at load time."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_build_lambda_pipeline_imports_without_extractor() -> None:
    """Matches package_lambda_linux.sh, which omits services/mailback/extractor/."""
    fake_root = Path(tempfile.mkdtemp())
    shutil.copytree(ROOT / "shared", fake_root / "shared")
    shutil.copytree(ROOT / "databases", fake_root / "databases")
    def _omit_local_only(path: str, names: list[str]) -> set[str]:
        skip = {"extractor"}
        if "pipeline/stages" in path.replace("\\", "/"):
            skip |= {"extract_stage.py", "local_stages.py", "sync_from_s3_stage.py"}
        if path.replace("\\", "/").endswith("storage"):
            skip |= {"report_database.py", "sidecar_ingest.py"}
        return skip & set(names)

    shutil.copytree(
        ROOT / "services" / "mailback",
        fake_root / "services" / "mailback",
        ignore=_omit_local_only,
    )
    (fake_root / "services" / "__init__.py").write_text("")

    code = f"""
import os
import sys
sys.path.insert(0, {str(fake_root)!r})
os.environ.setdefault("GMAIL_QUERY", "from:test")
os.environ.setdefault("S3_BUCKET_NAME", "test-bucket")
from services.mailback import build_lambda_pipeline
assert "services.mailback.pipeline.stages.extract_stage" not in sys.modules
assert "services.mailback.storage.report_database" not in sys.modules
build_lambda_pipeline()
print("ok")
"""
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        cwd=fake_root,
    )
    assert result.returncode == 0, result.stderr or result.stdout
    assert "ok" in result.stdout
