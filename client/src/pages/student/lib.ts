/** Small helpers shared by the student and staff pages. */
import { useEffect, useState } from 'react'
import { useBlocker } from 'react-router'
import { ApiError, api } from '../../services/api'
import type { List } from '../../types/api'

export function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : 'Something went wrong. Please try again.'
}

/** `{field: message}` from a server error, with body prefixes such as `answers.` removed. */
export function fieldErrors(error: unknown, prefix = ''): Record<string, string> {
  const found: Record<string, string> = {}
  if (!(error instanceof ApiError)) return found
  for (const item of error.fields ?? []) {
    const name = prefix && item.field.startsWith(prefix) ? item.field.slice(prefix.length) : item.field
    found[name] ??= item.message
  }
  return found
}

/** Reads every page of a list. */
export async function getAll<T>(path: string, params: Record<string, string> = {}): Promise<T[]> {
  const items: T[] = []
  for (let page = 1; ; page++) {
    const part = await api.get<List<T>>(path, { ...params, page, pageSize: 100 })
    items.push(...part.items)
    if (part.items.length === 0 || items.length >= part.total) return items
  }
}

export function useDebounced<T>(value: T, delay = 300): T {
  const [settled, setSettled] = useState(value)
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(value), delay)
    return () => window.clearTimeout(timer)
  }, [value, delay])
  return settled
}

/**
 * Warns before a page with unsaved work is closed or left. Render <LeaveDialog blocker={...} />.
 * After saving, navigate with `state: { saved: true }` to skip the question.
 */
export function useUnsavedChanges(dirty: boolean) {
  useEffect(() => {
    if (!dirty) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])
  return useBlocker(({ currentLocation, nextLocation }) =>
    dirty && !nextLocation.state?.saved && (currentLocation.pathname !== nextLocation.pathname || currentLocation.search !== nextLocation.search))
}

/** Saves a private file. The token goes in a header, so a plain link would not work. */
export async function download(path: string, fileName: string): Promise<void> {
  const url = URL.createObjectURL(await api.blob(path))
  const link = document.createElement('a')
  link.href = url
  link.download = fileName
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000)
}
