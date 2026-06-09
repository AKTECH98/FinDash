'use client';

import React, { useState } from 'react';
import useSWR from 'swr';
import { fetchAPI, formatCurrency, formatNumber, formatDate, Transaction } from '@/lib/api';
import RegistrarFilter from '@/components/RegistrarFilter';
import { useArn } from '@/components/ArnContext';
import Pagination from '@/components/Pagination';
import { Search } from 'lucide-react';

const fetcher = (url: string) => fetchAPI<any>(url);

const TXN_TYPE_COLORS: Record<string, string> = {
  Purchase:    'badge-blue',
  SIP:         'badge-green',
  Redemption:  'badge-red',
  Switch:      'badge-yellow',
  Dividend:    'badge-purple',
  Reinvestment:'badge-green',
  STP:         'badge-yellow',
  SWP:         'badge-red',
};

export default function TransactionsPage() {
  const [registrar,  setRegistrar]  = useState('ALL');
  const [client,     setClient]     = useState('');
  const [scheme,     setScheme]     = useState('');
  const [trxnType,   setTrxnType]   = useState('');
  const [dateFrom,   setDateFrom]   = useState('');
  const [dateTo,     setDateTo]     = useState('');
  const [page,       setPage]       = useState(1);
  const [limit,      setLimit]      = useState(50);

  const { withArn } = useArn();
  const params = new URLSearchParams({
    registrar, client, scheme,
    trxn_type: trxnType,
    date_from: dateFrom,
    date_to:   dateTo,
    page: String(page), limit: String(limit),
  });

  const { data, isLoading } = useSWR(withArn(`/api/transactions?${params}`), fetcher);
  const { data: typesData }  = useSWR('/api/transactions/types', fetcher);

  const rows: Transaction[] = data?.data ?? [];

  return (
    <div>
      <div className="page-header">
        <div className="page-header-left">
          <h1>Transaction Statement</h1>
          <p>Complete transaction history across CAMS and KFintech</p>
        </div>
        <RegistrarFilter value={registrar} onChange={v => { setRegistrar(v); setPage(1); }} />
      </div>

      {/* Filters */}
      <div className="filters-bar">
        <div className="filter-group" style={{ flex: 1, minWidth: 160 }}>
          <label className="filter-label">Investor</label>
          <div style={{ position: 'relative' }}>
            <Search size={13} style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', color: 'var(--color-text-muted)' }} />
            <input className="input" placeholder="Name or PAN…" value={client}
              onChange={e => { setClient(e.target.value); setPage(1); }} style={{ paddingLeft: 30 }} />
          </div>
        </div>
        <div className="filter-group" style={{ flex: 1, minWidth: 160 }}>
          <label className="filter-label">Scheme</label>
          <input className="input" placeholder="Scheme name…" value={scheme}
            onChange={e => { setScheme(e.target.value); setPage(1); }} />
        </div>
        <div className="filter-group">
          <label className="filter-label">Type</label>
          <select className="input select" value={trxnType} onChange={e => { setTrxnType(e.target.value); setPage(1); }}>
            <option value="">All Types</option>
            {(typesData?.types ?? []).map((t: string) => <option key={t} value={t}>{t}</option>)}
          </select>
        </div>
        <div className="filter-group">
          <label className="filter-label">From Date</label>
          <input type="date" className="input" value={dateFrom}
            onChange={e => { setDateFrom(e.target.value); setPage(1); }} />
        </div>
        <div className="filter-group">
          <label className="filter-label">To Date</label>
          <input type="date" className="input" value={dateTo}
            onChange={e => { setDateTo(e.target.value); setPage(1); }} />
        </div>
        {(client || scheme || trxnType || dateFrom || dateTo) && (
          <button className="btn btn-ghost btn-sm" style={{ alignSelf: 'flex-end' }}
            onClick={() => { setClient(''); setScheme(''); setTrxnType(''); setDateFrom(''); setDateTo(''); setPage(1); }}>
            Clear
          </button>
        )}
      </div>

      {/* Table */}
      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '14px 20px', borderBottom: '1px solid var(--color-border)' }}>
          <div className="card-title">Transactions</div>
          <span className="badge badge-gray">{(data?.total ?? 0).toLocaleString('en-IN')} records</span>
        </div>
        <div className="data-table-wrapper" style={{ border: 'none', borderRadius: 0 }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Investor</th>
                <th>Scheme</th>
                <th>Type</th>
                <th>Units</th>
                <th>NAV</th>
                <th>Amount</th>
                <th>Folio</th>
                <th>Registrar</th>
              </tr>
            </thead>
            <tbody>
              {isLoading ? (
                <tr><td colSpan={9} style={{ textAlign: 'center', padding: 32 }}>Loading…</td></tr>
              ) : rows.map((r, i) => (
                <tr key={i}>
                  <td className="mono" style={{ whiteSpace: 'nowrap', fontSize: 12 }}>{formatDate(r.trade_date)}</td>
                  <td>
                    <div style={{ fontWeight: 500, fontSize: 13 }}>{r.investor_name || '—'}</div>
                    {r.pan && <div className="muted mono" style={{ fontSize: 10 }}>{r.pan}</div>}
                  </td>
                  <td style={{ maxWidth: 180, fontSize: 12 }}>
                    {r.scheme_name?.length > 30 ? r.scheme_name.slice(0, 30) + '…' : r.scheme_name}
                    {r.amc_code && <div className="muted" style={{ fontSize: 10 }}>{r.amc_code}</div>}
                  </td>
                  <td>
                    <span className={`badge ${TXN_TYPE_COLORS[r.trxn_type] ?? 'badge-gray'}`}>
                      {r.trxn_type}
                    </span>
                  </td>
                  <td className="mono">{r.units != null ? formatNumber(r.units, 3) : '—'}</td>
                  <td className="mono">{r.nav  != null ? formatNumber(r.nav,  4) : '—'}</td>
                  <td style={{ fontWeight: 600, whiteSpace: 'nowrap' }}>{formatCurrency(r.amount)}</td>
                  <td className="muted mono" style={{ fontSize: 11 }}>{r.folio_no}</td>
                  <td>
                    <span className={`badge ${r.registrar === 'CAMS' ? 'badge-blue' : 'badge-purple'}`}>
                      {r.registrar}
                    </span>
                  </td>
                </tr>
              ))}
              {!isLoading && rows.length === 0 && (
                <tr><td colSpan={9} className="empty-state">No transactions found</td></tr>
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
