import type { EventCard } from '../types/api'
import { formatDateTime } from './format'

/** One plain reason when registration is not possible, or null when it is. */
export function whyRegistrationIsUnavailable(event: EventCard): string | null {
  if (event.timing === 'cancelled') return 'This event was cancelled.'
  if (event.timing === 'completed') return 'This event has ended.'
  switch (event.registrationStatus) {
    case 'open':
      return null
    case 'not_yet_open':
      return `Registration opens ${formatDateTime(event.regOpensAt)}.`
    case 'full':
      return 'All seats are taken.'
    case 'closed':
      return `Registration closed ${formatDateTime(event.regClosesAt)}.`
  }
}

/** Badge shown on cards: the timing matters more once an event is not upcoming. */
export const eventStatus = (event: EventCard): string =>
  event.timing === 'upcoming' ? event.registrationStatus : event.timing

export const registerPath = (eventId: string) => `/student/register/${encodeURIComponent(eventId)}`
