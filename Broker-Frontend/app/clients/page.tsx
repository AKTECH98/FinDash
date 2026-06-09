'use client';

import React, { useState } from 'react';
import useSWR from 'swr';
import Link from 'next/link';
import { fetchAPI, formatCurrency, Client } from '@/lib/api';
import RegistrarFilter from '@/components/RegistrarFilter';
import { useArn } from '@/components/ArnContext';
import Pagination from '@/components/Pagination';
import { Search, User } from 'lucide-react';

const fetcher = (url: string) => fetchAPI<any>(url);

function clientProfileHref(c: Client): string {
  if (c.client_uid?.startsWith('P-') && c.pan) {
    return `/clients/${encodeURIComponent(c.pan)}`;
  }
  return `/clients/by-uid/${encodeURIComponent(c.client_uid)}`;
}

export default function ClientsPage() {
  const [registrar, setRegistrar] = useState('ALL');
  const [search,    setSearch]    = useState('');
  const [page,      setPage]      = useState(1);
  const [limit,     setLimit]     = useState(50);

  const { withArn } = useArn();
  const params = new URLSearchParams({
    registrar, search, page: String(page), limit: String(limit),
  });

  const { data, isLoading } = useSWR(withArn(`/api/clients?${params}`), fetcher);
  const rows: Client[] = data?.data ?? [];

  return (
    <div>
      <div className="page-header">
        <div className="page-header-left">
          <h1>Client Master</h1>
          <p>Active investors with current holdings — KYC, contact, and portfolio summary</p>
        </div>
        <RegistrarFilter value={registrar} onChange={v => { setRegistrar(v); setPage(1); }} />
      </div>

      <div className="filters-bar">
        <div className="filter-group" style={{ flex: 1, maxWidth: 400 }}>
          <label className="filter-label">Search</label>
          <div style={{ position: 'relative' }}>
            <Search size={13} style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', color: 'var(--color-text-muted)' }} />
            <input className="input" placeholder="Name, PAN, client ID, or email…" value={search}
              onChange={e => { setSearch(e.target.value); setPage(1); }} style={{ paddingLeft: 30 }} />
          </div>
        </div>
      </div>

      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '14px 20px', borderBottom: '1px solid var(--color-border)' }}>
          <div className="card-title">Investors</div>
          <span className="badge badge-gray">{(data?.total ?? 0).toLocaleString('en-IN')} active clients</span>
        </div>
        <div className="data-table-wrapper" style={{ border: 'none', borderRadius: 0 }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>Investor</th>
                <th>Client ID</th>
                <th>PAN</th>
                <th>City</th>
                <th>Tax Status</th>
                <th>KYC</th>
                <th>Email</th>
                <th>Mobile</th>
                <th>Schemes</th>
                <th>Total AUM</th>
                <th>Registrar</th>
              </tr>
            </thead>
            <tbody>
              {isLoading ? (
                <tr><td colSpan={11} style={{ textAlign: 'center', padding: 32 }}>Loading…</td></tr>
              ) : rows.map((r, i) => (
                <tr key={`${r.client_uid}-${r.registrar}-${i}`}>
                  <td>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <div style={{
                        width: 30, height: 30, borderRadius: '50%',
                        background: 'var(--color-primary-bg)',
                        display: 'flex', alignItems: 'center', justifyContent: 'center',
                        flexShrink: 0,
                      }}>
                        <User size={14} color="var(--color-primary)" />
                      </div>
                      <div>
                        <Link href={clientProfileHref(r)} style={{ fontWeight: 500, fontSize: 13 }}>
                          {r.investor_name || '—'}
                        </Link>
                        {r.pan_status === 'needs_update' && (
                          <div>
                            <span className="badge badge-red" style={{ marginTop: 4 }}>needs PAN update</span>
                          </div>
                        )}
                      </div>
                    </div>
                  </td>
                  <td className="mono" style={{ fontSize: 11 }}>{r.client_uid || '—'}</td>
                  <td className="mono" style={{ fontSize: 12 }}>{r.pan || '—'}</td>
                  <td className="muted">{r.city || '—'}</td>
                  <td>
                    {r.tax_status
                      ? <span className="badge badge-gray">{r.tax_status}</span>
                      : <span className="muted">—</span>}
                  </td>
                  <td>
                    <span className={`badge ${r.kyc_status === 'Y' ? 'badge-green' : 'badge-red'}`}>
                      {r.kyc_status === 'Y' ? 'Verified' : 'Pending'}
                    </span>
                  </td>
                  <td style={{ fontSize: 12 }}>{r.email || '—'}</td>
                  <td style={{ fontSize: 12 }}>{r.mobile || '—'}</td>
                  <td style={{ fontWeight: 500 }}>{r.scheme_count ?? '—'}</td>
                  <td style={{ fontWeight: 600 }}>{r.total_aum ? formatCurrency(r.total_aum, true) : '—'}</td>
                  <td>
                    <span className={`badge ${r.registrar === 'CAMS' ? 'badge-blue' : 'badge-purple'}`}>
                      {r.registrar}
                    </span>
                  </td>
                </tr>
              ))}
              {!isLoading && rows.length === 0 && (
                <tr><td colSpan={11} className="empty-state">No clients found</td></tr>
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
