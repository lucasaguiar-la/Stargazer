// `level` 2 is for a header inside a page that already has its own h1 (the Explorar tabs).
export default function PageHeader({ title, hint, children, level = 1 }) {
  const Title = level === 1 ? 'h1' : 'h2'
  const size = level === 1 ? 'text-3xl' : 'text-2xl'
  return (
    <div className="flex flex-col md:flex-row gap-4 md:items-end">
      <div>
        <Title className={`font-display font-bold ${size} tracking-[-0.02em] text-luar`}>{title}</Title>
        {hint && <p className="text-sm text-soft mt-1">{hint}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2 md:ml-auto">{children}</div>}
    </div>
  )
}
