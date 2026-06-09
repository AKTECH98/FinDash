'use client';

import React from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';

interface PaginationProps {
  page:       number;
  limit:      number;
  total:      number;
  onPage:     (p: number) => void;
  onLimit?:   (l: number) => void;
}

export default function Pagination({ page, limit, total, onPage, onLimit }: PaginationProps) {
  const totalPages = Math.ceil(total / limit);
  const from = (page - 1) * limit + 1;
  const to   = Math.min(page * limit, total);

  return (
    <div className="pagination">
      <span className="pagination-info">
        Showing {from.toLocaleString()}–{to.toLocaleString()} of{' '}
        <strong>{total.toLocaleString()}</strong> records
      </span>

      <div className="pagination-controls">
        {onLimit && (
          <select
            className="input select"
            style={{ width: 'auto', padding: '4px 28px 4px 10px', fontSize: 12 }}
            value={limit}
            onChange={e => { onLimit(Number(e.target.value)); onPage(1); }}
          >
            {[25, 50, 100, 200].map(n => (
              <option key={n} value={n}>{n} / page</option>
            ))}
          </select>
        )}
        <button className="btn btn-ghost btn-icon" onClick={() => onPage(page - 1)} disabled={page <= 1}>
          <ChevronLeft size={14} />
        </button>
        <span style={{ fontSize: 13, color: 'var(--color-text-secondary)' }}>
          {page} / {totalPages}
        </span>
        <button className="btn btn-ghost btn-icon" onClick={() => onPage(page + 1)} disabled={page >= totalPages}>
          <ChevronRight size={14} />
        </button>
      </div>
    </div>
  );
}
