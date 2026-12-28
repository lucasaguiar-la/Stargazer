import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getLanguages, getSignalsPains, getSignalsRising, getSignalsTrending } from '../api/client'
import EmptyState from '../components/EmptyState'
import PageHeader from '../components/PageHeader'
import ThemeList from '../components/radar/ThemeList'
import { useFetch } from '../hooks/useFetch'
import { fmtNumber, timeAgo } from '../lib/format'
import { ErrorState, LanguageSelect, Loading, PainRow, RisingRow } from './Signals'

const WINDOW_DAYS = 7
const THEMES = 6
const RISING = 5
const PAINS = 6
// Pains are fetched in a larger page: only the main ones have their free space checked.
const PAINS_PAGE = 50

function Section({ title, hint, to, note, children }) {
  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-1">
        <div>
          <h2 className="font-display font-bold text-2xl tracking-[-0.01em] text-luar">{title}</h2>
          <p className="text-sm text-soft mt-1 max-w-2xl">{hint}</p>
        </div>
        <Link to={to} className="text-sm text-luar hover:underline underline-offset-4 min-h-11 inline-flex items-center">
          Ver tudo
        </Link>
      </div>
      {children}
      {note && <p className="text-xs text-soft">{note}</p>}
    </section>
  )
}

function Themes({ language }) {
  const { data, loading, error, retry } = useFetch(
    () => getSignalsTrending(WINDOW_DAYS, false, THEMES, language || undefined),
    [language],
  )
  const topics = data?.data ?? []
  return (
    <Section
      title="Temas em alta"
      hint="Assuntos que várias fontes (GitHub, Hacker News, dev.to, Stack Overflow) destacam ao mesmo tempo."
      to="/signals?tab=trending"
    >
      {loading ? (
        <Loading />
      ) : error ? (
        <ErrorState onRetry={retry} />
      ) : topics.length === 0 ? (
        <EmptyState
          message="Nenhum tema pontuado nesta semana."
          hint="Os temas aparecem quando as fontes têm amostra suficiente. Aguarde os próximos ciclos de coleta."
        />
      ) : (
        <ThemeList topics={topics} />
      )}
    </Section>
  )
}

function Rising({ language }) {
  const { data, loading, error, retry } = useFetch(
    () => getSignalsRising(language || undefined, WINDOW_DAYS, RISING),
    [language],
  )
  const items = data?.data ?? []
  return (
    <Section
      title="Em ascensão"
      hint="Repositórios que mais ganham estrelas por dia, antes de ficarem famosos."
      to="/signals?tab=rising"
    >
      {loading ? (
        <Loading />
      ) : error ? (
        <ErrorState onRetry={retry} />
      ) : items.length === 0 ? (
        <EmptyState
          message="Nenhum repositório com velocidade para mostrar."
          hint="Eles aparecem a partir da primeira coleta, com a velocidade estimada pela idade."
        />
      ) : (
        <div className="grid gap-3">
          {items.map((item, i) => (
            <RisingRow key={item.url} item={item} rank={i + 1} />
          ))}
        </div>
      )}
    </Section>
  )
}

function Pains({ language }) {
  const { data, loading, error, retry } = useFetch(
    () => getSignalsPains({ language: language || undefined, limit: PAINS_PAGE }),
    [language],
  )
  const pains = data?.data ?? []
  // The ones with room first: the fewest active repositories already covering the keyword.
  // The sort is stable, so ties keep the order of the pain list.
  const checked = pains
    .filter((p) => p.free_space)
    .sort((a, b) => a.free_space.active_repos - b.free_space.active_repos)
  const shown = (checked.length > 0 ? checked : pains).slice(0, PAINS)
  const total = data?.meta?.total ?? 0

  let note = null
  if (data && pains.length > 0) {
    note =
      checked.length > 0
        ? `Do menos para o mais disputado no GitHub (repositórios ativos que citam a palavra). ${fmtNumber(total)} problemas no total, coletados ${timeAgo(data.meta?.last_collected_at)}.`
        : 'A concorrência destes problemas ainda não foi checada. Isso acontece depois do próximo ciclo de coleta.'
  }

  return (
    <Section
      title="Problemas com pouca concorrência"
      hint="Pedidos de feature, perguntas sem resposta e pedidos de ferramenta, com o quanto o GitHub já cobre o assunto."
      to="/signals?tab=pains"
      note={note}
    >
      {loading ? (
        <Loading />
      ) : error ? (
        <ErrorState onRetry={retry} />
      ) : shown.length === 0 ? (
        <EmptyState
          message="Nenhum problema encontrado."
          hint="Os problemas vêm de issues abertas, perguntas sem resposta e pedidos de ferramenta. Verifique se as fontes estão habilitadas."
        />
      ) : (
        <div className="grid gap-3">
          {shown.map((p) => (
            <PainRow key={p.url} pain={p} />
          ))}
        </div>
      )}
    </Section>
  )
}

export default function Radar() {
  const [languages, setLanguages] = useState([])
  const [language, setLanguage] = useState('')

  useEffect(() => {
    getLanguages()
      .then((r) => setLanguages(r?.data ?? []))
      .catch(() => {})
  }, [])

  return (
    <div className="space-y-12">
      <PageHeader
        title="Radar da semana"
        hint="O que subiu nos últimos 7 dias e os problemas que pouca gente está resolvendo."
      >
        <LanguageSelect languages={languages} value={language} onChange={setLanguage} />
      </PageHeader>

      <Themes language={language} />
      <Rising language={language} />
      <Pains language={language} />
    </div>
  )
}
