'use client';

import React, { useState, useEffect } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import {
  LayoutDashboard, TrendingUp, Briefcase, ArrowLeftRight,
  Users, PieChart, BookOpen, ChevronLeft, ChevronRight,
  Database,
} from 'lucide-react';
import { API_BASE, formatDate } from '@/lib/api';
import ArnSelector from '@/components/ArnSelector';

const NAV_ITEMS = [
  { href: '/',               icon: LayoutDashboard, label: 'Overview' },
  { href: '/aum',            icon: PieChart,         label: 'AUM Report' },
  { href: '/aum/growth',     icon: TrendingUp,       label: 'AUM Growth' },
  { href: '/portfolio',      icon: Briefcase,        label: 'Portfolio' },
  { href: '/transactions',   icon: ArrowLeftRight,   label: 'Transactions' },
  { href: '/clients',        icon: Users,            label: 'Clients' },
  { href: '/schemes',        icon: BookOpen,         label: 'Schemes' },
];

export default function Sidebar() {
  const pathname  = usePathname();
  const [collapsed, setCollapsed]   = useState(false);
  const [etlStatus, setEtlStatus]   = useState<{ status: string; completed_at?: string } | null>(null);

  useEffect(() => {
    fetch(`${API_BASE}/api/etl/status`)
      .then(r => r.json())
      .then(setEtlStatus)
      .catch(() => {});
  }, []);

  const width = collapsed ? 'var(--sidebar-collapsed)' : 'var(--sidebar-width)';

  return (
    <aside style={{
      position: 'fixed', top: 0, left: 0, bottom: 0,
      width, zIndex: 100, background: 'var(--color-surface)',
      borderRight: '1px solid var(--color-border)',
      display: 'flex', flexDirection: 'column',
      transition: 'width var(--transition-slow)',
      overflow: 'hidden',
    }}>
      {/* Logo / Brand */}
      <div style={{
        padding: collapsed ? '18px 12px' : '18px 20px',
        borderBottom: '1px solid var(--color-border)',
        display: 'flex', alignItems: 'center', gap: 10,
        minHeight: 64,
      }}>
        <div style={{
          width: 34, height: 34, borderRadius: 10, flexShrink: 0,
          background: 'linear-gradient(135deg, var(--color-primary), var(--color-accent))',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
        }}>
          <Database size={18} color="white" />
        </div>
        {!collapsed && (
          <div>
            <div style={{ fontWeight: 800, fontSize: 14, letterSpacing: '-0.01em', color: 'var(--color-text-primary)' }}>
              FinDash
            </div>
            <div style={{ fontSize: 10, color: 'var(--color-text-muted)', fontWeight: 500 }}>
              Broker Portal
            </div>
          </div>
        )}
      </div>

      {/* Navigation */}
      <nav style={{ flex: 1, padding: '12px 8px', overflowY: 'auto' }}>
        {NAV_ITEMS.map(({ href, icon: Icon, label }) => {
          const active = href === '/' ? pathname === '/' : pathname.startsWith(href);
          return (
            <Link key={href} href={href} style={{
              display: 'flex', alignItems: 'center',
              gap: collapsed ? 0 : 10,
              padding: collapsed ? '10px 13px' : '10px 12px',
              borderRadius: 'var(--radius-md)',
              marginBottom: 2,
              textDecoration: 'none',
              background: active ? 'var(--color-primary-bg)' : 'transparent',
              color: active ? 'var(--color-primary-dark)' : 'var(--color-text-secondary)',
              fontWeight: active ? 600 : 500,
              fontSize: 13,
              transition: 'all var(--transition-fast)',
              justifyContent: collapsed ? 'center' : 'flex-start',
            }}
              onMouseEnter={e => {
                if (!active) (e.currentTarget as HTMLElement).style.background = 'var(--color-surface-hover)';
              }}
              onMouseLeave={e => {
                if (!active) (e.currentTarget as HTMLElement).style.background = 'transparent';
              }}
            >
              <Icon size={18} style={{ flexShrink: 0 }} />
              {!collapsed && <span>{label}</span>}
            </Link>
          );
        })}
      </nav>

      <ArnSelector collapsed={collapsed} />

      {!collapsed && (
        <div style={{
          padding: '12px 16px', borderTop: '1px solid var(--color-border)',
          background: 'var(--color-bg)',
        }}>
          <div style={{ fontSize: 10, fontWeight: 600, color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 8 }}>
            Last updated
          </div>
          <div style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>
            {etlStatus?.completed_at
              ? formatDate(etlStatus.completed_at)
              : '—'}
          </div>
        </div>
      )}

      {/* Collapse toggle */}
      <button
        onClick={() => setCollapsed(!collapsed)}
        style={{
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          padding: 12, border: 'none', background: 'transparent',
          cursor: 'pointer', color: 'var(--color-text-muted)',
          borderTop: '1px solid var(--color-border)',
        }}
        title={collapsed ? 'Expand' : 'Collapse'}
      >
        {collapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
      </button>
    </aside>
  );
}
