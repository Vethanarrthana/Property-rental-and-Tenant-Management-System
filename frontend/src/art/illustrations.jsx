/* Self-contained illustrations. No external images, so they load instantly and work offline. */

const C = {
  pine: "#1f5e4b", pineDark: "#17483a", pineSoft: "#dcebe4", sage: "#8fb8a6",
  amber: "#d9962b", amberSoft: "#f8ecd4", paper: "#f4f6f3", ink: "#17212b", muted: "#8a98a3",
  white: "#ffffff", line: "#d9dfda", sky: "#e9f2ef",
};

const Sky = ({ w, h }) => (
  <>
    <rect width={w} height={h} rx="20" fill={C.sky} />
    <circle cx={w * 0.82} cy={h * 0.22} r={h * 0.1} fill={C.amberSoft} />
    <circle cx={w * 0.82} cy={h * 0.22} r={h * 0.065} fill={C.amber} opacity="0.85" />
  </>
);

export function HouseArt({ className = "" }) {
  return (
    <svg viewBox="0 0 240 180" className={className} role="img" aria-label="A house with a garden">
      <Sky w={240} h={180} />
      <rect x="0" y="150" width="240" height="30" rx="0" fill={C.sage} opacity="0.5" />
      <rect x="48" y="78" width="144" height="82" rx="4" fill={C.white} stroke={C.line} />
      <path d="M32 84 L120 26 L208 84 Z" fill={C.pine} />
      <path d="M32 84 L120 26 L208 84" fill="none" stroke={C.pineDark} strokeWidth="2" strokeLinejoin="round" />
      <rect x="104" y="112" width="32" height="48" rx="3" fill={C.pineDark} />
      <circle cx="130" cy="138" r="2" fill={C.amber} />
      <rect x="66" y="100" width="26" height="22" rx="3" fill={C.pineSoft} stroke={C.sage} />
      <rect x="148" y="100" width="26" height="22" rx="3" fill={C.pineSoft} stroke={C.sage} />
      <path d="M66 111 H92 M79 100 V122" stroke={C.sage} strokeWidth="1.5" />
      <path d="M148 111 H174 M161 100 V122" stroke={C.sage} strokeWidth="1.5" />
      <circle cx="58" cy="138" r="10" fill={C.sage} /><rect x="56" y="138" width="4" height="12" fill={C.pineDark} />
      <circle cx="190" cy="134" r="12" fill={C.sage} /><rect x="188" y="134" width="4" height="16" fill={C.pineDark} />
    </svg>
  );
}

export function BuildingArt({ className = "" }) {
  const rows = [0, 1, 2, 3, 4];
  return (
    <svg viewBox="0 0 240 180" className={className} role="img" aria-label="An apartment building">
      <Sky w={240} h={180} />
      <rect x="0" y="150" width="240" height="30" fill={C.sage} opacity="0.5" />
      <rect x="70" y="28" width="100" height="124" rx="4" fill={C.pine} />
      {rows.map((r) => [0, 1, 2].map((c) => (
        <rect key={`${r}-${c}`} x={82 + c * 28} y={42 + r * 22} width="16" height="12" rx="2"
          fill={(r + c) % 3 === 0 ? C.amber : C.pineSoft} opacity={(r + c) % 3 === 0 ? 0.95 : 1} />
      )))}
      <rect x="110" y="128" width="20" height="24" rx="2" fill={C.pineDark} />
      <rect x="40" y="82" width="34" height="70" rx="3" fill={C.sage} />
      <rect x="166" y="66" width="36" height="86" rx="3" fill={C.sage} opacity="0.85" />
    </svg>
  );
}

export function PgArt({ className = "" }) {
  return (
    <svg viewBox="0 0 240 180" className={className} role="img" aria-label="A shared room building">
      <Sky w={240} h={180} />
      <rect x="0" y="150" width="240" height="30" fill={C.sage} opacity="0.5" />
      <rect x="50" y="40" width="140" height="110" rx="6" fill={C.white} stroke={C.line} />
      <rect x="50" y="40" width="140" height="16" rx="6" fill={C.pine} />
      {[0, 1, 2].map((i) => (
        <g key={i}>
          <rect x={64 + i * 44} y="68" width="32" height="34" rx="3" fill={C.pineSoft} stroke={C.sage} />
          <circle cx={80 + i * 44} cy="85" r="5" fill={C.amber} />
          <rect x={72 + i * 44} y="92" width="16" height="8" rx="2" fill={C.pine} />
        </g>
      ))}
      <rect x="104" y="120" width="32" height="30" rx="3" fill={C.pineDark} />
    </svg>
  );
}

export function ShopArt({ className = "" }) {
  return (
    <svg viewBox="0 0 240 180" className={className} role="img" aria-label="A commercial shop">
      <Sky w={240} h={180} />
      <rect x="0" y="150" width="240" height="30" fill={C.sage} opacity="0.5" />
      <rect x="44" y="80" width="152" height="70" rx="4" fill={C.white} stroke={C.line} />
      <path d="M36 80 L44 56 H196 L204 80 Z" fill={C.amber} />
      {[0, 1, 2, 3, 4, 5, 6].map((i) => (
        <rect key={i} x={36 + i * 24} y="72" width="12" height="8" fill={i % 2 ? C.white : C.amber} opacity={i % 2 ? 0.9 : 0} />
      ))}
      <rect x="62" y="104" width="62" height="46" rx="3" fill={C.pineSoft} stroke={C.sage} />
      <rect x="140" y="112" width="40" height="38" rx="3" fill={C.pineDark} />
    </svg>
  );
}

export const PROPERTY_ART = { house: HouseArt, apartment_building: BuildingArt, pg: PgArt, commercial: ShopArt };

/** Simple line art for empty states. */
const EMPTY = {
  properties: (
    <g>
      <rect x="40" y="70" width="160" height="90" rx="6" fill="#fff" stroke="#d9dfda" />
      <path d="M32 76 L120 30 L208 76 Z" fill="#1f5e4b" />
      <rect x="104" y="110" width="32" height="50" rx="3" fill="#17483a" />
      <circle cx="170" cy="60" r="16" fill="#f8ecd4" />
    </g>
  ),
  tenants: (
    <g>
      <circle cx="88" cy="70" r="22" fill="#1f5e4b" />
      <path d="M50 150 Q88 98 126 150 Z" fill="#8fb8a6" />
      <circle cx="152" cy="82" r="18" fill="#d9962b" />
      <path d="M120 150 Q152 110 184 150 Z" fill="#f8ecd4" stroke="#d9962b" />
    </g>
  ),
  rent: (
    <g>
      <ellipse cx="120" cy="140" rx="60" ry="14" fill="#8fb8a6" />
      <ellipse cx="120" cy="124" rx="60" ry="14" fill="#1f5e4b" />
      <ellipse cx="120" cy="108" rx="60" ry="14" fill="#2f7a63" />
      <circle cx="120" cy="66" r="28" fill="#d9962b" />
      <text x="120" y="75" textAnchor="middle" fontSize="28" fontWeight="700" fill="#fff" fontFamily="sans-serif">₹</text>
    </g>
  ),
  repairs: (
    <g>
      <circle cx="120" cy="90" r="40" fill="none" stroke="#1f5e4b" strokeWidth="14" strokeDasharray="14 10" />
      <circle cx="120" cy="90" r="20" fill="#d9962b" />
      <circle cx="120" cy="90" r="7" fill="#fff" />
    </g>
  ),
  documents: (
    <g>
      <rect x="66" y="34" width="108" height="130" rx="8" fill="#fff" stroke="#d9dfda" />
      <rect x="82" y="60" width="76" height="8" rx="4" fill="#8fb8a6" />
      <rect x="82" y="78" width="60" height="8" rx="4" fill="#dcebe4" />
      <rect x="82" y="96" width="70" height="8" rx="4" fill="#dcebe4" />
      <circle cx="150" cy="138" r="14" fill="#d9962b" />
    </g>
  ),
};

export function EmptyArt({ kind = "properties", className = "" }) {
  return (
    <svg viewBox="0 0 240 180" className={className} aria-hidden="true">
      <rect x="20" y="20" width="200" height="150" rx="16" fill="#e9f2ef" />
      {EMPTY[kind] ?? EMPTY.properties}
    </svg>
  );
}

/** Initials avatar with a stable colour per name. */
export function Avatar({ name = "", size = 36 }) {
  const initials = name.split(" ").filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join("") || "?";
  const palette = ["#1f5e4b", "#2f7a63", "#a96a10", "#17483a", "#5d6b76", "#8a5a14"];
  const hash = [...name].reduce((a, c) => a + c.charCodeAt(0), 0);
  return (
    <span aria-hidden="true" style={{ width: size, height: size, background: palette[hash % palette.length], fontSize: size * 0.38 }}
      className="inline-flex shrink-0 items-center justify-center rounded-full font-semibold text-white">{initials}</span>
  );
}
