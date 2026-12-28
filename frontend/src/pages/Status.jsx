import { getCollectorStatus } from '../api/client'
import EmptyState from '../components/EmptyState'
import PageHeader from '../components/PageHeader'
import SourceStatusPanel, { failingSources } from '../components/SourceStatusPanel'
import { useFetch } from '../hooks/useFetch'
import { ErrorState, Loading } from './Signals'

// Health of each collector source. It is for whoever runs the server, so it lives
// outside the landing page and is linked from the footer.
export default function Status() {
  const { data, loading, error, retry } = useFetch(() => getCollectorStatus(), [])
  const sources = data?.sources ?? []
  const failing = failingSources(sources)
  const active = sources.filter((s) => s.enabled).length

  const hint =
    sources.length === 0
      ? 'Situação da coleta em cada fonte'
      : failing.length === 0
        ? 'Todas as fontes ativas estão em dia'
        : `${failing.length} de ${active} fontes ativas precisam de atenção`

  return (
    <div className="space-y-6">
      <PageHeader title="Status das fontes" hint={hint} />
      {loading ? (
        <Loading />
      ) : error ? (
        <ErrorState onRetry={retry} />
      ) : sources.length === 0 ? (
        <EmptyState message="Nenhuma fonte registrada ainda." />
      ) : (
        <SourceStatusPanel sources={sources} />
      )}
    </div>
  )
}
