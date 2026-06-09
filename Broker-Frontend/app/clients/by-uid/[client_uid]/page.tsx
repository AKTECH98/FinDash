'use client';

import React from 'react';
import useSWR from 'swr';
import { useParams } from 'next/navigation';
import Link from 'next/link';
import { fetchAPI, formatCurrency, formatDate } from '@/lib/api';
import { useArn } from '@/components/ArnContext';
import { ArrowLeft } from 'lucide-react';

const fetcher = (url: string) => fetchAPI<any>(url);

export default function ClientByUidPage() {
  const params = useParams();
  const client_uid = decodeURIComponent(String(params.client_uid ?? ''));
  const { withArn } = useArn();
  const { data, isLoading, error } = useSWR(
    withArn(`/api/clients/by-uid/${encodeURIComponent(client_uid)}`),
    fetcher,
  );

  const client = data?.client;
  const holdings = data?.holdings ?? [];

  return (
    <div>
      <Link href="/clients" className="btn btn-ghost" style={{ marginBottom: 16, display: 'inline-flex', gap: 6 }}>
        <ArrowLeft size={14} /> Back to clients
      </Link>
      {isLoading && <p>Loading…</p>}
      {error && <p className="empty-state">Client not found</p>}
      {client && (
        <>
          <div className="page-header">
            <div className="page-header-left">
              <h1>{client.investor_name || 'Investor'}</h1>
              <p className="mono" style={{ fontSize: 12 }}>{client.client_uid}</p>
              {client.pan_status === 'needs_update' && (
                <span className="badge badge-red">needs PAN update</span>
              )}
            </div>
          </div>
          <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
            <div className="data-table-wrapper">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Scheme</th>
                    <th>Units</th>
                    <th>Value</th>
                    <th>NAV</th>
                    <th>As of</th>
                  </tr>
                </thead>
                <tbody>
                  {holdings.map((h: any, i: number) => (
                    <tr key={i}>
                      <td>{h.scheme_name}</td>
                      <td>{h.closing_units?.toFixed(4) ?? '—'}</td>
                      <td>{formatCurrency(h.current_value, true)}</td>
                      <td>{h.nav?.toFixed(4) ?? '—'}</td>
                      <td>{formatDate(h.report_date)}</td>
                    </tr>
                  ))}
                  {holdings.length === 0 && (
                    <tr><td colSpan={5} className="empty-state">No holdings</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
