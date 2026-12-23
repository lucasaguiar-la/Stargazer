import { useEffect, useState } from 'react'
import { setAdminToken, useAdmin } from '../admin'
import {
  generateReport,
  getLanguages,
  getMonthlyReport,
  getWeeklyReport,
} from '../api/client'
import RepoCard from '../components/RepoCard'
import Spinner from '../components/Spinner'
import EmptyState from '../components/EmptyState'
import PageHeader from '../components/PageHeader'
import Segmented from '../components/Segmented'

const TYPE_OPTIONS = [
  { value: 'weekly', label: 'Semanal' },
  { value: 'monthly', label: 'Mensal' },
]

const GENERATE_ERRORS = {
  401: 'O token de admin não vale mais. Entre de novo pelo rodapé.',
  429: 'Muitas tentativas. Tente de novo em alguns minutos.',
  503: 'O modo admin está desligado neste servidor.',
}

const SECTIONS = [
  { key: 'top_by_stars', title: 'Top por estrelas' },
  { key: 'top_by_engagement', title: 'Top por engajamento' },
  { key: 'top_by_growth', title: 'Top por crescimento' },
]

// A tab of Explorar: the weekly and monthly reports.
export default function Reports() {
  const [reportType, setReportType] = useState('weekly')
  const [language, setLanguage] = useState('')
  const [languages, setLanguages] = useState([])
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(true)
  const [generating, setGenerating] = useState(false)
  const [generateError, setGenerateError] = useState('')
  const admin = useAdmin()

  useEffect(() => {
    getLanguages().then((r) => setLanguages(r?.data ?? []))
  }, [])

  function fetchReport() {
    setLoading(true)
    const fetcher = reportType === 'weekly' ? getWeeklyReport : getMonthlyReport
    return fetcher(language || undefined)
      .then(setReport)
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    fetchReport()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reportType, language])

  function handleGenerate() {
    setGenerating(true)
    setGenerateError('')
    generateReport(reportType, language || undefined)
      .then(fetchReport)
      .catch((err) => {
        // The token is checked again by the server: a changed one ends the admin mode.
        if (err.status === 401 || err.status === 503) setAdminToken(null)
        setGenerateError(GENERATE_ERRORS[err.status] ?? 'Não foi possível gerar o relatório.')
      })
      .finally(() => setGenerating(false))
  }

  const deltaKey = reportType === 'weekly' ? 'stars_delta_7d' : 'stars_delta_30d'
  const content = report?.content_json

  return (
    <div className="space-y-6">
      <PageHeader level={2} title="Relatórios" hint="Resumo periódico dos repositórios monitorados">
        <Segmented options={TYPE_OPTIONS} value={reportType} onChange={setReportType} label="Tipo" />
        <select
          value={language}
          onChange={(e) => setLanguage(e.target.value)}
          className="field"
          aria-label="Linguagem"
        >
          <option value="">Todas linguagens</option>
          {languages.map((l) => (
            <option key={l.language} value={l.language}>
              {l.language}
            </option>
          ))}
        </select>
        {admin && (
          <button onClick={handleGenerate} disabled={generating} className="btn-secondary">
            {generating && <Spinner size="sm" />}
            Gerar agora
          </button>
        )}
      </PageHeader>

      {generateError && (
        <p role="alert" className="text-sm text-down">
          {generateError}
        </p>
      )}

      {/* Content */}
      {loading ? (
        <div className="flex justify-center py-20">
          <Spinner size="lg" />
        </div>
      ) : !content ? (
        <EmptyState
          message="Nenhum relatório gerado ainda."
          hint={`Relatórios são gerados automaticamente às segundas-feiras (semanal) e no dia 1 de cada mês (mensal).${
            admin ? ' Como admin, você pode gerar um agora.' : ''
          }`}
        />
      ) : (
        <div className="space-y-8">
          <div className="flex flex-wrap gap-4 text-xs text-soft">
            <span>
              Período: {content.period_start} a {content.period_end}
            </span>
            <span>Repositórios monitorados: {content.repos_tracked}</span>
          </div>

          {SECTIONS.map((section) => {
            const repos = content[section.key] ?? []
            return (
              <div key={section.key} className="space-y-3">
                <h2 className="font-display font-bold text-xl text-luar">
                  {section.title}
                </h2>
                {repos.length === 0 ? (
                  <p className="text-xs text-soft">Sem dados para este período.</p>
                ) : (
                  <div className="grid gap-3">
                    {repos.map((repo) => (
                      <RepoCard
                        key={`${section.key}-${repo.repository_id}`}
                        repo={repo}
                        rank={repo.rank}
                        deltaKey={deltaKey}
                      />
                    ))}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
