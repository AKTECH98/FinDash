'use client';

import React, { useState } from 'react';
import useSWR from 'swr';
import {
  LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer,
  CartesianGrid, Legend,
} from 'recharts';
import { fetchAPI, formatCurrency, formatDate } from '@/lib/api';
import RegistrarFilter from '@/components/RegistrarFilter';
import { useArn } from '@/components/ArnContext';

const fetcher = (url: string) => fetchAPI<any>(url);

export default function AUMGrowthPage() {
  const [registrar, setRegistrar] = useState('ALL');
  const { withArn } = useArn();

  const { data, isLoading } = useSWR(
    withArn(`/api/aum/growth?registrar=${registrar}`), fetcher,
  );

  const rawData = data?.series ?? [];

  const grouped: Record<string, number> = {};
  for (const row of rawData) {
    const d = row.snapshot_date;
    if (!d) continue;
    grouped[d] = (grouped[d] ?? 0) + (row.aum ?? 0);
  }
  const chartData = Object.entries(grouped)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([date, aum]) => ({ date, aum }));

  const regGrouped: Record<string, Record<string, number>> = {};
  for (const row of rawData) {
    const d = row.snapshot_date;
    if (!d) continue;
    if (!regGrouped[d]) regGrouped[d] = {};
    regGrouped[d][row.registrar] = (regGrouped[d][row.registrar] ?? 0) + (row.aum ?? 0);
  }
  const splitData = Object.entries(regGrouped)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([date, regs]) => ({ date, ...regs }));

  const currentAum = data?.current_aum as number | undefined;
  const latestDate = data?.latest_date as string | undefined;

  return (
    <div>
      <div className="page-header">
        <div className="page-header-left">
          <h1>AUM Growth Report</h1>
          <p>
            Historical AUM reconstructed as-of each mailback date. The latest point matches
            dashboard Total AUM (latest holding per folio and scheme).
          </p>
        </div>
        <RegistrarFilter value={registrar} onChange={setRegistrar} />
      </div>

      <div className="card" style={{ marginBottom: 20, display: 'flex', gap: 32, flexWrap: 'wrap' }}>
        <div>
          <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
            Current AUM
          </div>
          <div style={{ fontSize: 28, fontWeight: 800, color: 'var(--color-primary)', marginTop: 4 }}>
            {isLoading ? '—' : formatCurrency(currentAum, true)}
          </div>
          {latestDate && (
            <div style={{ fontSize: 12, color: 'var(--color-text-muted)', marginTop: 2 }}>
              As of {formatDate(latestDate)}
            </div>
          )}
        </div>
      </div>

      <div className="card" style={{ marginBottom: 20 }}>
        <div className="card-header">
          <div className="card-title">Total AUM Trend</div>
          <span className="badge badge-blue">{chartData.length} data points</span>
        </div>
        {isLoading ? (
          <div className="empty-state"><p>Loading…</p></div>
        ) : chartData.length > 0 ? (
          <ResponsiveContainer width="100%" height={320}>
            <LineChart data={chartData} margin={{ top: 8, right: 30, bottom: 8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
              <XAxis dataKey="date" tickFormatter={(v: any) => formatDate(v)} tick={{ fontSize: 10 }} />
              <YAxis tickFormatter={(v: any) => formatCurrency(v as number, true)} tick={{ fontSize: 10 }} />
              <Tooltip
                labelFormatter={(v: any) => formatDate(String(v))}
                formatter={(v: any) => [formatCurrency(v as number), 'AUM']}
              />
              <Line type="monotone" dataKey="aum" stroke="#2563eb" strokeWidth={2.5}
                dot={{ r: 3 }} activeDot={{ r: 5 }} />
            </LineChart>
          </ResponsiveContainer>
        ) : (
          <div className="empty-state"><p>No growth data available. Run ETL to populate.</p></div>
        )}
      </div>

      {splitData.length > 0 && registrar === 'ALL' && (
        <div className="card" style={{ marginBottom: 20 }}>
          <div className="card-header">
            <div className="card-title">AUM by Registrar over Time</div>
          </div>
          <ResponsiveContainer width="100%" height={280}>
            <LineChart data={splitData} margin={{ top: 8, right: 30, bottom: 8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
              <XAxis dataKey="date" tickFormatter={(v: any) => formatDate(v)} tick={{ fontSize: 10 }} />
              <YAxis tickFormatter={(v: any) => formatCurrency(v as number, true)} tick={{ fontSize: 10 }} />
              <Tooltip
                labelFormatter={(v: any) => formatDate(String(v))}
                formatter={(v: any) => formatCurrency(v as number)}
              />
              <Legend />
              <Line type="monotone" dataKey="CAMS" stroke="#2563eb" strokeWidth={2} dot={{ r: 2 }} />
              <Line type="monotone" dataKey="KFINTECH" stroke="#10b981" strokeWidth={2} dot={{ r: 2 }} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}

      <div className="card">
        <div className="card-header">
          <div className="card-title">Data Points</div>
        </div>
        <div className="data-table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Registrar</th>
                <th>AUM</th>
                <th>Folios</th>
              </tr>
            </thead>
            <tbody>
              {rawData.slice(0, 100).map((row: any, i: number) => (
                <tr key={i}>
                  <td>{formatDate(row.snapshot_date)}</td>
                  <td>
                    <span className={`badge ${row.registrar === 'CAMS' ? 'badge-blue' : 'badge-purple'}`}>
                      {row.registrar}
                    </span>
                  </td>
                  <td style={{ fontWeight: 600 }}>{formatCurrency(row.aum)}</td>
                  <td>{row.folios?.toLocaleString('en-IN') ?? '—'}</td>
                </tr>
              ))}
              {!isLoading && !rawData.length && (
                <tr><td colSpan={4} style={{ textAlign: 'center', padding: 24, color: 'var(--color-text-muted)' }}>
                  No data
                </td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
