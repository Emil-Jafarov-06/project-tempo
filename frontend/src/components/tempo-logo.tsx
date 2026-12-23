import { cn } from "@/lib/utils";

interface TempoLogoProps {
  className?: string;
}

export function TempoLogo({ className }: TempoLogoProps) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 64 64"
      fill="none"
      aria-hidden="true"
      className={cn("h-8 w-8 shrink-0", className)}
    >
      <defs>
        <linearGradient id="tempo-logo-bg" x1="6" y1="4" x2="58" y2="60" gradientUnits="userSpaceOnUse">
          <stop offset="0%" style={{ stopColor: "rgb(var(--accent-600))" }} />
          <stop offset="55%" style={{ stopColor: "rgb(var(--accent-500))" }} />
          <stop offset="100%" style={{ stopColor: "rgb(var(--accent-700))" }} />
        </linearGradient>
        <linearGradient id="tempo-logo-gloss" x1="32" y1="0" x2="32" y2="34" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.22" />
          <stop offset="100%" stopColor="#FFFFFF" stopOpacity="0" />
        </linearGradient>
      </defs>
      <rect x="2" y="2" width="60" height="60" rx="16" fill="url(#tempo-logo-bg)" />
      <rect x="2.5" y="2.5" width="59" height="59" rx="15.5" stroke="#FFFFFF" strokeOpacity="0.18" />
      <path
        d="M18 3h28a15 15 0 0 1 15 15v10c-14 6-44 6-58 0V18A15 15 0 0 1 18 3Z"
        fill="url(#tempo-logo-gloss)"
      />
      <rect x="14" y="17" width="28" height="7" rx="3.5" fill="#FFFFFF" />
      <rect x="24.5" y="28" width="7" height="20" rx="3.5" fill="#FFFFFF" />
      <rect x="35.5" y="28" width="14.5" height="7" rx="3.5" fill="#FFFFFF" fillOpacity="0.72" />
      <rect x="35.5" y="39" width="9" height="7" rx="3.5" fill="#FFFFFF" fillOpacity="0.48" />
      <path
        d="M49 12.5L50.3 16.2L54 17.5L50.3 18.8L49 22.5L47.7 18.8L44 17.5L47.7 16.2L49 12.5Z"
        fill="#E0E7FF"
      />
    </svg>
  );
}
