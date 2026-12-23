import { Link } from 'react-router-dom'

// Compact list of the themes the sources agree on (GET /signals/trending), best first.
export default function ThemeList({ topics, to = '/signals?tab=trending' }) {
  return (
    <ol className="card divide-y divide-edge px-4 sm:px-6">
      {topics.map((topic, i) => {
        // Best-scoring source's top signal, as an example of what drives the topic.
        const lead = [...topic.sources].sort((a, b) => b.score - a.score)[0]
        const score = Math.round(topic.score * 100)
        return (
          <li key={topic.theme}>
            <Link to={to} className="flex items-center gap-3 sm:gap-4 py-4 group">
              <span className="font-mono text-sm text-soft w-6 shrink-0">{String(i + 1).padStart(2, '0')}</span>
              <span className="px-2.5 py-0.5 rounded-full font-mono text-xs bg-raised text-luar border border-edge shrink-0">
                {topic.theme}
              </span>
              {topic.trending && (
                <span className="hidden sm:inline px-2 py-0.5 rounded-full font-mono text-xs text-luar border border-luar shrink-0">
                  trending
                </span>
              )}
              <span className="flex-1 min-w-0 truncate text-sm text-soft group-hover:text-luar transition-colors">
                {lead ? `${lead.source} · ${lead.top_signal.title}` : '—'}
              </span>
              <span className="hidden md:inline font-mono text-xs text-soft shrink-0">
                {topic.source_count} {topic.source_count === 1 ? 'fonte' : 'fontes'}
              </span>
              <span className="hidden sm:block h-1 w-16 bg-raised rounded-full overflow-hidden shrink-0">
                <span className={`block h-full rounded-full ${i === 0 ? 'bg-luar' : 'bg-poeira'}`} style={{ width: `${score}%` }} />
              </span>
              <span className="font-mono text-sm text-luar tabular w-7 text-right shrink-0">{score}</span>
            </Link>
          </li>
        )
      })}
    </ol>
  )
}
