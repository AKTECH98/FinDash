'use client';

import React from 'react';

interface RegistrarFilterProps {
  value: string;
  onChange: (val: string) => void;
}

const OPTIONS = [
  { value: 'ALL', label: 'All' },
  { value: 'CAMS', label: 'CAMS' },
  { value: 'KFINTECH', label: 'KFintech' },
];

export default function RegistrarFilter({ value, onChange }: RegistrarFilterProps) {
  return (
    <div className="registrar-chips">
      {OPTIONS.map(opt => (
        <button
          key={opt.value}
          className={`registrar-chip ${value === opt.value ? 'active' : ''}`}
          onClick={() => onChange(opt.value)}
        >
          {opt.label}
        </button>
      ))}
    </div>
  );
}
