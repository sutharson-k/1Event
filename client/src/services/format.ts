const TIME_ZONE = 'Asia/Kolkata'
const OFFSET_MS = 330 * 60_000 // India has no daylight saving

const date = new Intl.DateTimeFormat('en-IN', { timeZone: TIME_ZONE, day: 'numeric', month: 'short', year: 'numeric' })
const time = new Intl.DateTimeFormat('en-IN', { timeZone: TIME_ZONE, hour: 'numeric', minute: '2-digit', hour12: true })
const parts = new Intl.DateTimeFormat('en-IN', { timeZone: TIME_ZONE, weekday: 'short', day: 'numeric', month: 'short' })

export const formatDate = (ms: number) => date.format(ms)
export const formatTime = (ms: number) => time.format(ms)
export const formatDateTime = (ms: number) => `${formatDate(ms)}, ${formatTime(ms)}`

export function formatRange(start: number, end: number): string {
  return formatDate(start) === formatDate(end)
    ? `${formatDateTime(start)} to ${formatTime(end)}`
    : `${formatDateTime(start)} to ${formatDateTime(end)}`
}

/** Pieces for the date block on event cards. */
export function dateParts(ms: number): { weekday: string; day: string; month: string } {
  const found = Object.fromEntries(parts.formatToParts(ms).map((part) => [part.type, part.value]))
  return { weekday: found.weekday, day: found.day, month: found.month }
}

/** For <input type="datetime-local">, read and written as India time. */
export function toInputValue(ms: number | null | undefined): string {
  return ms === null || ms === undefined ? '' : new Date(ms + OFFSET_MS).toISOString().slice(0, 16)
}

export function fromInputValue(text: string): number | null {
  if (!text) return null
  const ms = Date.parse(`${text.length === 16 ? `${text}:00` : text}+05:30`)
  return Number.isNaN(ms) ? null : ms
}
