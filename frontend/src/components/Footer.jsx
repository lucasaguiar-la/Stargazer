import { useState } from 'react'
import { Link } from 'react-router-dom'
import { setAdminToken, useAdmin } from '../admin'
import { checkAdminToken } from '../api/client'
import logo from '../assets/brand/stargazer-horizontal-reverse.svg'

const ERRORS = {
  401: 'Token inválido.',
  429: 'Muitas tentativas. Tente de novo em alguns minutos.',
  503: 'O modo admin está desligado neste servidor (ADMIN_TOKEN não configurado).',
}

// Admin mode: a visitor never sees it; whoever has the token switches it on for this tab,
// and the actions that need it (generating a report) appear.
function AdminToggle() {
  const admin = useAdmin()
  const [open, setOpen] = useState(false)
  const [token, setToken] = useState('')
  const [error, setError] = useState('')
  const [checking, setChecking] = useState(false)

  if (admin) {
    return (
      <button type="button" onClick={() => setAdminToken(null)} className="underline underline-offset-4 hover:text-luar">
        Sair do modo admin
      </button>
    )
  }

  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)} className="underline underline-offset-4 hover:text-luar">
        Admin
      </button>
    )
  }

  function submit(e) {
    e.preventDefault()
    const value = token.trim()
    if (!value) return
    setChecking(true)
    setError('')
    checkAdminToken(value)
      .then(() => {
        setAdminToken(value)
        setToken('')
        setOpen(false)
      })
      .catch((err) => setError(ERRORS[err.status] ?? 'Não foi possível verificar o token.'))
      .finally(() => setChecking(false))
  }

  return (
    <form onSubmit={submit} className="flex flex-wrap items-center gap-2">
      <input
        type="password"
        value={token}
        onChange={(e) => setToken(e.target.value)}
        placeholder="Token de admin"
        aria-label="Token de admin"
        autoComplete="off"
        autoFocus
        className="field !min-h-9 !py-1 w-48"
      />
      <button type="submit" disabled={checking || !token.trim()} className="btn-secondary !min-h-9 !px-4 !text-xs">
        Entrar
      </button>
      <button type="button" onClick={() => { setOpen(false); setError('') }} className="underline underline-offset-4 hover:text-luar">
        Cancelar
      </button>
      {error && <span role="alert" className="w-full text-down">{error}</span>}
    </form>
  )
}

export default function Footer() {
  return (
    <footer className="border-t border-edge">
      <div className="max-w-6xl mx-auto px-4 sm:px-8 py-8 flex flex-wrap items-center justify-between gap-x-10 gap-y-4">
        <img src={logo} alt="Stargazer" className="h-7 w-auto" />
        <div className="space-y-2">
          <p className="text-sm text-soft leading-relaxed">
            Feito por Lucas Aguiar,{' '}
            <a href="https://lucasaguiar.online" className="text-luar underline underline-offset-4 decoration-edge hover:decoration-luar">
              lucasaguiar.online
            </a>
            <br />
            Antes chamado Meridian.
          </p>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-soft">
            <Link to="/status" className="underline underline-offset-4 hover:text-luar">
              Status das fontes
            </Link>
            <AdminToggle />
          </div>
        </div>
      </div>
    </footer>
  )
}
