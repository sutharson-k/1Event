import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from './api'

type State<T> = { key: string | null; attempt: number; data?: T; error?: ApiError }

function asApiError(cause: unknown): ApiError {
  if (cause instanceof ApiError) return cause
  return new ApiError(0, 'unexpected', 'Something went wrong while loading this. Try again.')
}

/** Loads data for `key`; null means "do not load". Data stays on screen during reload(). */
export function useQuery<T>(key: string | null, load: () => Promise<T>) {
  const [state, setState] = useState<State<T>>({ key: null, attempt: 0 })
  const [attempt, setAttempt] = useState(0)
  const loader = useRef(load)
  useEffect(() => {
    loader.current = load
  })

  useEffect(() => {
    if (key === null) return
    let current = true
    loader.current().then(
      (data) => current && setState({ key, attempt, data }),
      (cause) =>
        current &&
        setState((previous) => ({ key, attempt, data: previous.key === key ? previous.data : undefined, error: asApiError(cause) })),
    )
    return () => {
      current = false
    }
  }, [key, attempt])

  const reload = useCallback(() => setAttempt((n) => n + 1), [])
  const sameKey = key !== null && state.key === key
  const settled = sameKey && state.attempt === attempt
  return {
    data: sameKey ? state.data : undefined,
    error: settled ? state.error : undefined,
    loading: key !== null && !settled,
    reload,
  }
}
