'use client';

import React, { useState } from 'react';
import useSWR from 'swr';
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer,
  Cell, PieChart, Pie, Legend,
} from 'recharts';
import { fetchAPI, formatCurrency, formatNumber } from '@/lib/api';
import RegistrarFilter from '@/components/RegistrarFilter';
import { useArn } from '@/components/ArnContext';

const CHART_COLORS = ['#2563eb','#10b981','#8b5cf6','#f59e0b','#ef4444','#06b6d4','#f97316','#84cc16'];
const fetcher = (url: string) => fetchAPI<any>(url);

const GROUP_OPTIONS = [
  { value: 'scheme', label: 'By Scheme' },
  { value: 'amc',    label: 'By AMC' },
  { value: 'client', label: 'By Client' },
  { value: 'city',   label: 'By City' },
];

export default function AUMPage() {
  const [registrar, setRegistrar] = useState('ALL');
  const [groupBy, setGroupBy]     = useState('scheme');
  const { withArn } = useArn();

  const { data, isLoading } = useSWR(
    withArn(`/api/aum?group_by=${groupBy}&registrar=${registrar}`), fetcher,
  );

  const top10 = (data?.data ?? []).slice(0, 10);

  return (
    <div>
      <div className="page-header">
        <div className="page-header-left">
          <h1>AUM Report</h1>
          <p>Assets Under Management — breakdown by dimension</p>
        </div>
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
          <RegistrarFilter value={registrar} onChange={setRegistrar} />
          <div className="registrar-chips">
            {GROUP_OPTIONS.map(opt => (
              <button key={opt.value} className={`registrar-chip ${groupBy === opt.value ? 'active' : ''}`}
                onClick={() => setGroupBy(opt.value)}>
                {opt.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Total AUM KPI */}
      <div className="card" style={{ marginBottom: 20, display: 'flex', gap: 32, flexWrap: 'wrap' }}>
        <div>
          <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>Total AUM</div>
          <div style={{ fontSize: 32, fontWeight: 800, color: 'var(--color-primary)', marginTop: 4 }}>
            {isLoading ? '—' : formatCurrency(data?.total_aum, true)}
          </div>
          <div style={{ fontSize: 12, color: 'var(--color-text-muted)', marginTop: 2 }}>
            {data?.data?.length ?? 0} {groupBy}s
          </div>
        </div>
      </div>

      <div className="charts-grid">
        {/* Bar chart */}
        <div className="card">
          <div className="card-header">
            <div className="card-title">Top 10 by AUM ({GROUP_OPTIONS.find(g => g.value === groupBy)?.label})</div>
          </div>
          {isLoading ? (
            <div className="empty-state"><p>Loading…</p></div>
          ) : (
            <ResponsiveContainer width="100%" height={320}>
              <BarChart data={top10} layout="vertical" margin={{ left: 8, right: 40 }}>
                <XAxis type="number" tickFormatter={v => formatCurrency(v, true)} tick={{ fontSize: 10 }} />
                <YAxis
                  type="category" dataKey="label" width={150}
                  tick={{ fontSize: 10 }}
                  tickFormatter={v => v?.length > 20 ? v.slice(0, 20) + '…' : (v ?? '—')}
                />
                <Tooltip formatter={(v: any) => [formatCurrency(v), 'AUM']} />
                <Bar dataKey="aum" radius={[0, 4, 4, 0]}>
                  {top10.map((_: any, i: number) => <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>

        {/* Pie chart for top 8 */}
        <div className="card">
          <div className="card-header">
            <div className="card-title">AUM Share (Top 8)</div>
          </div>
          {!isLoading && top10.length > 0 ? (
            <ResponsiveContainer width="100%" height={320}>
              <PieChart>
                <Pie
                  data={top10.slice(0, 8)}
                  dataKey="aum"
                  nameKey="label"
                  cx="50%"
                  cy="50%"
                  outerRadius={110}
                  paddingAngle={2}
                  label={({ percent }: any) =>
                    percent > 0.05 ? `${(percent * 100).toFixed(0)}%` : ''}
                >
                  {top10.slice(0, 8).map((_: any, i: number) => (
                    <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip formatter={(v: any) => formatCurrency(v)} />
                <Legend iconSize={10} wrapperStyle={{ fontSize: 11 }}
                  formatter={v => v?.length > 25 ? v.slice(0, 25) + '…' : v} />
              </PieChart>
            </ResponsiveContainer>
          ) : <div className="empty-state"><p>{isLoading ? 'Loading…' : 'No data'}</p></div>}
        </div>
      </div>

      {/* Data table */}
      <div className="card" style={{ marginTop: 0 }}>
        <div className="card-header">
          <div className="card-title">Detailed Breakdown</div>
          <span className="badge badge-gray">{data?.data?.length ?? 0} rows</span>
        </div>
        <div className="data-table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>#</th>
                <th style={{ textTransform: 'capitalize' }}>{groupBy}</th>
                <th>Registrar</th>
                <th>AUM (₹)</th>
                <th>Share %</th>
                <th>Folios</th>
                <th>Clients</th>
              </tr>
            </thead>
            <tbody>
              {(data?.data ?? []).map((row: any, i: number) => (
                <tr key={i}>
                  <td className="muted">{i + 1}</td>
                  <td style={{ fontWeight: 500 }}>{row.label || '—'}</td>
                  <td>
                    <span className={`badge ${row.registrar === 'CAMS' ? 'badge-blue' : 'badge-purple'}`}>
                      {row.registrar}
                    </span>
                  </td>
                  <td style={{ fontWeight: 600 }}>{formatCurrency(row.aum)}</td>
                  <td className="muted">
                    {data?.total_aum ? ((row.aum / data.total_aum) * 100).toFixed(1) + '%' : '—'}
                  </td>
                  <td>{formatNumber(row.folio_count, 0)}</td>
                  <td>{formatNumber(row.client_count, 0)}</td>
                </tr>
              ))}
              {!isLoading && !data?.data?.length && (
                <tr><td colSpan={7} className="empty-state">No data available</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
