import logo from '../assets/brand/stargazer-horizontal-reverse.svg'

export default function Footer() {
  return (
    <footer className="border-t border-edge">
      <div className="max-w-6xl mx-auto px-4 sm:px-8 py-8 flex flex-wrap items-center justify-between gap-x-10 gap-y-4">
        <img src={logo} alt="Stargazer" className="h-7 w-auto" />
        <p className="text-sm text-soft leading-relaxed">
          Open source · por Lucas Aguiar ·{' '}
          <a href="https://lucasaguiar.online" className="text-luar underline underline-offset-4 decoration-edge hover:decoration-luar">
            lucasaguiar.online
          </a>
          <br />
          Antes chamado Meridian.
        </p>
      </div>
    </footer>
  )
}
