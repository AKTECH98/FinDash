'use client';

import React, { useState } from 'react';
import useSWR from 'swr';
import { fetchAPI, formatCurrency, formatNumber, formatDate, gainColor, PortfolioRow } from '@/lib/api';
import RegistrarFilter from '@/components/RegistrarFilter';
import { useArn } from '@/components/ArnContext';
import Pagination from '@/components/Pagination';
import { Search, TrendingUp, TrendingDown } from 'lucide-react';

const fetcher = (url: string) => fetchAPI<any>(url);

export default function PortfolioPage() {
  const [registrar, setRegistrar] = useState('ALL');
  const [client,    setClient]    = useState('');
  const [scheme,    setScheme]    = useState('');
  const [page,      setPage]      = useState(1);
  const [limit,     setLimit]     = useState(50);

  const { withArn } = useArn();
  const params = new URLSearchParams({
    registrar, client, scheme, page: String(page), limit: String(limit),
  });

  const { data, isLoading } = useSWR(withArn(`/api/portfolio?${params}`), fetcher);
  const rows: PortfolioRow[] = data?.data ?? [];

  const totalUnrealized = rows.reduce((s, r) => s + (r.unrealized_gain ?? 0), 0);
  const totalValue      = rows.reduce((s, r) => s + (r.current_value  ?? 0), 0);

  return (
    <div>
      <div className="page-header">
        <div className="page-header-left">
          <h1>Portfolio — Unrealized Gain</h1>
          <p>Current holdings with cost basis and unrealized profit/loss</p>
        </div>
        <RegistrarFilter value={registrar} onChange={v => { setRegistrar(v); setPage(1); }} />
      </div>

      {/* Summary KPIs */}
      <div className="kpi-grid" style={{ gridTemplateColumns: 'repeat(auto-fill, minmax(180px, 1fr))', marginBottom: 20 }}>
        <div className="kpi-card">
          <div className="kpi-label">Total Value (page)</div>
          <div className="kpi-value" style={{ fontSize: 22 }}>{formatCurrency(totalValue, true)}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Unrealized Gain (page)</div>
          <div className="kpi-value" style={{ fontSize: 22, color: totalUnrealized >= 0 ? 'var(--color-accent)' : 'var(--color-danger)' }}>
            {formatCurrency(totalUnrealized, true)}
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Holdings Shown</div>
          <div className="kpi-value" style={{ fontSize: 22 }}>{data?.total?.toLocaleString('en-IN') ?? '—'}</div>
        </div>
      </div>

      {/* Filters */}
      <div className="filters-bar">
        <div className="filter-group" style={{ flex: 1, minWidth: 180 }}>
          <label className="filter-label">Search Investor</label>
          <div style={{ position: 'relative' }}>
            <Search size={13} style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', color: 'var(--color-text-muted)' }} />
            <input className="input" placeholder="Name or PAN…" value={client}
              onChange={e => { setClient(e.target.value); setPage(1); }}
              style={{ paddingLeft: 30 }} />
          </div>
        </div>
        <div className="filter-group" style={{ flex: 1, minWidth: 180 }}>
          <label className="filter-label">Scheme</label>
          <input className="input" placeholder="Scheme name…" value={scheme}
            onChange={e => { setScheme(e.target.value); setPage(1); }} />
        </div>
      </div>

      {/* Table */}
      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        <div className="data-table-wrapper" style={{ borderRadius: 0, border: 'none' }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>Investor</th>
                <th>Scheme</th>
                <th>AMC</th>
                <th>Registrar</th>
                <th>Units</th>
                <th>NAV (₹)</th>
                <th>Current Value</th>
                <th>Cost Basis</th>
                <th>Unrealized Gain</th>
                <th>Return %</th>
                <th>As Of</th>
              </tr>
            </thead>
            <tbody>
              {isLoading ? (
                <tr><td colSpan={11} style={{ textAlign: 'center', padding: 32 }}>Loading…</td></tr>
              ) : rows.map((r, i) => (
                <tr key={i}>
                  <td>
                    <div style={{ fontWeight: 500, fontSize: 13 }}>{r.investor_name || '—'}</div>
                    <div className="muted" style={{ fontSize: 11 }}>{r.folio_no}</div>
                  </td>
                  <td style={{ maxWidth: 200, fontSize: 12 }}>
                    {r.scheme_name?.length > 35 ? r.scheme_name.slice(0, 35) + '…' : r.scheme_name}
                  </td>
                  <td className="muted" style={{ fontSize: 12 }}>{r.amc_code}</td>
                  <td>
                    <span className={`badge ${r.registrar === 'CAMS' ? 'badge-blue' : 'badge-purple'}`}>
                      {r.registrar}
                    </span>
                  </td>
                  <td className="mono">{formatNumber(r.closing_units, 3)}</td>
                  <td className="mono">{formatNumber(r.nav, 2)}</td>
                  <td style={{ fontWeight: 600 }}>{formatCurrency(r.current_value)}</td>
                  <td>{r.cost_basis ? formatCurrency(r.cost_basis) : '—'}</td>
                  <td>
                    <span className={gainColor(r.unrealized_gain)} style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                      {r.unrealized_gain > 0 ? <TrendingUp size={13} /> : r.unrealized_gain < 0 ? <TrendingDown size={13} /> : null}
                      {r.unrealized_gain != null ? formatCurrency(r.unrealized_gain) : '—'}
                    </span>
                  </td>
                  <td>
                    {r.gain_pct != null
                      ? <span className={gainColor(r.gain_pct)}>{r.gain_pct > 0 ? '+' : ''}{r.gain_pct.toFixed(1)}%</span>
                      : <span className="muted">—</span>}
                  </td>
                  <td className="muted" style={{ fontSize: 12 }}>{formatDate(r.report_date)}</td>
                </tr>
              ))}
              {!isLoading && rows.length === 0 && (
                <tr><td colSpan={11} className="empty-state">No holdings found</td></tr>
              )}
            </tbody>
          </table>
        </div>
        <Pagination page={page} limit={limit} total={data?.total ?? 0}
          onPage={setPage} onLimit={l => { setLimit(l); setPage(1); }} />
      </div>
    </div>
  );
}
