import React from 'react';

/**
 * Connected Nexus "N" geometric brand mark (Documents + Databases + Verified AI).
 */
export default function NexusLogo({ className = 'h-7 w-7', variant = 'dark' }) {
  const bg = variant === 'blue' ? '#2563EB' : '#0F172A';
  const accentNode = variant === 'blue' ? '#93C5FD' : '#3B82F6';

  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 32 32"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <rect width="32" height="32" rx="8" fill={bg} />
      <path
        d="M9.5 22.5V9.5L22.5 22.5V9.5"
        stroke="#F8FAFC"
        strokeWidth="2.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="9.5" cy="9.5" r="2.4" fill={accentNode} />
      <circle cx="22.5" cy="22.5" r="2.4" fill={accentNode} />
      <circle cx="22.5" cy="9.5" r="2.4" fill="#34D399" />
      <circle cx="9.5" cy="22.5" r="2" fill="#F8FAFC" />
    </svg>
  );
}
