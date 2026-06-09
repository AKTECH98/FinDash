# FinDash UI — Financial Dashboard Frontend

Next.js dashboard for broker financial data (CAMS + KFintech).

Part of the **[FinDash public monorepo](../README.md)**. Requires **Backend-API** running at `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`). Documentation hub: [`../docs/README.md`](../docs/README.md).

## Quick start

```bash
npm install
npm run dev    # http://localhost:3000
```

Start the backend API separately (see `../Backend-API/scripts/start.sh`).

## Environment

Copy `.env.example` to `.env.local` if the API is not on localhost:8000:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

## Scripts

| Command | Purpose |
|---------|---------|
| `npm run dev` | Development server |
| `npm run build` | Production build |
| `npm run start` | Serve production build |
| `npm run lint` | ESLint |

## Documentation

Start here: **[docs/README.md](docs/README.md)**
