type Variant = 'ring' | 'sun' | 'squiggle' | 'dots';

// Small hand-drawn accents. Decorative only.
export function Doodle({ variant, className = '' }: { variant: Variant; className?: string }) {
  const common = { fill: 'none', stroke: 'currentColor', strokeWidth: 2, strokeLinecap: 'round' as const };
  return (
    <svg aria-hidden viewBox="0 0 120 120" className={`pointer-events-none absolute text-forest/25 ${className}`}>
      {variant === 'ring' && <circle cx="60" cy="60" r="50" {...common} strokeDasharray="4 9" />}
      {variant === 'sun' && (
        <g {...common}>
          <circle cx="60" cy="60" r="22" />
          {[0, 45, 90, 135, 180, 225, 270, 315].map((a) => (
            <line key={a} x1="60" y1="22" x2="60" y2="8" transform={`rotate(${a} 60 60)`} />
          ))}
        </g>
      )}
      {variant === 'squiggle' && <path d="M8 60 Q 22 30 36 60 T 64 60 T 92 60 T 116 60" {...common} />}
      {variant === 'dots' && (
        <g fill="currentColor">
          {Array.from({ length: 9 }).map((_, i) => (
            <circle key={i} cx={20 + (i % 3) * 40} cy={20 + Math.floor(i / 3) * 40} r="3" />
          ))}
        </g>
      )}
    </svg>
  );
}
