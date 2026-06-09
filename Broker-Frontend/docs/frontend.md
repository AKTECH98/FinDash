# Frontend

Next.js app at repo root. Dev server: http://localhost:3000

## Routes and API mapping

| Route | Sidebar label | Primary API |
|-------|---------------|-------------|
| `/` | Overview | `GET /api/overview` |
| `/aum` | AUM Report | `GET /api/aum` |
| `/aum/growth` | AUM Growth | `GET /api/aum/growth` |
| `/portfolio` | Portfolio | `GET /api/portfolio` |
| `/transactions` | Transactions | `GET /api/transactions` |
| `/clients` | Clients | `GET /api/clients` |
| `/schemes` | Schemes | `GET /api/schemes` |

Every data `useSWR` URL includes the global **`arn`** query param via `withArn()`.

## Global ARN filter

- [`components/ArnContext.tsx`](../components/ArnContext.tsx) — React context
- [`components/ArnSelector.tsx`](../components/ArnSelector.tsx) — Sidebar dropdown

## API client

[`lib/api.ts`](../lib/api.ts) — `API_BASE` from `NEXT_PUBLIC_API_URL`, `fetchAPI`, formatters.

## Environment

Create `.env.local` if needed:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

See [development.md](development.md).
