import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getRanking, getLanguages } from '../api/client'
import LanguageBadge from '../components/LanguageBadge'
import StarsDelta from '../components/StarsDelta'
import MetricBar from '../components/MetricBar'
import Spinner from '../components/Spinner'
import EmptyState from '../components/EmptyState'
import Segmented from '../components/Segmented'

const METRICS = [
  { value: 'stars', label: 'Estrelas' },
  { value: 'engagement', label: 'Engajamento' },
  { value: 'growth', label: 'Crescimento' },
]

const LIMIT = 20

// A tab of Explorar: the repositories of one language. The language lives in the
// page's address (`?language=`), so `onLanguageChange` updates it.
export default function Ranking({ language, onLanguageChange }) {
  const [metric, setMetric] = useState('stars')
  const [offset, setOffset] = useState(0)
  const [data, setData] = useState(null)
  const [languages, setLanguages] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    getLanguages().then((r) => setLanguages(r?.data ?? []))
  }, [])

  useEffect(() => {
    setOffset(0)
  }, [language, metric])

  useEffect(() => {
    setLoading(true)
    getRanking(language, metric, LIMIT, offset)
      .then((r) => setData(r))
      .finally(() => setLoading(false))
  }, [language, metric, offset])

  const repos = data?.data ?? []
  const total = data?.meta?.total ?? 0
  const hasNext = offset + LIMIT < total
  const hasPrev = offset > 0

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row gap-4 sm:items-center">
        <div className="flex items-center gap-3">
          <LanguageBadge language={language} className="text-sm px-3 py-1" />
          <h2 className="font-display font-bold text-2xl tracking-[-0.02em] text-luar">Ranking</h2>
        </div>

        <div className="flex flex-wrap gap-3 sm:ml-auto">
          {/* Language selector */}
          <select
            value={language}
            onChange={(e) => onLanguageChange(e.target.value)}
            className="field"
            aria-label="Linguagem"
          >
            {languages.map((l) => (
              <option key={l.language} value={l.language}>
                {l.language}
              </option>
            ))}
          </select>

          {/* Metric tabs */}
          <Segmented options={METRICS} value={metric} onChange={setMetric} label="Métrica" />
        </div>
      </div>

      {/* Content */}
      {loading ? (
        <div className="flex justify-center py-20">
          <Spinner size="lg" />
        </div>
      ) : repos.length === 0 ? (
        <EmptyState
          message={`Nenhum repositório coletado para ${language} ainda.`}
          hint="Verifique se a linguagem está na lista LANGUAGES e aguarde um ciclo de coleta."
        />
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr className="border-b border-edge">
                  <th className="text-left py-3 pr-4 label !font-normal w-8">
                    #
                  </th>
                  <th className="text-left py-3 pr-4 label !font-normal">
                    Repositório
                  </th>
                  <th className="text-right py-3 pr-4 label !font-normal hidden sm:table-cell">
                    Estrelas
                  </th>
                  <th className="text-right py-3 pr-4 label !font-normal hidden md:table-cell">
                    Forks
                  </th>
                  <th className="text-right py-3 pr-4 label !font-normal hidden lg:table-cell">
                    Issues
                  </th>
                  <th className="py-3 pr-4 label !font-normal hidden md:table-cell w-36">
                    Score
                  </th>
                  <th className="text-right py-3 label !font-normal whitespace-nowrap hidden sm:table-cell">
                    30 dias
                  </th>
                </tr>
              </thead>
              <tbody>
                {repos.map((repo, i) => {
                  const snap = repo.latest_snapshot
                  return (
                    <tr
                      key={repo.id}
                      className="border-b border-edge hover:bg-raised transition-colors"
                    >
                      <td className="py-3 pr-4">
                        <span className="text-xs font-mono text-soft tabular">
                          {offset + i + 1}
                        </span>
                      </td>
                      <td className="py-3 pr-4">
                        <Link to={`/repo/${repo.id}`}>
                          <span className="font-mono text-luar hover:underline underline-offset-4">
                            {repo.full_name}
                          </span>
                          {repo.description && (
                            <p className="text-xs text-soft mt-0.5 line-clamp-1">
                              {repo.description}
                            </p>
                          )}
                        </Link>
                      </td>
                      <td className="py-3 pr-4 text-right hidden sm:table-cell">
                        <span className="font-mono text-luar tabular">
                          {snap?.stars_count?.toLocaleString() ?? '—'}
                        </span>
                      </td>
                      <td className="py-3 pr-4 text-right hidden md:table-cell">
                        <span className="font-mono text-soft tabular">
                          {snap?.forks_count?.toLocaleString() ?? '—'}
                        </span>
                      </td>
                      <td className="py-3 pr-4 text-right hidden lg:table-cell">
                        <span className="font-mono text-soft tabular">
                          {snap?.open_issues_count?.toLocaleString() ?? '—'}
                        </span>
                      </td>
                      <td className="py-3 pr-4 hidden md:table-cell">
                        <MetricBar value={snap?.engagement_score} />
                      </td>
                      <td className="py-3 text-right hidden sm:table-cell">
                        <StarsDelta value={snap?.stars_delta_30d} />
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          <div className="flex items-center justify-between pt-1">
            <p className="text-xs text-soft">
              {offset + 1}–{Math.min(offset + LIMIT, total)} de {total.toLocaleString()}
            </p>
            <div className="flex gap-2">
              <button
                disabled={!hasPrev}
                onClick={() => setOffset((o) => Math.max(0, o - LIMIT))}
                className="btn-secondary !text-xs !px-4"
              >
                ← Anterior
              </button>
              <button
                disabled={!hasNext}
                onClick={() => setOffset((o) => o + LIMIT)}
                className="btn-secondary !text-xs !px-4"
              >
                Próximo →
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
