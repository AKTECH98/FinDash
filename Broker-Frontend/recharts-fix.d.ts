// Relax Recharts Tooltip formatter types globally
// eslint-disable-next-line @typescript-eslint/no-explicit-any
declare module 'recharts' {
  interface TooltipProps<TValue, TName> {
    formatter?: (value: any, name?: any, item?: any, index?: any, payload?: any) => any;
    labelFormatter?: (label: any, payload?: any) => any;
  }
}

export {};
