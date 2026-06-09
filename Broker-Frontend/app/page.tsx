'use client';

import React, { useState } from 'react';
import useSWR from 'swr';
import {
  PieChart, Pie, Cell, BarChart, Bar, XAxis, YAxis, Tooltip,
  ResponsiveContainer, Legend,
} from 'recharts';
import {
  TrendingUp, Users, Briefcase, ArrowLeftRight,
  PieChart as PieIcon,
} from 'lucide-react';
import { fetchAPI, formatCurrency, OverviewData } from '@/lib/api';
import RegistrarFilter from '@/components/RegistrarFilter';
import { useArn } from '@/components/ArnContext';

const CHART_COLORS = ['#2563eb','#10b981','#8b5cf6','#f59e0b','#ef4444','#06b6d4'];

const fetcher = (url: string) => fetchAPI<OverviewData>(url);

function KPICard({ label, value, sub, icon: Icon, color }: {
  label: string; value: string; sub?: string;
  icon: React.ElementType; color: string;
}) {
  return (
    <div className="kpi-card">
      <div className="kpi-icon" style={{ background: color + '18' }}>
        <Icon size={20} color={color} />
      </div>
      <div className="kpi-label">{label}</div>
      <div className="kpi-value">{value}</div>
      {sub && <div className="kpi-sub">{sub}</div>}
    </div>
  );
}

function CustomTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div style={{
      background: 'white', border: '1px solid var(--color-border)',
      borderRadius: 8, padding: '10px 14px', boxShadow: 'var(--shadow-md)',
      fontSize: 12,
    }}>
      <div style={{ fontWeight: 600, marginBottom: 4 }}>{label}</div>
      {payload.map((p: any, i: number) => (
        <div key={i} style={{ color: p.color }}>
          {p.name}: {formatCurrency(p.value)}
        </div>
      ))}
    </div>
  );
}

export default function OverviewPage() {
  const [registrar, setRegistrar] = useState('ALL');
  const { withArn } = useArn();
  const { data, error, isLoading } = useSWR(
    withArn(`/api/overview?registrar=${registrar}`), fetcher,
    { refreshInterval: 0 }
  );

  return (
    <div>
      <div className="page-header">
        <div className="page-header-left">
          <h1>Dashboard Overview</h1>
          <p>Key performance metrics across your mutual fund portfolio</p>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <RegistrarFilter value={registrar} onChange={v => setRegistrar(v)} />
        </div>
      </div>

      {/* KPI Cards */}
      <div className="kpi-grid">
        <KPICard
          label="Total AUM"
          value={isLoading ? '—' : formatCurrency(data?.total_aum, true)}
          sub="Assets Under Management"
          icon={TrendingUp}
          color="var(--color-primary)"
        />
        <KPICard
          label="Clients"
          value={isLoading ? '—' : (data?.client_count ?? 0).toLocaleString('en-IN')}
          sub="Unique investors"
          icon={Users}
          color="var(--color-accent)"
        />
        <KPICard
          label="Schemes"
          value={isLoading ? '—' : (data?.scheme_count ?? 0).toLocaleString('en-IN')}
          sub="Active fund schemes"
          icon={Briefcase}
          color="var(--color-purple)"
        />
        <KPICard
          label="Transactions"
          value={isLoading ? '—' : (data?.transaction_count ?? 0).toLocaleString('en-IN')}
          sub={`${data?.recent_transactions_30d ?? 0} in last 30 days`}
          icon={ArrowLeftRight}
          color="var(--color-warning)"
        />
      </div>

      {/* Charts Row */}
      <div className="charts-grid">
        {/* AUM by Registrar */}
        <div className="card">
          <div className="card-header">
            <div>
              <div className="card-title">AUM by Registrar</div>
              <div className="card-subtitle">CAMS vs KFintech split</div>
            </div>
            <PieIcon size={18} color="var(--color-text-muted)" />
          </div>
          {data?.aum_by_registrar && data.aum_by_registrar.length > 0 ? (
            <ResponsiveContainer width="100%" height={260}>
              <PieChart>
                <Pie
                  data={data.aum_by_registrar}
                  dataKey="aum"
                  nameKey="registrar"
                  cx="50%"
                  cy="50%"
                  outerRadius={100}
                  paddingAngle={3}
                  label={({ name, percent }: any) =>
                    `${registrar} ${(percent * 100).toFixed(0)}%`
                  }
                >
                  {data.aum_by_registrar.map((_, i) => (
                    <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip formatter={(v: any) => formatCurrency(v)} />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          ) : (
            <div className="empty-state">
              <p>{isLoading ? 'Loading…' : error ? 'Error loading data' : 'No data'}</p>
            </div>
          )}
        </div>

        {/* Top 5 Schemes */}
        <div className="card">
          <div className="card-header">
            <div>
              <div className="card-title">Top 5 Schemes by AUM</div>
              <div className="card-subtitle">Highest value schemes</div>
            </div>
          </div>
          {data?.top_schemes && data.top_schemes.length > 0 ? (
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={data.top_schemes} layout="vertical" margin={{ left: 0, right: 30 }}>
                <XAxis type="number" tickFormatter={v => formatCurrency(v, true)} tick={{ fontSize: 11 }} />
                <YAxis
                  type="category"
                  dataKey="scheme_name"
                  width={160}
                  tick={{ fontSize: 10 }}
                  tickFormatter={(v: any) => v?.length > 22 ? v.slice(0, 22) + '…' : v}
                />
                <Tooltip content={<CustomTooltip />} />
                <Bar dataKey="aum" radius={[0, 4, 4, 0]} name="AUM">
                  {data.top_schemes.map((_, i) => (
                    <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <div className="empty-state">
              <p>{isLoading ? 'Loading…' : 'No scheme data'}</p>
            </div>
          )}
        </div>
      </div>

      {/* Quick stats row */}
      {data && (
        <div className="card" style={{ marginTop: 0 }}>
          <div className="card-title" style={{ marginBottom: 16 }}>Quick Summary</div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 16 }}>
            {data.aum_by_registrar.map(r => (
              <div key={r.registrar} style={{
                padding: '12px 16px',
                background: 'var(--color-bg)',
                borderRadius: 8,
                border: '1px solid var(--color-border)',
              }}>
                <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: 4 }}>
                  {r.registrar} AUM
                </div>
                <div style={{ fontSize: 20, fontWeight: 800, color: 'var(--color-text-primary)' }}>
                  {formatCurrency(r.aum, true)}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
