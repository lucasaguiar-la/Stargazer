export default function Segmented({ options, value, onChange, label }) {
  return (
    <div className="flex flex-wrap gap-2" role="group" aria-label={label}>
      {options.map((opt) => (
        <button
          key={opt.value}
          type="button"
          aria-pressed={value === opt.value}
          onClick={() => onChange(opt.value)}
          className={value === opt.value ? 'pill-active' : 'pill'}
        >
          {opt.label}
        </button>
      ))}
    </div>
  )
}
