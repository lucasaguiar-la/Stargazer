import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getCollectorStatus, getLanguages, getSignalsTrending } from '../api/client'
import LanguagePreview from '../components/landing/LanguagePreview'
import StarMap from '../components/landing/StarMap'
import ThemeList from '../components/radar/ThemeList'
import { fmtNumber, timeAgo } from '../lib/format'
import { REPO_URL } from '../links'

const TITLE = 'font-display font-bold text-2xl sm:text-3xl tracking-[-0.02em] text-luar'
const TEXT_LINK = 'text-luar underline underline-offset-4 decoration-edge hover:decoration-luar'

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
  const languageNames = languages.slice(0, 4).map((l) => l.language.toLowerCase())

  return (
    <div className="space-y-16 sm:space-y-20">
      {/* Hero */}
      <section className="flex flex-col lg:flex-row gap-10 lg:gap-14 lg:items-center pt-4 sm:pt-8">
        <div className="flex-1 min-w-0 space-y-6">
          <h1 className="text-balance font-display font-bold text-[38px] sm:text-5xl xl:text-6xl leading-[1.05] tracking-[-0.03em] text-luar">
            O que está subindo no código aberto
          </h1>
          <p className="text-lg text-soft leading-relaxed max-w-xl">
            O Stargazer lê GitHub, Hacker News, dev.to, Stack Overflow e sites de vagas para mostrar os temas em alta,
            os repositórios que mais ganham estrelas e os problemas que pouca gente está resolvendo.
          </p>
          <div className="flex flex-wrap gap-3">
            <Link to="/radar" className="btn-primary !text-base !px-7 !min-h-[52px]">
              Abrir o radar da semana
            </Link>
            <Link to="/explorar" className="btn-secondary !text-base !px-6 !min-h-[52px]">
              Ver rankings
            </Link>
          </div>
          {totalRepos > 0 && (
            <p className="text-sm text-soft">
              {fmtNumber(totalRepos)} repositórios em {languages.length} linguagens
              {lastFinished ? `, atualizado ${timeAgo(lastFinished)}` : ''}.
            </p>
          )}
        </div>
        <div className="flex-1 min-w-0 flex justify-center">
          <StarMap languages={languageNames} theme={trending[0]?.theme} />
        </div>
      </section>

      {/* This week's themes */}
      <section id="radar" className="scroll-mt-20 space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-x-4">
          <h2 className={TITLE}>Temas em alta esta semana</h2>
          <Link to="/radar" className={`${TEXT_LINK} text-sm min-h-11 inline-flex items-center`}>
            Ver o radar
          </Link>
        </div>
        {trending.length > 0 && <ThemeList topics={trending} />}
        <p className="text-soft leading-relaxed">
          Veja também os{' '}
          <Link to="/signals?tab=rising" className={TEXT_LINK}>
            repositórios que mais ganham estrelas por dia
          </Link>{' '}
          e os{' '}
          <Link to="/signals?tab=pains" className={TEXT_LINK}>
            problemas com pouca concorrência
          </Link>
          .
        </p>
      </section>

      {/* Ranking per language */}
      <section id="linguagens" className="scroll-mt-20 grid lg:grid-cols-[2fr_3fr] gap-6 lg:gap-12 items-start">
        <div className="space-y-3">
          <h2 className={TITLE}>Ranking por linguagem</h2>
          <p className="text-soft leading-relaxed">
            Os repositórios com mais estrelas em cada linguagem, com a evolução dos últimos 30 dias.
          </p>
          <Link to="/explorar" className="btn-secondary">
            Abrir rankings e relatórios
          </Link>
        </div>
        <div className="min-w-0">
          <LanguagePreview languages={languages} loading={loading} />
        </div>
      </section>

      <section id="ideias" className="card scroll-mt-20 px-5 py-4 sm:px-6">
        <p className="text-soft leading-relaxed">
          <strong className="font-semibold text-luar">Em breve:</strong> envie seu currículo ou um .txt com sua stack e
          o que você quer fazer, e receba 5 ideias de projeto para o portfólio.
        </p>
      </section>

      <section className="flex flex-wrap gap-x-12 gap-y-5 items-center justify-between border-t border-edge pt-8">
        <p className="text-soft leading-relaxed max-w-2xl">
          O Stargazer é open source. Você pode rodar no seu próprio servidor.
        </p>
        <a href={REPO_URL} target="_blank" rel="noopener noreferrer" className="btn-secondary">
          Ver o código
        </a>
      </section>
    </div>
  )
}
