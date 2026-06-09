import type { Metadata } from 'next';
import './globals.css';
import Sidebar from '@/components/Sidebar';
import { ArnProvider } from '@/components/ArnContext';
import { SWRProvider } from '@/components/SWRProvider';

export const metadata: Metadata = {
  title: 'FinDash — Broker Financial Dashboard',
  description: 'Comprehensive mutual fund broker dashboard for AUM, portfolio, and transactions',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <div className="app-shell">
          <ArnProvider>
            <Sidebar />
            <main className="main-content">
              <SWRProvider>
                <div className="page-content">
                  {children}
                </div>
              </SWRProvider>
            </main>
          </ArnProvider>
        </div>
      </body>
    </html>
  );
}
