'use client';

import React from 'react';
import { useArn } from '@/components/ArnContext';

export default function ArnSelector({ collapsed }: { collapsed?: boolean }) {
  const { selectedArn, setSelectedArn, arns, loading } = useArn();

  if (collapsed) {
    return (
      <div
        title={selectedArn === 'ALL' ? 'All ARNs' : selectedArn}
        style={{
          padding: '8px 12px',
          fontSize: 10,
          fontWeight: 600,
          color: 'var(--color-text-muted)',
          textAlign: 'center',
          borderTop: '1px solid var(--color-border)',
        }}
      >
        {selectedArn === 'ALL' ? 'ALL' : selectedArn.replace('ARN-', '')}
      </div>
    );
  }

  return (
    <div style={{
      padding: '12px 16px',
      borderTop: '1px solid var(--color-border)',
      background: 'var(--color-bg)',
    }}>
      <div style={{
        fontSize: 10, fontWeight: 600, color: 'var(--color-text-muted)',
        textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: 8,
      }}>
        ARN Filter
      </div>
      <select
        value={selectedArn}
        onChange={e => setSelectedArn(e.target.value)}
        disabled={loading}
        style={{
          width: '100%',
          padding: '8px 10px',
          fontSize: 12,
          fontWeight: 500,
          borderRadius: 'var(--radius-md)',
          border: '1px solid var(--color-border)',
          background: 'var(--color-surface)',
          color: 'var(--color-text-primary)',
          cursor: 'pointer',
        }}
      >
        <option value="ALL">All ARNs</option>
        {arns.map(arn => (
          <option key={arn} value={arn}>{arn}</option>
        ))}
      </select>
    </div>
  );
}
