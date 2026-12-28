import { useEffect, useState } from 'react'

// Fetch with loading/error state; `deps` re-run the fetch, and `retry` runs it again.
export function useFetch(fetcher, deps) {
  const [state, setState] = useState({ data: null, loading: true, error: false })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let alive = true
    setState((s) => ({ ...s, loading: true, error: false }))
    fetcher()
      .then((data) => alive && setState({ data, loading: false, error: false }))
      .catch(() => alive && setState({ data: null, loading: false, error: true }))
    return () => {
      alive = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, attempt])

  return { ...state, retry: () => setAttempt((a) => a + 1) }
}
