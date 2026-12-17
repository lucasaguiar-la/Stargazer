export default function PageHeader({ title, hint, children }) {
  return (
    <div className="flex flex-col md:flex-row gap-4 md:items-end">
      <div>
        <h1 className="font-display font-bold text-3xl tracking-[-0.02em] text-luar">{title}</h1>
        {hint && <p className="text-sm text-soft mt-1">{hint}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2 md:ml-auto">{children}</div>}
    </div>
  )
}
