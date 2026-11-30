import React from "react";

interface BrandLogoProps {
  size?: number;
  className?: string;
}

export const BrandLogo: React.FC<BrandLogoProps> = ({ size = 38, className = "" }) => {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      className={className}
      aria-label="Valorant POV Extractor Logo"
    >
      <defs>
        <linearGradient id="valoGradComp" x1="8" y1="6" x2="56" y2="58" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#ff4655" />
          <stop offset="100%" stopColor="#e11d48" />
        </linearGradient>
        <linearGradient id="cyanAccentComp" x1="16" y1="16" x2="48" y2="48" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#38bdf8" />
          <stop offset="100%" stopColor="#10b981" />
        </linearGradient>
      </defs>
      <path
        d="M12 6H52L58 12V46L46 58H12L6 52V12L12 6Z"
        fill="#0e1420"
        stroke="url(#valoGradComp)"
        strokeWidth="2.5"
      />
      <path d="M18 19L32 39L46 19H38.5L32 29L25.5 19H18Z" fill="url(#valoGradComp)" />
      <circle cx="32" cy="43" r="4" fill="none" stroke="url(#cyanAccentComp)" strokeWidth="2.2" />
      <path
        d="M32 10V15M32 49V54M11 32H17M47 32H53"
        stroke="#f8fafc"
        strokeWidth="2"
        strokeLinecap="round"
        opacity="0.8"
      />
    </svg>
  );
};
