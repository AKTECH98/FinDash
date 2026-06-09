# Sample Data

Synthetic databases for the public FinDash demo. **No real investor data.**

## Files

| Path | Schema source | Contents |
|------|---------------|----------|
| `sample-data/ingestion/warehouse.db` | `Backend-API/database/warehouse_schema.sql` | Unified warehouse |
| `sample-data/mailback_aws/reports.db` | `Finance-Data-Platform/databases/mailback/schema.sql` | Mailback metadata |

## Warehouse contents

| Table | Rows | Notes |
|-------|------|-------|
| `scheme_master` | 3 | CAMS + KFintech schemes |
| `client_master` | 5 | Fake PANs `FAKEPAN0001`–`FAKEPAN0005` |
| `portfolios` | 5 | Latest holdings with `report_date` set for API queries |
| `aum_snapshots` | 5 | Prior-period snapshots for growth charts |
| `transactions` | 20 | Mixed types: Purchase, SIP, Redemption, Switch |
| `etl_runs` | 1 | Demo seed marker |

### ARN codes (multi-ARN demo)

| ARN | Clients | Use in UI |
|-----|---------|-----------|
| `ARN-111` | 3 | Select in ARN dropdown |
| `ARN-222` | 2 | Select in ARN dropdown |

### Fake identity patterns

All demo records use:
- PAN: `FAKEPAN0001` through `FAKEPAN0005`
- Email: `demo1@example.com` through `demo5@example.com`
- Names: `Demo Investor One` through `Demo Investor Five`
- Transaction IDs: `DEMO-TXN-0001` through `DEMO-TXN-0020`

## Reports DB contents

| Table | Rows | Notes |
|-------|------|-------|
| `messages` | 3 | CAMS extracted, KFintech downloaded, CAMS failed |
| `report_metadata` | 3 | Linked to messages with `ARN-111` / `ARN-222` |
| `pipeline_runs` | 1 | `demo-run-001` |

## Create or reset

```bash
python3 scripts/seed_sample_data.py
ln -sf sample-data data   # if not already linked
```

The script is idempotent — it deletes and recreates the databases each run.

## Wiring to services

`.env.example` files use `FINDASH_DATA_ROOT=../data`. The symlink makes `data/ingestion/warehouse.db` resolve to `sample-data/ingestion/warehouse.db`.

```bash
# Verify
sqlite3 sample-data/ingestion/warehouse.db "SELECT pan, investor_name FROM client_master LIMIT 3;"
curl "http://localhost:8000/api/overview?arn=ARN-111"
```

## Production vs demo

| Aspect | Demo (`sample-data/`) | Production (private workspace) |
|--------|----------------------|-------------------------------|
| Data source | `seed_sample_data.py` | Real CAMS/KFintech Gmail ZIPs |
| PII | None — synthetic only | Real investor names, PANs, folios |
| Size | ~100 KB | Hundreds of MB |
| Credentials | Not required | Gmail OAuth, AWS, ZIP passwords |
