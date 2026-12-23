import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, api } from '../../services/api'
import { errorText } from '../student/lib'

export type Mark = 'present' | 'absent'
type SaveState = 'saved' | 'saving' | 'failed'
const BATCH = 200 // the server's limit for one request

/** Shows marks at once and sends them in small batches. Failed marks stay queued until they are retried. */
export function useAttendance(eventId: string, onDropped: (message: string) => void) {
  const [marks, setMarks] = useState<Record<string, Mark>>({})
  const [state, setState] = useState<SaveState>('saved')
  const [problem, setProblem] = useState<string | null>(null)
  const [waiting, setWaiting] = useState(0)
  const queue = useRef(new Map<string, Mark>())
  const sending = useRef(false)
  const timer = useRef(0)
  const dropped = useRef(onDropped)
  useEffect(() => { dropped.current = onDropped })

  const flush = useCallback(async () => {
    window.clearTimeout(timer.current)
    if (sending.current || queue.current.size === 0) return
    sending.current = true
    setState('saving')
    setProblem(null)
    while (queue.current.size > 0) {
      const batch = [...queue.current].slice(0, BATCH)
      try {
        await api.put(`/admin/events/${eventId}/attendance`, { marks: batch.map(([registrationCode, status]) => ({ registrationCode, status })) })
        // A mark changed while it was being sent stays queued.
        for (const [code, status] of batch) if (queue.current.get(code) === status) queue.current.delete(code)
      } catch (error) {
        const unknown = error instanceof ApiError
          ? error.fields.flatMap((field) => batch[Number(/^marks\.(\d+)\./.exec(field.field)?.[1])]?.[0] ?? [])
          : []
        if (unknown.length === 0) {
          setState('failed')
          setProblem(errorText(error))
          sending.current = false
          setWaiting(queue.current.size)
          return
        }
        // One cancelled registration must not hold back everyone else's marks.
        for (const code of unknown) queue.current.delete(code)
        setMarks((all) => Object.fromEntries(Object.entries(all).filter(([code]) => !unknown.includes(code))))
        dropped.current(`Not marked, because the registration is no longer confirmed: ${unknown.join(', ')}.`)
      }
      setWaiting(queue.current.size)
    }
    sending.current = false
    setState('saved')
  }, [eventId])

  const mark = useCallback((codes: string[], status: Mark) => {
    setMarks((all) => ({ ...all, ...Object.fromEntries(codes.map((code) => [code, status])) }))
    for (const code of codes) queue.current.set(code, status)
    setWaiting(queue.current.size)
    setState('saving')
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(flush, 500)
  }, [flush])

  // Marks made just before leaving the page are still sent.
  useEffect(() => () => { void flush() }, [flush])

  return { marks, mark, state, problem, waiting, retry: flush }
}
