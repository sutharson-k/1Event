import { useSyncExternalStore } from 'react'

export type Theme = 'dark' | 'light'
const KEY = 'eventhub.theme' // index.html reads the same key before first paint
const listeners = new Set<() => void>()

const read = (): Theme => (document.documentElement.dataset.theme === 'light' ? 'light' : 'dark')

function setTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme
  try {
    localStorage.setItem(KEY, theme)
  } catch {
    // Storage can be blocked; the choice then lasts for this page view.
  }
  listeners.forEach((listener) => listener())
}

export function useTheme() {
  const theme = useSyncExternalStore((listener) => {
    listeners.add(listener)
    return () => listeners.delete(listener)
  }, read)
  return { theme, toggle: () => setTheme(theme === 'dark' ? 'light' : 'dark') }
}
