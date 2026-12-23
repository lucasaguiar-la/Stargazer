import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  getLanguages,
  getSignalsPains,
  getSignalsRising,
  getSignalsTrending,
} from '../api/client'
import LanguageBadge from '../components/LanguageBadge'
import Spinner from '../components/Spinner'
import EmptyState from '../components/EmptyState'
import PageHeader from '../components/PageHeader'
import Segmented from '../components/Segmented'

const TABS = [
  { value: 'trending', label: 'Trending', hint: 'Temas corroborados por várias fontes' },
  { value: 'rising', label: 'Em ascensão', hint: 'Repositórios que mais ganham estrelas por dia' },
  { value: 'pains', label: 'Dores', hint: 'Pedidos de feature, perguntas sem resposta e pedidos de ferramenta' },
]

const WINDOW_OPTIONS = [
  { value: 7, label: '7 dias' },
  { value: 30, label: '30 dias' },
]

const PAIN_SORT_OPTIONS = [
  { value: 'thumbs_up', label: '👍 Votos' },
  { value: 'engagement', label: 'Engajamento' },
]

// Where a pain comes from (value = the API's `source`) and how its count reads.
const PAIN_SOURCES = [
  { value: 'github_issues', label: 'GitHub Issues' },
  { value: 'stackoverflow_unanswered', label: 'Stack Overflow sem resposta' },
  { value: 'hackernews_ask', label: 'Ask HN' },
  { value: 'tool_requests', label: 'Pedidos de ferramenta' },
  { value: 'reddit', label: 'Reddit' },
]

const PAIN_UNITS = { score: 'votos', points: 'pontos' }

// What a pain asks for, read from the labels of its issue (value = the API's `kind`).
const PAIN_KINDS = [
  { value: 'new_tool', label: 'Nova ferramenta', hint: 'Fora do escopo do projeto: alguém pode construir por fora' },
  { value: 'extension', label: 'Extensão', hint: 'Plugin, integração ou adaptador para um projeto que já tem usuários' },
  { value: 'contribution', label: 'Contribuição', hint: 'Os mantenedores pedem ajuda' },
  { value: 'maintenance', label: 'Manutenção', hint: 'Bug, refatoração, desempenho, dependências ou documentação' },
]

const PAGE_SIZE = 30

const AWAITING_HINT =
  'Velocidade estimada: estrelas ÷ dias desde a criação. A medida nos nossos snapshots substitui quando houver histórico suficiente.'

// ── helpers ──────────────────────────────────────────────────────────────────

export function fmtNumber(n) {
  return n == null ? '—' : n.toLocaleString('pt-BR')
}

function plural(n, one, many) {
  return `${fmtNumber(n)} ${n === 1 ? one : many}`
}

function fmtScore(score) {
  return score == null ? '—' : Math.round(score * 100)
}

function fmtVelocity(v) {
  if (v == null) return '—'
  const abs = Math.abs(v)
  const digits = abs >= 100 ? 0 : abs >= 10 ? 1 : 2
  const s = v.toLocaleString('pt-BR', { maximumFractionDigits: digits })
  return v > 0 ? `+${s}` : s
}

export function timeAgo(isoString) {
  if (!isoString) return '—'
  const diff = (Date.now() - new Date(isoString).getTime()) / 1000
  if (diff < 60) return 'agora'
  if (diff < 3600) return `há ${Math.floor(diff / 60)} min`
  if (diff < 86400) return `há ${Math.floor(diff / 3600)} h`
  const days = Math.floor(diff / 86400)
  if (days < 30) return `há ${days} ${days === 1 ? 'dia' : 'dias'}`
  const months = Math.floor(days / 30)
  if (months < 12) return `há ${months} ${months === 1 ? 'mês' : 'meses'}`
  const years = Math.floor(days / 365)
  return `há ${years} ${years === 1 ? 'ano' : 'anos'}`
}

// ── shared controls ──────────────────────────────────────────────────────────

export function LanguageSelect({ languages, value, onChange }) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="field"
      aria-label="Linguagem"
    >
      <option value="">Todas linguagens</option>
      {languages.map((l) => (
        <option key={l.language} value={l.language.toLowerCase()}>
          {l.language}
        </option>
      ))}
    </select>
  )
}

function Toolbar({ children, note }) {
  return (
    <div className="flex flex-col sm:flex-row gap-3 sm:items-center">
      {note && <p className="text-xs text-soft">{note}</p>}
      <div className="flex flex-wrap gap-2 sm:ml-auto">{children}</div>
    </div>
  )
}

export function Loading() {
  return (
    <div className="flex justify-center py-20">
      <Spinner size="lg" />
    </div>
  )
}

export function ErrorState({ onRetry }) {
  return (
    <div className="space-y-4">
      <EmptyState message="Não foi possível carregar os sinais." hint="Verifique se a API está no ar." />
      <div className="flex justify-center">
        <button
          onClick={onRetry}
          className="btn-secondary"
        >
          Tentar de novo
        </button>
      </div>
    </div>
  )
}

// State of a signal whose growth speed can't be measured on our snapshots yet.
function AwaitingBadge() {
  return (
    <span
      className="px-2 py-0.5 rounded-full text-xs text-soft border border-dashed border-poeira whitespace-nowrap"
      title={AWAITING_HINT}
    >
      aguardando histórico
    </span>
  )
}

function ExternalTitle({ href, children, className = '' }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className={`text-luar hover:underline underline-offset-4 ${className}`}
    >
      {children}
    </a>
  )
}

// Fetch with loading/error state; `deps` re-run the fetch.
export function useFetch(fetcher, deps) {
  const [state, setState] = useState({ data: null, loading: true, error: false })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let alive = true
    setState((s) => ({ ...s, loading: true, error: false }))
    fetcher()
      .then((data) => alive && setState({ data, loading: false, error: false }))
      .catch(() => alive && setState({ data: null, loading: false, error: true }))
    return () => {
      alive = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, attempt])

  return { ...state, retry: () => setAttempt((a) => a + 1) }
}

// ── Trending ─────────────────────────────────────────────────────────────────

function ScoreBar({ value, leader }) {
  const pct = Math.max(0, Math.min(100, (value ?? 0) * 100))
  return (
    <div className="h-1 w-full bg-raised rounded-full overflow-hidden">
      <div className={`h-full rounded-full ${leader ? 'bg-luar' : 'bg-poeira'}`} style={{ width: `${pct}%` }} />
    </div>
  )
}

function TopicCard({ topic, rank }) {
  const sources = [...topic.sources].sort((a, b) => b.score - a.score)
  return (
    <div className="card p-4 sm:p-5 space-y-3">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2 flex-wrap min-w-0">
          <span className="text-soft font-mono text-xs tabular shrink-0">{String(rank).padStart(2, '0')}</span>
          <span className="px-2.5 py-0.5 rounded-full font-mono text-xs bg-raised text-luar border border-edge">
            {topic.theme}
          </span>
          {topic.trending && (
            <span className="px-2.5 py-0.5 rounded-full font-mono text-xs text-luar border border-luar">
              trending
            </span>
          )}
          <span className="text-xs text-soft">
            {topic.source_count} {topic.source_count === 1 ? 'fonte corrobora' : 'fontes corroboram'}
          </span>
        </div>
        <div className="text-right shrink-0">
          <p className="font-display font-bold text-2xl text-luar tabular leading-none">{fmtScore(topic.score)}</p>
          <p className="font-mono text-[10px] text-soft uppercase tracking-[0.1em] mt-1">score</p>
        </div>
      </div>

      <ScoreBar value={topic.score} leader={rank === 1} />

      {topic.languages.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 text-xs text-soft">
          <span>em</span>
          {topic.languages.slice(0, 6).map((l) => (
            <LanguageBadge key={l} language={l} />
          ))}
        </div>
      )}

      {sources.length > 0 && (
        <ul className="divide-y divide-edge border-t border-edge">
          {sources.map((s) => (
            <li key={s.source} className="pt-2 mt-2 first:mt-0 flex items-start gap-3 text-xs">
              <span
                className={`font-mono w-28 shrink-0 truncate ${
                  s.corroborates ? 'text-luar' : 'text-soft'
                }`}
                title={s.corroborates ? 'corrobora o tema' : 'abaixo do limiar'}
              >
                {s.corroborates ? '●' : '○'} {s.source}
              </span>
              <span className="flex-1 min-w-0">
                <ExternalTitle href={s.top_signal.url} className="line-clamp-1">
                  {s.top_signal.title}
                </ExternalTitle>
                <span className="text-soft">
                  {s.basis === 'velocity' && s.top_signal.velocity_per_day != null
                    ? `${s.top_signal.velocity_estimated ? '≈ ' : ''}${fmtVelocity(s.top_signal.velocity_per_day)} ${s.top_signal.metric_label}/dia`
                    : `${fmtNumber(s.top_signal.metric)} ${s.top_signal.metric_label}`}
                  {s.top_signal.velocity_estimated && (
                    <span title={AWAITING_HINT}> (aguardando histórico)</span>
                  )}
                  {' · '}p{Math.round(s.top_signal.percentile)}
                  {' · '}
                  {s.signal_count} {s.signal_count === 1 ? 'sinal' : 'sinais'}
                </span>
              </span>
              <span className="font-mono text-luar tabular shrink-0">{fmtScore(s.score)}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function TrendingTab({ languages }) {
  const [windowDays, setWindowDays] = useState(7)
  const [onlyTrending, setOnlyTrending] = useState(false)
  const [language, setLanguage] = useState('')
  const [category, setCategory] = useState('')
  const { data, loading, error, retry } = useFetch(
    () => getSignalsTrending(windowDays, onlyTrending, 30, language || undefined, category || undefined),
    [windowDays, onlyTrending, language, category],
  )

  const topics = data?.data ?? []
  const categories = data?.categories ?? []
  const withoutThemes = (data?.sources_without_themes ?? []).filter((s) => s.signal_count > 0)
  const stackDemand = data?.stack_demand
  const skipped = data?.sources_skipped ?? []
  const awaiting = data?.awaiting_history ?? []

  return (
    <div className="space-y-4">
      <Toolbar
        note={
          data?.sources_scored?.length
            ? `Fontes pontuadas: ${data.sources_scored.join(', ')}`
            : null
        }
      >
        <Segmented options={WINDOW_OPTIONS} value={windowDays} onChange={setWindowDays} />
        <LanguageSelect languages={languages} value={language} onChange={setLanguage} />
        <label className="pill cursor-pointer select-none">
          <input
            type="checkbox"
            checked={onlyTrending}
            onChange={(e) => setOnlyTrending(e.target.checked)}
            className="accent-luar"
          />
          Só trending
        </label>
      </Toolbar>

      {stackDemand && (
        <p className="text-xs text-soft">
          Demanda de vagas para <span className="text-luar">{stackDemand.language}</span>:{' '}
          <span className="font-mono text-luar tabular">{fmtScore(stackDemand.demand_score)}</span>
          {' '}(contexto, não entra no score)
        </p>
      )}

      {(categories.length > 0 || category) && (
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <span className="text-soft mr-1">Categoria</span>
          <button
            onClick={() => setCategory('')}
            className={!category ? 'pill-active' : 'pill'}
          >
            todas
          </button>
          {categories.map((c) => (
            <button
              key={c.theme}
              onClick={() => setCategory(c.theme === category ? '' : c.theme)}
              className={c.theme === category ? 'pill-active' : 'pill'}
              title={`${c.signal_count} sinais`}
            >
              {c.theme} <span className="font-mono opacity-70">{c.signal_count}</span>
            </button>
          ))}
        </div>
      )}

      {loading ? (
        <Loading />
      ) : error ? (
        <ErrorState onRetry={retry} />
      ) : topics.length === 0 ? (
        <EmptyState
          message="Nenhum tema pontuado nesta janela."
          hint="Os temas aparecem quando as fontes de sinais têm amostra suficiente. Aguarde os próximos ciclos de coleta."
        />
      ) : (
        <div className="grid gap-3">
          {topics.map((t, i) => (
            <TopicCard key={t.theme} topic={t} rank={i + 1} />
          ))}
        </div>
      )}

      {!loading && !error && (skipped.length > 0 || awaiting.length > 0 || withoutThemes.length > 0) && (
        <div className="text-xs text-soft space-y-1 border-t border-edge pt-3">
          {skipped.map((s) => (
            <p key={s.source}>
              <span className="font-mono">{s.source}</span>: fora da pontuação ({s.signal_count} de{' '}
              {s.min_sample} sinais mínimos)
            </p>
          ))}
          {withoutThemes.map((s) => (
            <p key={s.source}>
              <span className="font-mono">{s.source}</span>: fora do ranking de temas (
              {fmtNumber(s.signal_count)} sinais; {s.reason})
            </p>
          ))}
          {awaiting.map((a) => (
            <p key={a.source}>
              <span className="font-mono">{a.source}</span>: aguardando histórico
              {a.estimated > 0 &&
                ` · ${plural(a.estimated, 'sinal', 'sinais')} com velocidade estimada`}
              {a.signals > 0 &&
                ` · ${plural(a.signals, 'sinal', 'sinais')} sem velocidade, fora do ranking`}
            </p>
          ))}
        </div>
      )}
    </div>
  )
}

// ── Rising ───────────────────────────────────────────────────────────────────

export function RisingRow({ item, rank }) {
  const positive = item.velocity_per_day >= 0
  const estimated = item.basis === 'estimated'
  // GitHub titles come as "owner/repo — description".
  const [name, ...rest] = item.title.split(' — ')
  const description = rest.join(' — ')
  return (
    <div className="card p-4 hover:border-poeira hover:bg-raised transition-colors">
      <div className="flex items-start justify-between gap-3">
        <div className="flex-1 min-w-0 space-y-1">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-soft font-mono text-xs tabular shrink-0">{String(rank).padStart(2, '0')}</span>
            <ExternalTitle href={item.url} className="font-mono text-sm truncate">
              {name}
            </ExternalTitle>
            <LanguageBadge language={item.topic} />
          </div>
          {description && (
            <p className="text-soft text-xs line-clamp-2 leading-relaxed">{description}</p>
          )}
          <p className="text-xs text-soft">
            {fmtNumber(item.metric)} {item.metric_label} no total ·{' '}
            {estimated
              ? `criado há ${fmtNumber(item.age_days)} ${item.age_days === 1 ? 'dia' : 'dias'}`
              : `observado por ${item.days_observed} ${item.days_observed === 1 ? 'dia' : 'dias'}`}
          </p>
        </div>
        <div className="flex flex-col items-end gap-1 shrink-0">
          <span className={`font-mono text-sm tabular ${positive ? 'text-up' : 'text-down'}`}>
            {estimated ? '≈ ' : ''}
            {fmtVelocity(item.velocity_per_day)}/dia
          </span>
          {estimated ? (
            <AwaitingBadge />
          ) : (
            <span className="text-xs font-mono text-soft tabular">
              {item.change >= 0 ? '+' : ''}
              {fmtNumber(item.change)} na janela
            </span>
          )}
        </div>
      </div>
    </div>
  )
}

// How much of the ranking is still waiting for history; nothing once all is measured.
function HistoryNotice({ measured, estimated, awaiting }) {
  if (!estimated && !awaiting) return null
  const ranked = measured + estimated
  return (
    <div className="bg-card border border-dashed border-poeira rounded-card px-4 py-3 text-xs text-soft space-y-1">
      <p className="text-luar font-medium">Aguardando histórico</p>
      {estimated > 0 && (
        <p>
          {measured === 0
            ? `Nenhuma velocidade foi medida ainda: ${plural(estimated, 'repositório está ordenado', 'repositórios estão ordenados')} pela estimativa (estrelas ÷ dias desde a criação).`
            : `${fmtNumber(estimated)} de ${fmtNumber(ranked)} repositórios ainda ${estimated === 1 ? 'está' : 'estão'} com velocidade estimada.`}{' '}
          A medida aparece quando forem vistos em coletas de dias diferentes.
        </p>
      )}
      {awaiting > 0 && (
        <p>{plural(awaiting, 'repositório sem velocidade', 'repositórios sem velocidade')}, fora da lista por enquanto.</p>
      )}
    </div>
  )
}

function RisingTab({ languages }) {
  const [windowDays, setWindowDays] = useState(7)
  const [topic, setTopic] = useState('')
  const { data, loading, error, retry } = useFetch(
    () => getSignalsRising(topic || undefined, windowDays, 30),
    [windowDays, topic],
  )

  const items = data?.data ?? []

  return (
    <div className="space-y-4">
      <Toolbar>
        <Segmented options={WINDOW_OPTIONS} value={windowDays} onChange={setWindowDays} />
        <LanguageSelect languages={languages} value={topic} onChange={setTopic} />
      </Toolbar>

      {!loading && !error && items.length > 0 && (
        <HistoryNotice
          measured={data?.measured ?? 0}
          estimated={data?.estimated ?? 0}
          awaiting={data?.awaiting_history ?? 0}
        />
      )}

      {loading ? (
        <Loading />
      ) : error ? (
        <ErrorState onRetry={retry} />
      ) : items.length === 0 && data?.awaiting_history ? (
        <EmptyState
          message="Aguardando histórico."
          hint={`${plural(data.awaiting_history, 'repositório coletado ainda não tem', 'repositórios coletados ainda não têm')} velocidade. Ela aparece depois de coletas em dias diferentes.`}
        />
      ) : items.length === 0 ? (
        <EmptyState
          message="Nenhum repositório com velocidade para mostrar."
          hint="Os repositórios aparecem a partir da primeira coleta, com a velocidade estimada pela idade. Aguarde o próximo ciclo de coleta."
        />
      ) : (
        <div className="grid gap-3">
          {items.map((item, i) => (
            <RisingRow key={item.url} item={item} rank={i + 1} />
          ))}
        </div>
      )}
    </div>
  )
}

// ── Pains ────────────────────────────────────────────────────────────────────

// How crowded the pain's keyword is on GitHub (collector/pain_free_space.py).
function FreeSpaceLine({ space }) {
  const top = space.top_active
  const checked = new Date(space.checked_at).toLocaleDateString('pt-BR')
  return (
    <p
      className="text-xs text-soft"
      title={`Busca no GitHub em ${checked}: repositórios que citam a palavra no nome, na descrição ou nos tópicos. É uma estimativa.`}
    >
      Espaço livre · <span className="font-mono">{space.keyword}</span>:{' '}
      {space.total_repos === 0 ? (
        'nenhum repositório'
      ) : (
        <>
          {fmtNumber(space.total_repos)} repositórios, {fmtNumber(space.active_repos)} ativos
          {top && (
            <>
              {' '}· maior ativo:{' '}
              <ExternalTitle href={top.url} className="font-mono underline">
                {top.full_name}
              </ExternalTitle>{' '}
              ★ {fmtNumber(top.stars)}
            </>
          )}
        </>
      )}
    </p>
  )
}

export function PainRow({ pain }) {
  const kind = PAIN_KINDS.find((k) => k.value === pain.kind)
  const isIssue = pain.source === 'github_issues'
  const sourceLabel = PAIN_SOURCES.find((s) => s.value === pain.source)?.label ?? pain.source
  return (
    <div className="card p-4 hover:border-poeira hover:bg-raised transition-colors">
      <div className="flex items-start justify-between gap-3">
        <div className="flex-1 min-w-0 space-y-1">
          <p className="text-xs font-mono text-soft truncate">{pain.repository ?? sourceLabel}</p>
          <ExternalTitle href={pain.url} className="block text-sm font-medium line-clamp-2">
            {pain.title}
          </ExternalTitle>
          <div className="flex items-center gap-2 flex-wrap text-xs text-soft">
            <span>
              {isIssue ? 'aberta' : 'publicada'} {timeAgo(pain.published_at)}
            </span>
            {kind && (
              <span
                title={kind.hint}
                className="px-2 py-0.5 rounded-full border border-poeira text-luar"
              >
                {kind.label}
              </span>
            )}
            {pain.tags.slice(0, 4).map((t) => (
              <span key={t} className="px-2 py-0.5 rounded-full font-mono bg-raised border border-edge">
                {t}
              </span>
            ))}
          </div>
          {pain.free_space && <FreeSpaceLine space={pain.free_space} />}
        </div>
        <div className="flex flex-col items-end gap-1 shrink-0 font-mono tabular">
          {isIssue ? (
            <>
              <span className="text-sm text-luar">👍 {fmtNumber(pain.metric)}</span>
              <span className="text-xs text-soft">{fmtNumber(pain.reactions_total)} reações</span>
            </>
          ) : (
            <span className="text-sm text-luar">
              {fmtNumber(pain.metric)} {PAIN_UNITS[pain.metric_label] ?? pain.metric_label}
            </span>
          )}
          {(isIssue || pain.comments_count > 0) && (
            <span className="text-xs text-soft">{fmtNumber(pain.comments_count)} comentários</span>
          )}
        </div>
      </div>
    </div>
  )
}

function PainsTab({ languages }) {
  const [sort, setSort] = useState('thumbs_up')
  const [language, setLanguage] = useState('')
  const [kind, setKind] = useState('')
  const [source, setSource] = useState('')
  const [extra, setExtra] = useState([])
  const [loadingMore, setLoadingMore] = useState(false)
  const { data, loading, error, retry } = useFetch(() => {
    setExtra([])
    return getSignalsPains({
      sort,
      language: language || undefined,
      source: source || undefined,
      kind: kind || undefined,
      limit: PAGE_SIZE,
    })
  }, [sort, language, source, kind])

  const pains = [...(data?.data ?? []), ...extra]
  const total = data?.meta?.total ?? 0
  // The counts ignore the kind filter, so each option says how many it would show.
  const kindCounts = data?.meta?.kinds ?? {}
  const kindOptions = [
    { value: '', label: 'Todas' },
    ...PAIN_KINDS.map((k) => ({
      value: k.value,
      label: kindCounts[k.value] != null ? `${k.label} (${fmtNumber(kindCounts[k.value])})` : k.label,
    })),
  ]

  function loadMore() {
    setLoadingMore(true)
    getSignalsPains({
      sort,
      language: language || undefined,
      source: source || undefined,
      kind: kind || undefined,
      limit: PAGE_SIZE,
      offset: pains.length,
    })
      .then((r) => setExtra((prev) => [...prev, ...(r?.data ?? [])]))
      .catch(() => {})
      .finally(() => setLoadingMore(false))
  }

  return (
    <div className="space-y-4">
      <Toolbar
        note={
          data
            ? `${fmtNumber(total)} dores · coletado ${timeAgo(data.meta?.last_collected_at)}`
            : null
        }
      >
        <Segmented options={PAIN_SORT_OPTIONS} value={sort} onChange={setSort} />
        <LanguageSelect languages={languages} value={language} onChange={setLanguage} />
      </Toolbar>
      <Segmented
        options={[{ value: '', label: 'Todas as fontes' }, ...PAIN_SOURCES]}
        value={source}
        onChange={setSource}
        label="Fonte da dor"
      />
      <Segmented options={kindOptions} value={kind} onChange={setKind} label="Tipo de dor" />

      {loading ? (
        <Loading />
      ) : error ? (
        <ErrorState onRetry={retry} />
      ) : pains.length === 0 ? (
        <EmptyState
          message="Nenhuma dor encontrada."
          hint="As dores vêm de issues abertas no GitHub, perguntas sem resposta no Stack Overflow, Ask HN e pedidos de ferramenta. Verifique se as fontes estão habilitadas."
        />
      ) : (
        <>
          <div className="grid gap-3">
            {pains.map((p) => (
              <PainRow key={p.url} pain={p} />
            ))}
          </div>
          {pains.length < total && (
            <div className="flex justify-center">
              <button
                onClick={loadMore}
                disabled={loadingMore}
                className="btn-secondary"
              >
                {loadingMore && <Spinner size="sm" />}
                Carregar mais
              </button>
            </div>
          )}
        </>
      )}
    </div>
  )
}

// ── Page ─────────────────────────────────────────────────────────────────────

export default function Signals() {
  const [params, setParams] = useSearchParams()
  const tab = TABS.some((t) => t.value === params.get('tab')) ? params.get('tab') : 'trending'
  const current = TABS.find((t) => t.value === tab)
  const [languages, setLanguages] = useState([])

  useEffect(() => {
    getLanguages()
      .then((r) => setLanguages(r?.data ?? []))
      .catch(() => {})
  }, [])

  return (
    <div className="space-y-6">
      <PageHeader title="Sinais" hint={current.hint} />

      <div className="flex flex-wrap gap-2 border-b border-edge pb-4" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.value}
            type="button"
            role="tab"
            aria-selected={tab === t.value}
            onClick={() => setParams({ tab: t.value }, { replace: true })}
            className={`${tab === t.value ? 'pill-active' : 'pill'} !min-h-11 !px-5 !text-sm`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'trending' && <TrendingTab languages={languages} />}
      {tab === 'rising' && <RisingTab languages={languages} />}
      {tab === 'pains' && <PainsTab languages={languages} />}
    </div>
  )
}
