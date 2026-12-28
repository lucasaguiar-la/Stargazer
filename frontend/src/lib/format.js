// Number and date formatting shared by the pages (pt-BR).

export function fmtNumber(n) {
  return n == null ? '—' : n.toLocaleString('pt-BR')
}

export function plural(n, one, many) {
  return `${fmtNumber(n)} ${n === 1 ? one : many}`
}

// A 0-1 score as 0-100.
export function fmtScore(score) {
  return score == null ? '—' : Math.round(score * 100)
}

// A growth speed, signed, with fewer decimals the bigger it is.
export function fmtVelocity(v) {
  if (v == null) return '—'
  const abs = Math.abs(v)
  const digits = abs >= 100 ? 0 : abs >= 10 ? 1 : 2
  const s = v.toLocaleString('pt-BR', { maximumFractionDigits: digits })
  return v > 0 ? `+${s}` : s
}

export function timeAgo(isoString) {
  if (!isoString) return '—'
  const diff = (Date.now() - new Date(isoString).getTime()) / 1000
  if (diff < 60) return 'agora'
  if (diff < 3600) return `há ${Math.floor(diff / 60)} min`
  if (diff < 86400) return `há ${Math.floor(diff / 3600)} h`
  const days = Math.floor(diff / 86400)
  if (days < 30) return `há ${days} ${days === 1 ? 'dia' : 'dias'}`
  const months = Math.floor(days / 30)
  if (months < 12) return `há ${months} ${months === 1 ? 'mês' : 'meses'}`
  const years = Math.floor(days / 365)
  return `há ${years} ${years === 1 ? 'ano' : 'anos'}`
}
