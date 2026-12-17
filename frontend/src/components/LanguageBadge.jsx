// GitHub's language colours: data colours, not brand colours.
const LANG_COLORS = {
  python: '#3572A5',
  javascript: '#F1E05A',
  typescript: '#3178C6',
  go: '#00ADD8',
  rust: '#DEA584',
  java: '#B07219',
  ruby: '#701516',
  swift: '#F05138',
  kotlin: '#A97BFF',
  'c++': '#F34B7D',
  'c#': '#178600',
  php: '#4F5D95',
  scala: '#C22D40',
  dart: '#00B4AB',
  elixir: '#6E4A7E',
  haskell: '#5E5086',
}

export function LanguageDot({ language }) {
  const color = LANG_COLORS[language.toLowerCase()]
  return (
    <span
      className="w-2 h-2 rounded-full bg-poeira shrink-0"
      style={color ? { backgroundColor: color } : undefined}
      aria-hidden="true"
    />
  )
}

export default function LanguageBadge({ language, className = '' }) {
  if (!language) return null
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full border border-edge font-mono text-xs text-luar ${className}`}
    >
      <LanguageDot language={language} />
      {language}
    </span>
  )
}
