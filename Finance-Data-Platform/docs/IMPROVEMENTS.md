# Improvements from legacy layouts

Summary of major refactors in this repository. Current behavior is documented in [docs/README.md](README.md).

| Area | Legacy | Current |
|------|--------|---------|
| Mailback `reports.db` | Monolithic `reports` table + migration splits | `messages` + `report_metadata` + `message_files` + `reports` **VIEW** only |
| Mailback rollback table | `reports_legacy` kept after split | Dropped on `ReportDB` open (`apply_reports_migrations`) |
| Extract failures | Logged only; no `messages` row | `download_status = failed` + `download_error` in `reports.db`; visible in Email Preview **Failed** tab |
| S3 file types | Any downloaded attachment uploaded | ZIP-only: `.zip` + `.zip.meta.json` only (legacy non-ZIP keys on S3 remain until manual cleanup — see architecture TODO) |
| AWS persistence | SQLite on S3 (`database/reports.db`) | Lambda → S3 ZIPs only; local extract builds `reports.db` |
| Apps | Placeholder `apps/api/`, `apps/web/finance/`, local Next `apps/dashboard/` | Mailback Streamlit app under `apps/streamlit/mailback_dashboard/` |
| Portfolio docs | `docs/PROJECT_DOCUMENTATION/` | Removed; technical docs under `docs/` |

## Operator checks

```bash
python scripts/verify_reports_db.py   # reports must be a VIEW
python3 -m pytest -q
```
