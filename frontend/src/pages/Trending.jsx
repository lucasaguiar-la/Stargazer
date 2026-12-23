import { useEffect, useState } from 'react'
import { getTrending, getLanguages } from '../api/client'
import RepoCard from '../components/RepoCard'
import Spinner from '../components/Spinner'
import EmptyState from '../components/EmptyState'
import PageHeader from '../components/PageHeader'
import Segmented from '../components/Segmented'

const DAYS_OPTIONS = [
  { value: 7, label: '7 dias' },
  { value: 30, label: '30 dias' },
]

// A tab of Explorar: repositories gaining the most stars.
export default function Trending() {
  const [days, setDays] = useState(7)
  const [language, setLanguage] = useState('')
  const [languages, setLanguages] = useState([])
  const [repos, setRepos] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    getLanguages().then((r) => setLanguages(r?.data ?? []))
  }, [])

  useEffect(() => {
    setLoading(true)
    getTrending(language || undefined, days, 30)
      .then((r) => setRepos(r?.data ?? []))
      .finally(() => setLoading(false))
  }, [days, language])

  const deltaKey = days <= 7 ? 'stars_delta_7d' : 'stars_delta_30d'

  return (
    <div className="space-y-6">
      <PageHeader level={2} title="Trending" hint="Repositórios com maior crescimento de estrelas">
        <Segmented options={DAYS_OPTIONS} value={days} onChange={setDays} label="Período" />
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
      ) : repos.length === 0 ? (
        <EmptyState
          message="Nenhum repositório em trending."
          hint="Os deltas de estrelas são calculados após o segundo ciclo de coleta. Aguarde algumas horas."
        />
      ) : (
        <div className="grid gap-3">
          {repos.map((repo, i) => (
            <RepoCard
              key={repo.repository_id}
              repo={repo}
              rank={i + 1}
              deltaKey={deltaKey}
            />
          ))}
        </div>
      )}
    </div>
  )
}
