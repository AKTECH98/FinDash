# Multi-ARN filtering (`vibe` branch)

## Business goal

A broker may operate under multiple **ARN** (AMFI Registration Number) codes. FinDash lets you view the **entire book** or **one ARN at a time** so AUM, clients, transactions, and reports match a single distributor code.

In the warehouse, ARN is stored as `broker_code` on fact tables (portfolios, transactions, etc.).

## Example data (typical `vibe` warehouse)

| ARN | Typical source | Scale (order of magnitude) |
|-----|----------------|----------------------------|
| `ARN-261854` | Mostly CAMS | Larger AUM, more clients |
| `ARN-358624` | KFintech + some CAMS | Smaller book |

Some **PANs appear under both ARNs** (overlapping clients). Count is often ~8–9 depending on latest extracts.

When filtering by one ARN:

- **Counts and AUM** include only rows with that `broker_code`.
- A shared PAN may still appear in **both** ARN views if they have holdings under each code.
- **Client list** uses `EXISTS (SELECT 1 FROM portfolios p WHERE p.pan = c.pan AND p.broker_code = ?)` so a client shows in an ARN only if they have at least one holding under that ARN.

## Data pipeline (ETL)

ETL groups files by sniffed `broker_code` and chooses **Stage 1 (bootstrap)** vs **Stage 2 (update)** per ARN and registrar. See [data-ingestion.md](data-ingestion.md#two-stage-model-per-arn--registrar).

1. [`arn_sniff.py`](../backend/etl/arn_sniff.py) peeks ARN from each extract before planning.
2. Parsers set `broker_code` per row (see [data-ingestion.md](data-ingestion.md) for KFintech column indices).
3. CAMS R49 / KFintech MFSD313 SIP rows may lack ARN in the file → catalog enrichment from warehouse folio or single-ARN heuristic; post-ETL SQL backfill from `portfolios` remains.
4. Capital gains rows backfilled similarly when empty.

Without correct `broker_code` in portfolios, ARN filters will under-count. Re-run ETL after parser fixes.

## API layer

**Helper:** [`backend/api/filters.py`](../backend/api/filters.py)

```python
def arn_filter(arn: str, column: str = "broker_code") -> tuple[str, list]:
    if arn == "ALL":
        return "", []
    return f"AND {column} = ?", [arn]
```

Routers append the clause with parameterized `?` (no string interpolation of ARN values).

**ARN list:** `GET /api/arns` returns distinct `broker_code` from portfolios.

**Endpoints supporting `arn`:**

- `/api/overview`, `/api/aum`, `/api/aum/growth`, `/api/aum/by-amc`
- `/api/portfolio`, `/api/portfolio/summary`
- `/api/transactions`
- `/api/clients`, `/api/clients/{pan}`
- `/api/schemes`
- `/api/capital-gains`

**Not filtered by `registrar` on capital gains** — only `arn` (and local client/scheme/date filters).

Full parameter list: [api-reference.md](api-reference.md).

## Frontend layer (this repo)

1. [`ArnProvider`](../components/ArnContext.tsx) loads ARNs once from `/api/arns`.
2. [`ArnSelector`](../components/ArnSelector.tsx) in sidebar sets `selectedArn` (`ALL` or specific code).
3. `withArn(url)` adds `arn=` to every SWR request key.
4. Choice persisted in `localStorage` (`findash-selected-arn`).

**Registrar filter** (CAMS / KFintech / All) is **independent** — applied in addition to ARN on pages that support both.

## Verification (QA)

With API running and ETL completed:

```bash
# All ARNs
curl -s "http://localhost:8000/api/overview?arn=ALL" | python3 -m json.tool

# Single ARN
curl -s "http://localhost:8000/api/overview?arn=ARN-261854" | python3 -m json.tool
curl -s "http://localhost:8000/api/overview?arn=ARN-358624" | python3 -m json.tool

# ARN list
curl -s "http://localhost:8000/api/arns"
```

Expect:

- `total_aum` and `client_count` for a single ARN ≤ values for `ALL`
- Sum of single-ARN client counts can exceed `ALL` client count when PANs overlap (different definition: distinct PAN per ARN vs global distinct PAN)

**UI:** Change sidebar ARN → Overview KPIs and tables should update without full page reload (SWR refetch).

## SQL sanity check (optional)

```bash
sqlite3 data/warehouse.db "
  SELECT broker_code, COUNT(DISTINCT pan), ROUND(SUM(current_value),0)
  FROM portfolios
  WHERE broker_code != ''
  GROUP BY broker_code;
"
```

Overlapping PANs:

```sql
SELECT pan FROM portfolios
WHERE broker_code IS NOT NULL AND broker_code != '' AND pan != ''
GROUP BY pan HAVING COUNT(DISTINCT broker_code) > 1;
```

## Related docs

- [architecture.md](architecture.md) — request flow diagram
- [frontend.md](frontend.md) — UI components
- [api-reference.md](api-reference.md) — query parameters
