import { useEffect, useState } from 'react'
import { Navigate, useParams, useSearchParams } from 'react-router-dom'
import { getLanguages } from '../api/client'
import PageHeader from '../components/PageHeader'
import { exploreUrl } from '../links'
import Spinner from '../components/Spinner'
import Ranking from './Ranking'
import Reports from './Reports'
import Trending from './Trending'

const TABS = [
  { value: 'ranking', label: 'Ranking', hint: 'Repositórios de cada linguagem, por estrelas, engajamento ou crescimento' },
  { value: 'trending', label: 'Trending', hint: 'Repositórios com maior crescimento de estrelas' },
  { value: 'reports', label: 'Relatórios', hint: 'Resumo semanal e mensal dos repositórios monitorados' },
]

// The old addresses keep working: /ranking/python, /trending and /reports.
export function ExploreRedirect({ tab }) {
  const { language } = useParams()
  return <Navigate to={exploreUrl(tab, language)} replace />
}

// Where the repositories are browsed: the ranking of a language, the repositories that
// grow fastest and the periodic reports. The Radar is what to look at first; this is
// for digging into the repositories themselves.
export default function Explorar() {
  const [params, setParams] = useSearchParams()
  const tab = TABS.some((t) => t.value === params.get('tab')) ? params.get('tab') : 'ranking'
  const current = TABS.find((t) => t.value === tab)
  const [languages, setLanguages] = useState(null)

  useEffect(() => {
    getLanguages()
      .then((r) => setLanguages(r?.data ?? []))
      .catch(() => setLanguages([]))
  }, [])

  const wanted = params.get('language')
  const language =
    languages?.find((l) => l.language.toLowerCase() === wanted?.toLowerCase())?.language ??
    languages?.[0]?.language

  return (
    <div className="space-y-6">
      <PageHeader title="Explorar" hint={current.hint} />

      <div className="flex flex-wrap gap-2 border-b border-edge pb-4" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.value}
            type="button"
            role="tab"
            aria-selected={tab === t.value}
            onClick={() => setParams(language ? { tab: t.value, language } : { tab: t.value }, { replace: true })}
            className={`${tab === t.value ? 'pill-active' : 'pill'} !min-h-11 !px-5 !text-sm`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'ranking' &&
        (languages === null ? (
          <div className="flex justify-center py-20">
            <Spinner size="lg" />
          </div>
        ) : language ? (
          <Ranking
            language={language}
            onLanguageChange={(l) => setParams({ tab, language: l }, { replace: true })}
          />
        ) : (
          <p className="text-sm text-soft py-10 text-center">
            Nenhuma linguagem coletada ainda. Aguarde o primeiro ciclo do collector.
          </p>
        ))}
      {tab === 'trending' && <Trending />}
      {tab === 'reports' && <Reports />}
    </div>
  )
}
