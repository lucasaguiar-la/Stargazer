import StarMark from './StarMark'

export default function EmptyState({ message = 'Nenhum dado encontrado.', hint }) {
  return (
    <div className="flex flex-col items-center justify-center py-20 gap-3 text-center">
      <StarMark className="w-10 h-10 text-poeira" />
      <p className="text-luar text-sm">{message}</p>
      {hint && <p className="text-xs text-soft max-w-sm leading-relaxed">{hint}</p>}
    </div>
  )
}
