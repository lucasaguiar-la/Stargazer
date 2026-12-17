// The Stargazer symbol (small cut) in one colour: the point becomes a hole.
const STAR = 'M128 24Q147 89 212 108Q143.2 132.7 128 234Q112.8 132.7 44 108Q109 89 128 24Z'
const HOLE = 'M105 108a23 23 0 1 0 46 0a23 23 0 1 0 -46 0Z'

export default function StarMark({ className = '' }) {
  return (
    <svg viewBox="15 16 226 226" className={className} fill="currentColor" aria-hidden="true" focusable="false">
      <path fillRule="evenodd" d={STAR + HOLE} />
    </svg>
  )
}
