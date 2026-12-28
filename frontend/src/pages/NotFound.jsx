import { Link } from 'react-router-dom'
import PageHeader from '../components/PageHeader'

export default function NotFound() {
  return (
    <div className="space-y-6 py-10">
      <PageHeader title="Página não encontrada" hint="Este endereço não existe no Stargazer." />
      <div className="flex flex-wrap gap-3">
        <Link to="/" className="btn-primary">
          Voltar ao início
        </Link>
        <Link to="/search" className="btn-secondary">
          Buscar repositórios
        </Link>
      </div>
    </div>
  )
}
