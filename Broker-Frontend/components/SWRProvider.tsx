'use client';

import { SWRConfig } from 'swr';
import { fetchAPI } from '@/lib/api';

const globalFetcher = (url: string) => fetchAPI(url);

export function SWRProvider({ children }: { children: React.ReactNode }) {
  return (
    <SWRConfig value={{ fetcher: globalFetcher, revalidateOnFocus: false }}>
      {children}
    </SWRConfig>
  );
}
