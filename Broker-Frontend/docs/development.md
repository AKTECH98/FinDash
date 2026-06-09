# Development

Guide for running and debugging the FinDash **frontend**.

## Prerequisites

- Node.js 20+ (Next.js 16)
- **Backend API** running separately (see backend repo)

## Initial setup

```bash
npm install
```

Copy `.env.example` to `.env.local` if needed:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

## Start UI

```bash
npm run dev    # http://localhost:3000
```

## Build

```bash
npm run build
```

## Verification

1. Backend health — `curl http://127.0.0.1:8000/api/health`
2. Frontend — open http://localhost:3000, ARN dropdown works, pages load data
3. Production build — `npm run build`

## Troubleshooting

### Empty dashboard

1. Backend not running
2. Wrong `NEXT_PUBLIC_API_URL`
3. CORS — backend `CORS_ORIGINS` must include `http://localhost:3000`
