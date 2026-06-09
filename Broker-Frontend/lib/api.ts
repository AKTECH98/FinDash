// lib/api.ts — Typed API client for the FastAPI backend

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';

async function fetchAPI<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  if (!res.ok) {
    const err = await res.text().catch(() => res.statusText);
    throw new Error(`API error ${res.status}: ${err}`);
  }
  return res.json() as Promise<T>;
}

export { fetchAPI, API_BASE };

// ── Type definitions ──────────────────────────────

export interface OverviewData {
  total_aum:               number;
  client_count:            number;
  scheme_count:            number;
  transaction_count:       number;
  recent_transactions_30d: number;
  aum_by_registrar:        { registrar: string; aum: number }[];
  top_schemes:             { scheme_name: string; aum: number }[];
}

export interface AUMRow {
  label:        string;
  registrar:    string;
  folio_count:  number;
  client_count: number;
  aum:          number;
  total_units:  number;
}

export interface AUMData {
  group_by:   string;
  registrar:  string;
  total_aum:  number;
  data:       AUMRow[];
}

export interface PortfolioRow {
  registrar:      string;
  folio_no:       string;
  pan:            string;
  investor_name:  string;
  scheme_name:    string;
  amc_code:       string;
  broker_code:    string;
  closing_units:  number;
  current_value:  number;
  nav:            number;
  report_date:    string;
  city:           string;
  tax_status:     string;
  cost_basis:     number;
  unrealized_gain:number;
  gain_pct:       number | null;
}

export interface Transaction {
  id:             number;
  registrar:      string;
  folio_no:       string;
  pan:            string;
  investor_name:  string;
  scheme_name:    string;
  amc_code:       string;
  broker_code:    string;
  trxn_type:      string;
  trxn_type_raw:  string;
  trade_date:     string;
  post_date:      string;
  units:          number;
  nav:            number;
  amount:         number;
  trxn_no:        string;
  remarks:        string;
}

export interface Client {
  registrar:     string;
  client_uid:    string;
  pan:           string;
  guardian_pan?: string;
  pan_status:    'ok' | 'needs_update';
  investor_name: string;
  email:         string;
  mobile:        string;
  city:          string;
  state:         string;
  pincode:       string;
  tax_status:    string;
  kyc_status:    string;
  scheme_count:  number;
  total_aum:     number;
}

export interface ETLStatus {
  completed_at?: string;
  status:          string;
  message?:        string;
}

// ── Formatter utilities ───────────────────────────

export function formatCurrency(val: number | null | undefined, compact = false): string {
  if (val == null) return '—';
  if (compact) {
    if (Math.abs(val) >= 1e7) return `₹${(val / 1e7).toFixed(2)} Cr`;
    if (Math.abs(val) >= 1e5) return `₹${(val / 1e5).toFixed(2)} L`;
    if (Math.abs(val) >= 1000) return `₹${(val / 1000).toFixed(1)} K`;
  }
  return new Intl.NumberFormat('en-IN', {
    style: 'currency', currency: 'INR', maximumFractionDigits: 0,
  }).format(val);
}

export function formatNumber(val: number | null | undefined, decimals = 2): string {
  if (val == null) return '—';
  return new Intl.NumberFormat('en-IN', { maximumFractionDigits: decimals }).format(val);
}

export function formatDate(val: string | null | undefined): string {
  if (!val) return '—';
  try {
    return new Date(val).toLocaleDateString('en-IN', {
      day: '2-digit', month: 'short', year: 'numeric',
    });
  } catch { return val; }
}

export function gainColor(val: number | null | undefined): string {
  if (val == null) return '';
  return val > 0 ? 'num-positive' : val < 0 ? 'num-negative' : 'num-neutral';
}
