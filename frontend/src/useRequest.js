import { useEffect, useState } from 'react'

// Runs `load()` whenever `key` changes and keeps only the newest answer, so a
// slow old request never overwrites a newer one. A null key loads nothing.
// Returns { data, error, loading }; while loading, data is the previous answer.
export function useRequest(key, load) {
  const [result, setResult] = useState({ key: null, data: null, error: null })

  useEffect(() => {
    if (key === null) return undefined
    let current = true
    load().then(
      data => current && setResult({ key, data, error: null }),
      error => current && setResult({ key, data: null, error }),
    )
    return () => {
      current = false
    }
    // `load` is a new function on every render; `key` says when to reload.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key])

  if (key === null) return { data: null, error: null, loading: false }
  // While a new answer loads, keep showing the previous one (no flicker).
  if (result.key !== key) return { data: result.data, error: null, loading: true }
  return { data: result.data, error: result.error, loading: false }
}
