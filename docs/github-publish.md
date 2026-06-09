# Publishing to GitHub

Steps to publish this monorepo and make the original private repos private.

## 1. Pre-push security checks

```bash
cd FinDash-Public

# No secrets staged
git status
find . -name '.env' -o -name 'client_secret*.json' -o -name 'gmail.json' | grep -v '.env.example'

# No real broker data
grep -r 'ARN-78937' . || echo "OK: no real ARN found"
grep -r 'FAKEPAN' sample-data/   # should only be in sample data

# Optional
gitleaks detect --source . 2>/dev/null || trufflehog filesystem . 2>/dev/null
```

## 2. Initialize and push

```bash
git init
git add .
git commit -m "Initial public release: FinDash monorepo with docs and sample data"

# Create repo on GitHub (FinDash or FinDash-Public), then:
git branch -M main
git remote add origin https://github.com/<username>/FinDash.git
git push -u origin main
```

## 3. Make original repos private

In GitHub settings, set these to **Private**:

- `Finance-Data-Platform`
- `Finance-Backend-API`
- `FinDash-Broker-Frontend`

## 4. Resume link

Use the new public repo URL on your resume. Suggested repo topics: `fastapi`, `nextjs`, `streamlit`, `financial-data`, `sqlite`.

## 5. Syncing from private workspace later

Re-copy from `FinDash-WorkSpace` using the same rsync excludes, re-run notebook scrub, and avoid copying `data/` or `config/` secrets:

```bash
rsync -a --exclude '.git/' --exclude 'data/' --exclude '.venv/' \
  --exclude 'node_modules/' --exclude '.next/' --exclude 'config/*' \
  --exclude '.env' --exclude '.env.*' \
  /Users/anshulkiyawat/Projects/FinDash-WorkSpace/Finance-Data-Platform/ \
  /Users/anshulkiyawat/Projects/FinDash-Public/Finance-Data-Platform/
# Repeat for Backend-API and Broker-Frontend
```

Then re-apply README/doc adaptations and commit.
