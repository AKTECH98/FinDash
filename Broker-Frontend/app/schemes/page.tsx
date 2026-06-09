'use client';

import React, { useState } from 'react';
import useSWR from 'swr';
import { fetchAPI } from '@/lib/api';
import RegistrarFilter from '@/components/RegistrarFilter';
import { useArn } from '@/components/ArnContext';
import Pagination from '@/components/Pagination';
import { Search, BookOpen } from 'lucide-react';

const fetcher = (url: string) => fetchAPI<any>(url);

export default function SchemesPage() {
  const [registrar,   setRegistrar]   = useState('ALL');
  const [search,      setSearch]      = useState('');
  const [schemeType,  setSchemeType]  = useState('');
  const [page,        setPage]        = useState(1);
  const [limit,       setLimit]       = useState(100);

  const { withArn } = useArn();
  const params = new URLSearchParams({
    registrar, search, scheme_type: schemeType, page: String(page), limit: String(limit),
  });

  const { data, isLoading } = useSWR(withArn(`/api/schemes?${params}`), fetcher);
  const rows: any[]         = data?.data ?? [];
  const types: string[]     = data?.scheme_types ?? [];

  return (
    <div>
      <div className="page-header">
        <div className="page-header-left">
          <h1>Scheme Master</h1>
          <p>All mutual fund schemes — {(data?.total ?? 0).toLocaleString('en-IN')} schemes</p>
        </div>
        <RegistrarFilter value={registrar} onChange={v => { setRegistrar(v); setPage(1); }} />
      </div>

      {/* Filters */}
      <div className="filters-bar">
        <div className="filter-group" style={{ flex: 1, maxWidth: 360 }}>
          <label className="filter-label">Search</label>
          <div style={{ position: 'relative' }}>
            <Search size={13} style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', color: 'var(--color-text-muted)' }} />
            <input className="input" placeholder="Scheme name or code…" value={search}
              onChange={e => { setSearch(e.target.value); setPage(1); }} style={{ paddingLeft: 30 }} />
          </div>
        </div>
        <div className="filter-group">
          <label className="filter-label">Scheme Type</label>
          <select className="input select" value={schemeType}
            onChange={e => { setSchemeType(e.target.value); setPage(1); }}>
            <option value="">All Types</option>
            {types.slice(0, 30).map(t => <option key={t} value={t}>{t}</option>)}
          </select>
        </div>
      </div>

      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '14px 20px', borderBottom: '1px solid var(--color-border)' }}>
          <div className="card-title">Schemes</div>
          <span className="badge badge-gray">{(data?.total ?? 0).toLocaleString('en-IN')} schemes</span>
        </div>
        <div className="data-table-wrapper" style={{ border: 'none', borderRadius: 0 }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>#</th>
                <th>Scheme Name</th>
                <th>AMC</th>
                <th>Scheme Code</th>
                <th>Type</th>
                <th>ISIN</th>
                <th>Registrar</th>
              </tr>
            </thead>
            <tbody>
              {isLoading ? (
                <tr><td colSpan={7} style={{ textAlign: 'center', padding: 32 }}>Loading…</td></tr>
              ) : rows.map((r: any, i: number) => (
                <tr key={i}>
                  <td className="muted">{(page - 1) * limit + i + 1}</td>
                  <td>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <BookOpen size={14} color="var(--color-text-muted)" style={{ flexShrink: 0 }} />
                      <span style={{ fontWeight: 500, fontSize: 13 }}>
                        {r.scheme_name?.length > 50 ? r.scheme_name.slice(0, 50) + '…' : r.scheme_name}
                      </span>
                    </div>
                  </td>
                  <td>
                    <div style={{ fontWeight: 500 }}>{r.amc_name || r.amc_code || '—'}</div>
                    {r.amc_name && <div className="muted" style={{ fontSize: 11 }}>{r.amc_code}</div>}
                  </td>
                  <td className="mono" style={{ fontSize: 11 }}>{r.scheme_code}</td>
                  <td>
                    {r.scheme_type
                      ? <span className="badge badge-gray" style={{ fontSize: 10 }}>{r.scheme_type.slice(0, 20)}</span>
                      : <span className="muted">—</span>}
                  </td>
                  <td className="mono muted" style={{ fontSize: 11 }}>{r.isin || '—'}</td>
                  <td>
                    <span className={`badge ${r.registrar === 'CAMS' ? 'badge-blue' : 'badge-purple'}`}>
                      {r.registrar}
                    </span>
                  </td>
                </tr>
              ))}
              {!isLoading && rows.length === 0 && (
                <tr><td colSpan={7} className="empty-state">No schemes found</td></tr>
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
