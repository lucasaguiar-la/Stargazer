import StarMark from './StarMark'

export default function Spinner({ size = 'md' }) {
  // Inside buttons: a small ring in the text colour.
  if (size === 'sm') {
    return (
      <span className="w-4 h-4 border-2 border-current border-r-transparent rounded-full animate-spin" aria-hidden="true" />
    )
  }
  return (
    <div role="status" className="flex flex-col items-center gap-3">
      <StarMark className={`${size === 'lg' ? 'w-10 h-10' : 'w-7 h-7'} text-poeira animate-pulse`} />
      <span className="text-xs text-soft">Carregando…</span>
    </div>
  )
}
