import { Link, NavLink } from 'react-router-dom'
import logo from '../assets/brand/stargazer-horizontal-reverse.svg'
import mark from '../assets/brand/stargazer-symbol-small-reverse.svg'
import { REPO_URL } from '../links'

const LINKS = [
  { to: '/', label: 'Home', end: true, display: 'hidden sm:flex' },
  { to: '/signals', label: 'Sinais' },
  { to: '/trending', label: 'Trending' },
  { to: '/reports', label: 'Relatórios' },
  { to: '/search', label: 'Buscar' },
]

export default function Navbar() {
  return (
    <header className="sticky top-0 z-50 border-b border-edge bg-canvas">
      <div className="max-w-6xl mx-auto px-4 sm:px-8 h-16 flex items-center justify-between gap-3">
        <Link to="/" className="flex items-center shrink-0 min-h-11" aria-label="Stargazer, página inicial">
          <img src={logo} alt="Stargazer" className="hidden md:block h-8 w-auto" />
          <img src={mark} alt="Stargazer" className="md:hidden h-7 w-auto" />
        </Link>

        <div className="flex items-center gap-4">
          <nav aria-label="Principal" className="flex items-center gap-1 sm:gap-3">
            {LINKS.map(({ to, label, end, display = 'flex' }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) =>
                  `${display} relative items-center min-h-11 px-1.5 sm:px-2 text-[13px] sm:text-sm transition-colors ${
                    isActive ? 'text-luar font-medium' : 'text-soft hover:text-luar'
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    {label}
                    {/* The brand's "you are here" point marks the active item. */}
                    {isActive && (
                      <span
                        className="absolute bottom-1 left-1/2 -translate-x-1/2 w-1.5 h-1.5 rounded-full bg-lava"
                        aria-hidden="true"
                      />
                    )}
                  </>
                )}
              </NavLink>
            ))}
          </nav>
          <a href={REPO_URL} target="_blank" rel="noopener noreferrer" className="btn-secondary !hidden lg:!inline-flex">
            GitHub
          </a>
        </div>
      </div>
    </header>
  )
}
