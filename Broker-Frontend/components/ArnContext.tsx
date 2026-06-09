'use client';

import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { API_BASE } from '@/lib/api';

const STORAGE_KEY = 'findash-selected-arn';

const INVALID_ARNS = new Set(['0', 'NOT PROVIDED']);

function isValidArn(arn: string): boolean {
  return arn === 'ALL' || (arn.startsWith('ARN-') && !INVALID_ARNS.has(arn));
}

type ArnContextValue = {
  selectedArn: string;
  setSelectedArn: (arn: string) => void;
  arns: string[];
  loading: boolean;
  withArn: (path: string) => string;
};

const ArnContext = createContext<ArnContextValue | null>(null);

export function ArnProvider({ children }: { children: React.ReactNode }) {
  const [selectedArn, setSelectedArnState] = useState('ALL');
  const [arns, setArns] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    try {
      const stored = localStorage.getItem(STORAGE_KEY);
      if (stored && isValidArn(stored)) setSelectedArnState(stored);
    } catch { /* ignore */ }
  }, []);

  useEffect(() => {
    fetch(`${API_BASE}/api/arns`)
      .then(r => r.json())
      .then((d: { arns?: string[] }) => {
        const list = (d.arns ?? []).filter(a => isValidArn(a));
        setArns(list);
      })
      .catch(() => setArns([]))
      .finally(() => setLoading(false));
  }, []);

  const setSelectedArn = useCallback((arn: string) => {
    const next = isValidArn(arn) ? arn : 'ALL';
    setSelectedArnState(next);
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch { /* ignore */ }
  }, []);

  const withArn = useCallback((path: string) => {
    const sep = path.includes('?') ? '&' : '?';
    return `${path}${sep}arn=${encodeURIComponent(selectedArn)}`;
  }, [selectedArn]);

  return (
    <ArnContext.Provider value={{ selectedArn, setSelectedArn, arns, loading, withArn }}>
      {children}
    </ArnContext.Provider>
  );
}

export function useArn() {
  const ctx = useContext(ArnContext);
  if (!ctx) throw new Error('useArn must be used within ArnProvider');
  return ctx;
}
