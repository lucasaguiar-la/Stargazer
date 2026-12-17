// The landing's star map: one constellation per collected language, the hottest theme
// of the week and the "you are here" point. Decorative positions, real labels.

const STAR = 'M128 24Q143 93 212 108Q140.0 127.5 128 234Q116.0 127.5 44 108Q113 93 128 24Z'
const DEFAULT_LANGUAGES = ['typescript', 'python', 'rust', 'go']

const CONSTELLATIONS = [
  {
    label: [62, 226],
    lines: 'M92 118L140 92L176 134L128 170L84 196M128 170L92 118',
    stars: [[92, 118, 4], [140, 92, 3], [176, 134, 5], [128, 170, 3], [84, 196, 2.5]],
  },
  {
    label: [422, 184],
    lines: 'M426 72L474 98L460 150L516 138M426 72L410 128L460 150',
    stars: [[426, 72, 5], [474, 98, 3], [460, 150, 4], [516, 138, 2.5], [410, 128, 3]],
  },
  {
    label: [66, 448],
    lines: 'M90 336L150 360L138 420L80 404M138 420L196 410',
    stars: [[90, 336, 4], [150, 360, 3], [138, 420, 5], [80, 404, 2.5], [196, 410, 3]],
  },
  {
    label: [404, 462],
    lines: 'M400 330L452 364L420 420M452 364L488 430',
    stars: [[400, 330, 3], [452, 364, 5], [420, 420, 3], [488, 430, 4]],
  },
]

const DUST = [
  [30, 60, 1], [210, 40, 1.4], [300, 30, 1.8], [520, 50, 1], [540, 200, 1.4], [520, 300, 1.8],
  [36, 300, 1], [250, 100, 1.4], [330, 90, 1.8], [210, 230, 1], [350, 250, 1.4], [300, 360, 1.8],
  [260, 440, 1], [210, 480, 1.4], [330, 480, 1.8], [520, 480, 1], [40, 470, 1.4], [30, 170, 1.8],
  [470, 230, 1], [180, 300, 1.4], [350, 400, 1.8], [120, 270, 1],
]

function short(text, max = 14) {
  return text.length > max ? `${text.slice(0, max - 1)}…` : text
}

export default function StarMap({ languages = [], theme }) {
  const names = languages.length > 0 ? languages : DEFAULT_LANGUAGES
  return (
    <svg
      viewBox="0 0 560 520"
      className="block w-full max-w-[560px] h-auto"
      role="img"
      aria-label="Mapa estelar ilustrativo: constelações por linguagem de programação e um marcador “você está aqui”"
    >
      <g fill="none" className="stroke-raised">
        <circle cx="280" cy="260" r="90" />
        <circle cx="280" cy="260" r="170" />
        <circle cx="280" cy="260" r="248" />
        <ellipse cx="280" cy="260" rx="110" ry="250" />
        <ellipse cx="280" cy="260" rx="200" ry="250" />
      </g>
      <line x1="280" y1="6" x2="280" y2="514" className="stroke-edge" />

      <g className="fill-poeira" fillOpacity="0.7">
        {DUST.map(([cx, cy, r]) => (
          <circle key={`${cx}-${cy}`} cx={cx} cy={cy} r={r} />
        ))}
      </g>

      {CONSTELLATIONS.map((c, i) =>
        names[i] ? (
          <g key={names[i]}>
            <path d={c.lines} fill="none" className="stroke-edge" strokeWidth="1.4" />
            <g className="fill-luar">
              {c.stars.map(([cx, cy, r]) => (
                <circle key={`${cx}-${cy}`} cx={cx} cy={cy} r={r} />
              ))}
            </g>
            <text x={c.label[0]} y={c.label[1]} className="map-label fill-soft font-mono">
              {names[i]}
            </text>
          </g>
        ) : null,
      )}

      <line x1="236" y1="300" x2="296" y2="168" className="stroke-poeira" strokeDasharray="3 4" />

      {/* The guide star: what is rising this week. */}
      <g transform="translate(280 132) scale(0.14)" className="fill-luar">
        <path d={STAR} />
        <circle cx="128" cy="108" r="18" className="fill-lava" />
      </g>
      <text x="322" y="138" className="map-label fill-soft font-mono">em alta</text>
      {theme && (
        <text x="322" y="158" className="map-label fill-luar font-mono">{short(theme)}</text>
      )}

      <g fill="none" className="stroke-lava">
        <circle cx="236" cy="300" r="28" className="pulse-here" />
        <circle cx="236" cy="300" r="16" strokeOpacity="0.45" />
      </g>
      <circle cx="236" cy="300" r="6.5" className="fill-lava" />
      <text x="272" y="304" className="map-label fill-lava font-mono">você está aqui</text>
    </svg>
  )
}
