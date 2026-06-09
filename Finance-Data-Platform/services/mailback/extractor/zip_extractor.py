"""Password-protected ZIP extraction (AES / ZipCrypto)."""

from __future__ import annotations

import os
from dataclasses import dataclass

import pyzipper

_ZIP_MAGIC = b"PK\x03\x04"


@dataclass(frozen=True)
class ExtractResult:
    members: list[str]
    error: str | None = None
    error_code: str | None = None

    @property
    def ok(self) -> bool:
        return bool(self.members)


def _is_bad_password(exc: BaseException) -> bool:
    if not isinstance(exc, RuntimeError):
        return False
    msg = str(exc).lower()
    return "password" in msg or "bad password" in msg


def _is_zip_file(zip_path: str) -> bool:
    try:
        with open(zip_path, "rb") as f:
            return f.read(4) == _ZIP_MAGIC
    except OSError:
        return False


class ZipExtractor:
    def __init__(self, passwords: str | list[str], extract_dir: str | None = None):
        if isinstance(passwords, str):
            passwords = [passwords]
        self.passwords = [p.encode("utf-8") for p in passwords if p]
        if not self.passwords:
            raise ValueError("At least one ZIP password is required")
        self.extract_dir = extract_dir

    def extract(self, zip_path: str) -> ExtractResult:
        if not os.path.exists(zip_path):
            print(f"  ❌ File not found: {zip_path}")
            return ExtractResult([], error="file not found", error_code="missing")

        basename = os.path.basename(zip_path)
        if not _is_zip_file(zip_path):
            print(f"     ❌ Not a ZIP archive: {basename}")
            return ExtractResult(
                [],
                error="file is not a ZIP archive",
                error_code="not_zip",
            )

        dest = self._dest_dir(zip_path)
        os.makedirs(dest, exist_ok=True)

        print(f"  📦 {basename}")

        try:
            with pyzipper.AESZipFile(zip_path, "r") as zf:
                file_list = zf.namelist()
                if self._already_extracted(dest, file_list):
                    print(f"     ⏩ Already extracted ({len(file_list)} file(s))")
                    return ExtractResult([os.path.join(dest, f) for f in file_list])

                last_error: BaseException | None = None
                for i, password in enumerate(self.passwords):
                    try:
                        members = self._extract_members(zf, dest, file_list, password)
                        return ExtractResult(members)
                    except RuntimeError as exc:
                        if not _is_bad_password(exc) or i == len(self.passwords) - 1:
                            raise
                        last_error = exc
                        print("     ↳ Wrong password, trying next…")

                if last_error:
                    raise last_error
        except RuntimeError as e:
            if _is_bad_password(e):
                print(f"     ❌ Wrong password for: {basename}")
                return ExtractResult(
                    [],
                    error=str(e),
                    error_code="wrong_password",
                )
            print(f"     ❌ Extraction error: {e}")
            return ExtractResult([], error=str(e), error_code="corrupt")
        except Exception as e:
            msg = str(e)
            if "not a zip file" in msg.lower():
                print(f"     ❌ Not a ZIP archive: {basename}")
                return ExtractResult([], error=msg, error_code="not_zip")
            print(f"     ❌ Failed to extract {basename}: {e}")
            return ExtractResult([], error=msg, error_code="corrupt")

        return ExtractResult([], error="unknown extract failure", error_code="corrupt")

    def _dest_dir(self, zip_path: str) -> str:
        if self.extract_dir:
            return self.extract_dir
        return os.path.join(os.path.dirname(zip_path), "extracted")

    @staticmethod
    def _already_extracted(dest: str, file_list: list[str]) -> bool:
        existing = [f for f in file_list if os.path.exists(os.path.join(dest, f))]
        return len(existing) == len(file_list)

    @staticmethod
    def _extract_members(
        zf: pyzipper.AESZipFile,
        dest: str,
        file_list: list[str],
        password: bytes,
    ) -> list[str]:
        zf.extractall(path=dest, pwd=password)

        total_size = sum(
            os.path.getsize(os.path.join(dest, f))
            for f in file_list
            if os.path.isfile(os.path.join(dest, f))
        )
        size_kb = total_size / 1024

        print(f"     ✅ Extracted {len(file_list)} file(s) ({size_kb:.1f} KB)")
        for f in file_list:
            print(f"        → {f}")

        return [os.path.join(dest, f) for f in file_list]
