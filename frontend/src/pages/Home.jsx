import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getCollectorStatus, getLanguages, getSignalsTrending } from '../api/client'
import LanguagePreview from '../components/landing/LanguagePreview'
import StarMap from '../components/landing/StarMap'
import SourceStatusPanel, { failingSources } from '../components/SourceStatusPanel'
import StarMark from '../components/StarMark'
import { REPO_URL } from '../links'

const SOURCES = ['GitHub', 'Hacker News', 'dev.to', 'Stack Overflow', 'Vagas', 'Reddit (opcional)']
const TITLE = 'font-display font-bold text-3xl sm:text-[44px] leading-[1.08] tracking-[-0.02em] text-luar'

function timeAgo(isoString) {
  if (!isoString) return '—'
  const diff = (Date.now() - new Date(isoString).getTime()) / 1000
  if (diff < 60) return 'agora'
  if (diff < 3600) return `há ${Math.floor(diff / 60)} min`
  if (diff < 86400) return `há ${Math.floor(diff / 3600)} h`
  return `há ${Math.floor(diff / 86400)} dias`
}

function Stat({ label, value, valueClass = 'text-luar', href }) {
  const Tag = href ? 'a' : 'div'
  return (
    <Tag href={href} className={`block py-1 ${href ? 'hover:underline underline-offset-4' : ''}`}>
      <dt className="label mb-1.5">{label}</dt>
      <dd className={`font-display font-bold text-2xl tabular leading-none ${valueClass}`}>{value ?? '—'}</dd>
    </Tag>
  )
}

function Feature({ to, title, footer, icon, children }) {
  const Tag = to.startsWith('#') ? 'a' : Link
  const props = to.startsWith('#') ? { href: to } : { to }
  return (
    <Tag {...props} className="card flex flex-col gap-4 p-6 sm:p-8 hover:border-poeira transition-colors">
      <svg viewBox="0 0 28 28" width="32" height="32" fill="none" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="stroke-lava">
        {icon}
      </svg>
      <h3 className="font-display font-bold text-2xl tracking-[-0.01em] text-luar">{title}</h3>
      <p className="text-soft leading-relaxed">{children}</p>
      <p className="font-mono text-xs text-soft mt-auto pt-2">{footer}</p>
    </Tag>
  )
}

function TrendingTopics({ topics }) {
  return (
    <div>
      <div className="flex items-center justify-between mb-3">
        <h3 className="label">Temas em alta esta semana</h3>
        <Link to="/signals" className="text-sm text-luar hover:underline underline-offset-4 min-h-11 inline-flex items-center">
          Ver todos →
        </Link>
      </div>
      <ol className="card divide-y divide-edge px-4 sm:px-6">
        {topics.map((topic, i) => {
          // Best-scoring source's top signal, as an example of what drives the topic.
          const lead = [...topic.sources].sort((a, b) => b.score - a.score)[0]
          const score = Math.round(topic.score * 100)
          return (
            <li key={topic.theme}>
              <Link to="/signals?tab=trending" className="flex items-center gap-3 sm:gap-4 py-4 group">
                <span className="font-mono text-sm text-soft w-6 shrink-0">{String(i + 1).padStart(2, '0')}</span>
                <span className="px-2.5 py-0.5 rounded-full font-mono text-xs bg-raised text-luar border border-edge shrink-0">
                  {topic.theme}
                </span>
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
    </div>
  )
}

function IdeasTeaser() {
  const widths = ['78%', '64%', '86%', '58%', '72%']
  return (
    <section id="ideias" className="card !rounded-[28px] scroll-mt-20 p-6 sm:p-12 flex flex-col lg:flex-row gap-10 lg:items-center">
      <div className="flex-1 space-y-5">
        <span className="inline-block font-mono text-xs uppercase tracking-[0.1em] text-lava border border-lava rounded-full px-3 py-1">
          Em breve
        </span>
        <h2 className={TITLE}>Descubra onde você está e para onde ir.</h2>
        <p className="text-lg text-soft leading-relaxed max-w-lg">
          Envie seu CV ou um .txt com stack, trajetória e vontades e receba 5 ideias de projeto para o portfólio,
          sem clichê.
        </p>
      </div>
      <ul className="flex-1 space-y-2.5" aria-hidden="true">
        {widths.map((width, i) => (
          <li
            key={width}
            className={`flex items-center gap-4 bg-canvas border rounded-[14px] px-4 py-4 ${i === 0 ? 'border-lava' : 'border-edge'}`}
          >
            <StarMark className={`w-5 h-5 shrink-0 ${i === 0 ? 'text-luar' : 'text-poeira'}`} />
            <div className="flex-1 space-y-2">
              <p className="font-mono text-xs text-soft">ideia {String(i + 1).padStart(2, '0')}</p>
              <div className="h-2.5 rounded-full bg-edge" style={{ width }} />
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function Home() {
  const [languages, setLanguages] = useState([])
  const [loading, setLoading] = useState(true)
  const [collector, setCollector] = useState(null)
  const [trending, setTrending] = useState([])

  useEffect(() => {
    getLanguages()
      .then((d) => setLanguages(d?.data ?? []))
      .catch(() => {})
      .finally(() => setLoading(false))
    getCollectorStatus().then(setCollector).catch(() => {})
    getSignalsTrending(7, false, 5)
      .then((d) => setTrending(d?.data ?? []))
      .catch(() => {})
  }, [])

  const totalRepos = languages.reduce((sum, l) => sum + l.repository_count, 0)
  // Most recent finished run across every source (GitHub's last_run as fallback).
  const lastFinished =
    (collector?.sources ?? [])
      .map((s) => s.last_run?.finished_at)
      .filter(Boolean)
      .sort()
      .at(-1) ?? collector?.last_run?.finished_at
  const sources = collector?.sources ?? []
  const failing = failingSources(sources)
  const activeSources = sources.filter((s) => s.enabled).length
  const languageNames = languages.slice(0, 4).map((l) => l.language.toLowerCase())

  return (
    <div className="space-y-20 sm:space-y-24">
      {/* Hero */}
      <section className="flex flex-col lg:flex-row gap-10 lg:gap-14 lg:items-center pt-4 sm:pt-10">
        <div className="flex-1 min-w-0 space-y-7">
          <p className="label">Radar de repositórios e tendências</p>
          <h1 className="font-display font-bold text-[42px] sm:text-6xl xl:text-7xl leading-none tracking-[-0.03em] text-luar">
            O céu do código aberto, mapeado.
          </h1>
          <p className="text-lg text-soft leading-relaxed max-w-xl">
            Rankings, tendências e dores da comunidade dev, vindos do GitHub, Hacker News, dev.to, Stack Overflow e
            vagas, num só radar. Veja o que está em alta e onde você está nesse mapa.
          </p>
          <div className="flex flex-wrap gap-3">
            <Link to="/signals" className="btn-primary !text-base !px-7 !min-h-[52px]">
              Abrir o radar
            </Link>
            <a href={REPO_URL} target="_blank" rel="noopener noreferrer" className="btn-secondary !text-base !px-6 !min-h-[52px]">
              Ver no GitHub
            </a>
          </div>
        </div>
        <div className="flex-1 min-w-0 flex justify-center">
          <StarMap languages={languageNames} theme={trending[0]?.theme} />
        </div>
      </section>

      {/* Sources and what has been collected */}
      <section className="space-y-6">
        <div className="flex flex-wrap gap-x-9 gap-y-3 items-center border-y border-edge py-5 font-mono text-[13px] text-soft">
          <span className="text-luar">Fontes</span>
          {SOURCES.map((s) => (
            <span key={s}>{s}</span>
          ))}
        </div>
        <dl className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <Stat label="Repositórios" value={totalRepos > 0 ? totalRepos.toLocaleString('pt-BR') : '—'} />
          <Stat label="Linguagens" value={languages.length > 0 ? languages.length : '—'} />
          <Stat label="Última coleta" value={timeAgo(lastFinished)} />
          <Stat
            label="Coletores"
            href={sources.length > 0 ? '#fontes' : undefined}
            value={activeSources === 0 ? '—' : failing.length === 0 ? `${activeSources} ok` : `${failing.length} com falha`}
            valueClass={activeSources === 0 ? 'text-soft' : failing.length === 0 ? 'text-up' : 'text-down'}
          />
        </dl>
      </section>

      {/* Radar */}
      <section id="radar" className="scroll-mt-20 space-y-10">
        <div className="max-w-2xl space-y-3.5">
          <h2 className={TITLE}>Tudo o que está subindo, num lugar só.</h2>
          <p className="text-lg text-soft leading-relaxed">
            Em vez de abrir quatro abas e comparar de cabeça, o radar junta os sinais da comunidade e mostra o que se
            repete.
          </p>
        </div>
        <div className="grid md:grid-cols-3 gap-5">
          <Feature
            to="/signals"
            title="Radar de tendências"
            footer="github · hn · dev.to · stack overflow"
            icon={<><circle cx="14" cy="14" r="11" /><circle cx="14" cy="14" r="5" /><path d="M14 14L23 7" /></>}
          >
            O que está subindo agora no GitHub, no Hacker News, no dev.to e no Stack Overflow, lado a lado e sem a bolha
            de um único feed.
          </Feature>
          <Feature
            to="#linguagens"
            title="Ranking por linguagem"
            footer={languageNames.length > 0 ? languageNames.join(' · ') : 'por linguagem'}
            icon={<path d="M5 24V15M11 24V8M17 24V18M23 24V4" />}
          >
            Repositórios, estrelas e métricas organizados por linguagem. Filtre pela sua stack e veja quem lidera e quem
            está acelerando.
          </Feature>
          <Feature
            to="/signals?tab=pains"
            title="Vagas e dores"
            footer="vagas · dores da comunidade"
            icon={<><rect x="4" y="9" width="20" height="14" rx="2" /><path d="M10 9V6h8v3" /></>}
          >
            O que as empresas pedem nas vagas e do que a comunidade reclama. Problemas reais viram sinal para o seu
            próximo projeto.
          </Feature>
        </div>
        {trending.length > 0 && <TrendingTopics topics={trending} />}
      </section>

      {/* Ranking per language */}
      <section id="linguagens" className="scroll-mt-20 grid lg:grid-cols-[2fr_3fr] gap-8 lg:gap-16 items-center">
        <div className="space-y-3.5">
          <h2 className={TITLE}>Cada linguagem, o seu céu.</h2>
          <p className="text-lg text-soft leading-relaxed">
            Escolha uma linguagem e veja os repositórios que lideram, os que estão acelerando e a direção de cada um.
          </p>
        </div>
        <div className="min-w-0">
          <LanguagePreview languages={languages} loading={loading} />
        </div>
      </section>

      <IdeasTeaser />

      <section className="flex flex-wrap gap-x-12 gap-y-6 items-center justify-between">
        <div className="max-w-2xl space-y-2.5">
          <h2 className="font-display font-bold text-[28px] tracking-[-0.01em] text-luar">Open source e self-hosted.</h2>
          <p className="text-soft leading-relaxed">
            Rode no seu servidor ou use a versão hospedada. O código está aberto no GitHub.
          </p>
        </div>
        <a href={REPO_URL} target="_blank" rel="noopener noreferrer" className="btn-secondary">
          Ver o código
        </a>
      </section>

      {/* Per-source collector status */}
      {sources.length > 0 && (
        <section id="fontes" className="scroll-mt-20">
          <div className="flex flex-wrap items-baseline justify-between gap-2 mb-6">
            <h2 className="label">Status das fontes</h2>
            <p className="text-xs text-soft">
              {failing.length === 0
                ? 'todas as fontes ativas em dia'
                : `${failing.length} de ${activeSources} fontes ativas precisam de atenção`}
            </p>
          </div>
          <SourceStatusPanel sources={sources} />
        </section>
      )}
    </div>
  )
}
