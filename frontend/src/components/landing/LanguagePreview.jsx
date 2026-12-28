import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getRanking, getRepositoryHistory } from '../../api/client'
import { exploreUrl } from '../../links'
import { fmtNumber } from '../../lib/format'
import { LanguageDot } from '../LanguageBadge'
import Spinner from '../Spinner'

const DAYS = 30

function gain(points) {
  return points.length > 1 ? points[points.length - 1] - points[0] : 0
}

function Sparkline({ points, highlight }) {
  if (points.length < 2) return null
  const min = Math.min(...points)
  const span = Math.max(...points) - min
  const line = points
    .map((p, i) => `${(i / (points.length - 1)) * 120},${span ? 26 - ((p - min) / span) * 24 : 14}`)
    .join(' ')
  return (
    <svg
      viewBox="0 0 120 28"
      width="120"
      height="28"
      fill="none"
      strokeWidth="2"
      strokeLinejoin="round"
      strokeLinecap="round"
      aria-hidden="true"
      className={`hidden sm:block shrink-0 ${highlight ? 'stroke-lava' : 'stroke-poeira'}`}
    >
      <polyline points={line} />
    </svg>
  )
}

// Top repositories of one language, with their star history: real data, not a mock.
export default function LanguagePreview({ languages, loading }) {
  const [selected, setSelected] = useState(null)
  const [rows, setRows] = useState(null)
  const current = languages.find((l) => l.language === selected) ?? languages[0]
  const name = current?.language

  useEffect(() => {
    if (!name) return
    let alive = true
    setRows(null)
    getRanking(name, 'stars', 5)
      .then(async (ranking) => {
        const repos = ranking?.data ?? []
        const histories = await Promise.all(
          repos.map((repo) => getRepositoryHistory(repo.id, DAYS).catch(() => null)),
        )
        if (!alive) return
        setRows(
          repos.map((repo, i) => ({
            repo,
            points: (histories[i]?.data ?? []).map((s) => s.stars_count),
          })),
        )
      })
      .catch(() => alive && setRows([]))
    return () => {
      alive = false
    }
  }, [name])

  if (loading) {
    return (
      <div className="card p-8 flex justify-center">
        <Spinner />
      </div>
    )
  }

  if (!name) {
    return (
      <div className="card p-8 text-sm text-soft text-center">
        Nenhuma linguagem coletada ainda. Aguarde o primeiro ciclo do collector.
      </div>
    )
  }

  // The line in Antares is the repository that gained the most stars in the period.
  const best = Math.max(0, ...(rows ?? []).map((r) => gain(r.points)))
  const leader = best > 0 ? rows.findIndex((r) => gain(r.points) === best) : -1

  return (
    <div className="card p-4 sm:p-7">
      <div className="flex flex-wrap gap-2 mb-4" role="group" aria-label="Linguagem">
        {languages.map((l) => (
          <button
            key={l.language}
            type="button"
            aria-pressed={l.language === name}
            onClick={() => setSelected(l.language)}
            className={l.language === name ? 'pill-active' : 'pill'}
          >
            {l.language}
          </button>
        ))}
      </div>

      <p className="text-xs text-soft mb-3 font-mono">
        {fmtNumber(current.repository_count)} repositórios
        {current.demand_score != null && (
          <span title="Demanda no mercado de trabalho (0-100): percentil da stack entre as fontes de vagas">
            {' '}· demanda de vagas {Math.round(current.demand_score * 100)}/100
          </span>
        )}
      </p>

      {rows === null ? (
        <div className="flex justify-center py-12">
          <Spinner />
        </div>
      ) : rows.length === 0 ? (
        <p className="border-t border-edge py-10 text-center text-sm text-soft">
          Nenhum repositório coletado para {name} ainda.
        </p>
      ) : (
        <ol>
          {rows.map(({ repo, points }, i) => (
            <li key={repo.id} className="border-t border-edge">
              <Link to={`/repo/${repo.id}`} className="flex items-center gap-3 sm:gap-4 py-3.5 group">
                <span className="font-mono text-sm text-soft sm:w-6 shrink-0">{String(i + 1).padStart(2, '0')}</span>
                <LanguageDot language={name} />
                <span className="font-mono text-sm text-luar flex-1 min-w-0 truncate group-hover:underline underline-offset-4">
                  {repo.full_name}
                </span>
                <Sparkline points={points} highlight={i === leader} />
                <span className="font-mono text-xs text-soft tabular sm:w-20 text-right shrink-0">
                  ★ {fmtNumber(repo.latest_snapshot?.stars_count)}
                </span>
              </Link>
            </li>
          ))}
        </ol>
      )}

      <div className="border-t border-edge pt-4 flex flex-wrap items-center justify-between gap-2">
        <p className="hidden sm:block font-mono text-xs text-soft">
          {leader >= 0 ? `Em destaque: quem mais ganhou estrelas em ${DAYS} dias.` : ''}
        </p>
        <Link to={exploreUrl('ranking', name)} className="text-sm text-luar hover:underline underline-offset-4 min-h-11 inline-flex items-center">
          Ver ranking completo →
        </Link>
      </div>
    </div>
  )
}
