import { useEffect, useState } from 'react'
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
    generateReport(reportType, language || undefined)
      .then(fetchReport)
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
      </PageHeader>

      {/* Content */}
      {loading ? (
        <div className="flex justify-center py-20">
          <Spinner size="lg" />
        </div>
      ) : !content ? (
        <div className="space-y-4">
          <EmptyState
            message="Nenhum relatório gerado ainda."
            hint="Relatórios são gerados automaticamente às segundas-feiras (semanal) e no dia 1 de cada mês (mensal). Você também pode gerar um agora."
          />
          <div className="flex justify-center">
            <button
              onClick={handleGenerate}
              disabled={generating}
              className="btn-primary"
            >
              {generating && <Spinner size="sm" />}
              Gerar relatório agora
            </button>
          </div>
        </div>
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
