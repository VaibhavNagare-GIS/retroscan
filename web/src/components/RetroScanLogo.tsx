import React from "react";

interface RetroScanLogoProps {
  size?: number;
  showWordmark?: boolean;
  className?: string;
}

/**
 * Option 1A refined mark: cautionary road sign triangle + detection viewfinder brackets
 * + tapered optical horizontal laser-scan beam emitting from a left sensor dot (reads clearly
 * as scanning a road sign rather than crossing it out).
 */
export const RetroScanLogo: React.FC<RetroScanLogoProps> = ({
  size = 34,
  showWordmark = true,
  className = "",
}) => {
  return (
    <span className={`inline-flex items-center gap-2.5 select-none ${className}`}>
      <svg
        width={size}
        height={size}
        viewBox="0 0 64 64"
        fill="none"
        aria-hidden="true"
        className="shrink-0"
      >
        {/* Corner detection brackets framing the traffic sign */}
        <path d="M9 17V9H17" stroke="#1E242E" strokeWidth="2.4" strokeLinecap="square" />
        <path d="M47 9H55V17" stroke="#1E242E" strokeWidth="2.4" strokeLinecap="square" />
        <path d="M9 47V55H17" stroke="#1E242E" strokeWidth="2.4" strokeLinecap="square" />
        <path d="M47 55H55V47" stroke="#1E242E" strokeWidth="2.4" strokeLinecap="square" />

        {/* Unmistakable cautionary highway triangle */}
        <path
          d="M32 13L50.5 46.2C51.4 47.9 50.2 50 48.2 50H15.8C13.8 50 12.6 47.9 13.5 46.2L32 13Z"
          fill="#FFFFFF"
          stroke="#E85222"
          strokeWidth="4.2"
          strokeLinejoin="round"
        />

        {/* Right-curve traffic sign arrow */}
        <path
          d="M28 43.2V34.5C28 31.6 30.3 29.2 33.2 29.2H36.2"
          stroke="#1E242E"
          strokeWidth="3.4"
          strokeLinecap="round"
        />
        <path d="M33.2 24.6L40.2 29.2L33.2 33.8Z" fill="#1E242E" />

        {/* Tapered optical laser-scan swath from left emitter onto sign face */}
        <polygon points="5,35.5 58,31.5 58,40.5 5,36.5" fill="#E85222" opacity="0.22" />
        <line
          x1="5"
          y1="36"
          x2="58"
          y2="36"
          stroke="#E85222"
          strokeWidth="2.1"
          strokeLinecap="round"
        />
        {/* Sensor emitter point and 3 bright optical return hits on the sign face */}
        <circle cx="5.2" cy="36" r="2.7" fill="#1E242E" />
        <circle cx="24.5" cy="36" r="1.9" fill="#FFFFFF" stroke="#E85222" strokeWidth="1.3" />
        <circle cx="32" cy="36" r="2.1" fill="#FFFFFF" stroke="#E85222" strokeWidth="1.3" />
        <circle cx="39.5" cy="36" r="1.9" fill="#FFFFFF" stroke="#E85222" strokeWidth="1.3" />
      </svg>
      {showWordmark && (
        <span className="font-display font-bold text-[19px] tracking-[-0.02em] leading-none text-[#1E242E]">
          RETROSCAN
        </span>
      )}
    </span>
  );
};
