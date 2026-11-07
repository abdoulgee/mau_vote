/**
 * MAU VOTE artwork: original inline SVG in the palette (royal blue, charcoal,
 * soft tints). Inline SVG needs no network request and no CSP exception.
 * Every piece is decorative (aria-hidden); the text around it says the same.
 */

const BLUE = "#3d4bf5";
const BLUE_DARK = "#1f2cc1";
const BLUE_SOFT = "#c5cafb";
const BLUE_TINT = "#e2e4fd";
const CHARCOAL = "#1c1c22";

/** The logo: a ticked ballot slip going into a ballot box, on royal blue. */
export function LogoMark({ className = "size-8" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <rect width="32" height="32" rx="9" fill={BLUE} />
      <rect x="10.5" y="4.5" width="11" height="12.5" rx="1.8" fill="#fff" transform="rotate(-6 16 10.75)" />
      <path d="M13.3 10.6l2 2 3.9-4.2" fill="none" stroke={BLUE} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      <rect x="5.5" y="15" width="21" height="12.5" rx="3" fill="#fff" />
      <rect x="10" y="17.6" width="12" height="1.9" rx=".95" fill={BLUE_DARK} />
      <rect x="9" y="22.5" width="14" height="1.4" rx=".7" fill={BLUE_SOFT} />
    </svg>
  );
}

function Person({ x, y, r, skin, shirt, ring }: { x: number; y: number; r: number; skin: string; shirt: string; ring: string }) {
  // A friendly avatar: tinted disc, head and shoulders, clipped to the circle.
  const id = `p${x}${y}`;
  return (
    <g>
      <clipPath id={id}>
        <circle cx={x} cy={y} r={r} />
      </clipPath>
      <circle cx={x} cy={y} r={r + 3} fill={ring} opacity=".9" />
      <circle cx={x} cy={y} r={r} fill={ring} />
      <g clipPath={`url(#${id})`}>
        <ellipse cx={x} cy={y + r * 0.95} rx={r * 0.78} ry={r * 0.6} fill={shirt} />
        <circle cx={x} cy={y - r * 0.12} r={r * 0.36} fill={skin} />
      </g>
    </g>
  );
}

function Tick({ x, y, size = 13 }: { x: number; y: number; size?: number }) {
  const s = size / 13;
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <circle r="9" fill={BLUE} stroke="#fff" strokeWidth="2.5" />
      <path d="M-3.6 .2l2.4 2.4 4.8-5" fill="none" stroke="#fff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
    </g>
  );
}

/** Home hero: a ballot box with a slip going in, students around it, all ticked. */
export function HeroArt({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 320 230" className={className} aria-hidden>
      <circle cx="160" cy="118" r="96" fill={BLUE} opacity=".16" />
      <circle cx="160" cy="118" r="64" fill={BLUE} opacity=".18" />
      {/* sparkles */}
      <path d="M58 40l3 7 7 3-7 3-3 7-3-7-7-3 7-3z" fill={BLUE_SOFT} />
      <path d="M268 150l2 5 5 2-5 2-2 5-2-5-5-2 5-2z" fill={BLUE_SOFT} />
      <circle cx="252" cy="44" r="3" fill="#fcd34d" />
      <circle cx="74" cy="176" r="3.5" fill="#6ee7b7" />
      {/* ballot slip */}
      <g transform="rotate(-8 160 70)">
        <rect x="131" y="34" width="58" height="70" rx="8" fill="#fff" />
        <rect x="142" y="47" width="36" height="5" rx="2.5" fill={BLUE_TINT} />
        <rect x="142" y="58" width="26" height="5" rx="2.5" fill={BLUE_TINT} />
        <path d="M147 79l8 8 16-17" fill="none" stroke={BLUE} strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" />
      </g>
      {/* ballot box */}
      <path d="M104 104h112l10 22H94z" fill={BLUE_DARK} />
      <rect x="94" y="124" width="132" height="80" rx="12" fill={BLUE} />
      <rect x="128" y="110" width="64" height="7" rx="3.5" fill={CHARCOAL} />
      <rect x="138" y="152" width="44" height="26" rx="6" fill="#fff" opacity=".18" />
      <path d="M152 165l6 6 11-12" fill="none" stroke="#fff" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />
      {/* students */}
      <Person x={46} y={98} r={20} skin="#8d5a3b" shirt="#f59e0b" ring="#fde68a" />
      <Tick x={62} y={83} />
      <Person x={274} y={88} r={22} skin="#5c3a26" shirt="#10b981" ring="#a7f3d0" />
      <Tick x={292} y={72} />
      <Person x={70} y={186} r={17} skin="#a86b48" shirt="#ec4899" ring="#fbcfe8" />
      <Person x={256} y={192} r={19} skin="#6b4430" shirt="#8b5cf6" ring="#ddd6fe" />
      <Tick x={271} y={178} />
    </svg>
  );
}

/** Shown after a vote is recorded: a large tick with confetti. */
export function VoteDoneArt({ className }: { className?: string }) {
  const confetti = [
    [40, 40, "#fcd34d"], [196, 34, "#6ee7b7"], [24, 120, BLUE_SOFT], [214, 116, "#f9a8d4"],
    [60, 178, "#93c5fd"], [176, 182, "#fcd34d"], [116, 16, "#f9a8d4"], [120, 206, "#6ee7b7"],
  ] as const;
  return (
    <svg viewBox="0 0 240 220" className={className} aria-hidden>
      {confetti.map(([x, y, c], i) => (
        <rect key={i} x={x} y={y} width="10" height="6" rx="3" fill={c} transform={`rotate(${i * 37} ${x + 5} ${y + 3})`} />
      ))}
      <circle cx="120" cy="110" r="78" fill={BLUE_TINT} />
      <circle cx="120" cy="110" r="56" fill={BLUE} />
      <path d="M95 111l17 17 34-36" fill="none" stroke="#fff" strokeWidth="11" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/** Sign-in: a shield with a tick, for the staff login. */
export function SecureArt({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 200 150" className={className} aria-hidden>
      <rect x="22" y="38" width="156" height="92" rx="18" fill="#fff" />
      <rect x="40" y="62" width="64" height="8" rx="4" fill={BLUE_TINT} />
      <rect x="40" y="80" width="48" height="8" rx="4" fill={BLUE_TINT} />
      <rect x="40" y="98" width="56" height="8" rx="4" fill={BLUE_TINT} />
      <path d="M140 22l34 12v26c0 24-15 40-34 48-19-8-34-24-34-48V34z" fill={BLUE} />
      <path d="M126 64l10 10 20-21" fill="none" stroke="#fff" strokeWidth="7" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="30" cy="22" r="4" fill="#fcd34d" />
      <circle cx="186" cy="128" r="4" fill="#6ee7b7" />
    </svg>
  );
}

/** Empty states: an open, empty box. */
export function EmptyArt({ className = "h-28" }: { className?: string }) {
  return (
    <svg viewBox="0 0 160 120" className={className} aria-hidden>
      <ellipse cx="80" cy="104" rx="54" ry="8" fill="#e8e8ec" />
      <path d="M36 50l44-16 44 16v44l-44 14-44-14z" fill="#fff" stroke="#d6d6dc" strokeWidth="2" strokeLinejoin="round" />
      <path d="M36 50l44 14 44-14M80 64v44" fill="none" stroke="#d6d6dc" strokeWidth="2" strokeLinejoin="round" />
      <path d="M36 50L22 34l44-14 14 14M124 50l14-16-44-14-14 14" fill={BLUE_TINT} stroke={BLUE_SOFT} strokeWidth="2" strokeLinejoin="round" />
      <circle cx="120" cy="18" r="4" fill={BLUE_SOFT} />
      <circle cx="40" cy="12" r="3" fill="#fcd34d" />
    </svg>
  );
}

/** A department "logo": its code on a tint picked from the code, so it is stable. */
export function DepartmentMark({ code, className = "size-12" }: { code: string; className?: string }) {
  const tints = [
    ["#e2e4fd", "#1f2cc1"], ["#fef3c7", "#92400e"], ["#d1fae5", "#065f46"],
    ["#fce7f3", "#9d174d"], ["#e0f2fe", "#075985"], ["#ede9fe", "#5b21b6"],
  ];
  let hash = 0;
  for (const ch of code) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  const [bg, fg] = tints[hash % tints.length];
  return (
    <span
      aria-hidden
      className={`grid shrink-0 place-items-center rounded-2xl text-xs font-bold tracking-wide ${className}`}
      style={{ background: bg, color: fg }}
    >
      {code}
    </span>
  );
}
