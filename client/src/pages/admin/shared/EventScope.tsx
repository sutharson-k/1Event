import { useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router'
import { ButtonLink, EmptyState, ErrorState, Field, Input, Select, Skeleton } from '../../../components/ui'
import { api } from '../../../services/api'
import { formatDate } from '../../../services/format'
import { useQuery } from '../../../services/useQuery'
import type { List, StaffEvent } from '../../../types/api'
import { useDebounced } from '../../student/lib'
import { PageHead } from './PageHead'
import styles from './shared.module.scss'

type Props = {
  title: string
  body: string
  /** The policy action this page needs. */
  action: string
  timing?: 'upcoming' | 'completed'
  /** Shown until an event is chosen. */
  before?: ReactNode
  children: (event: StaffEvent, reload: () => void) => ReactNode
}

/** A staff page about one event, chosen in the page and kept in the address as ?event=. */
export function EventScope({ title, body, action, timing, before, children }: Props) {
  const [params, setParams] = useSearchParams()
  const eventId = params.get('event') ?? ''
  const [search, setSearch] = useState('')
  const q = useDebounced(search.trim())
  const events = useQuery(`admin/events/choose?${timing}&${q}`, () =>
    api.get<List<StaffEvent>>('/admin/events', { timing, q, pageSize: 100, sort: timing === 'upcoming' ? 'startsAt' : '-startsAt' }))
  const chosen = useQuery(eventId ? `admin/events/${eventId}` : null, () => api.get<StaffEvent>(`/admin/events/${eventId}`))

  const options = events.data?.items ?? []
  const missing = chosen.data && !options.some((item) => item.id === eventId) ? chosen.data : null

  return (
    <div className={styles.page}>
      <PageHead title={title} body={body} />
      {events.error ? <ErrorState error={events.error} onRetry={events.reload} />
        : events.data?.total === 0 && !q && !eventId ? (
          <EmptyState title={timing === 'completed' ? 'No completed events yet' : 'No events yet'} body="Events you can manage appear here." action={<ButtonLink to="/admin/events">Go to Events</ButtonLink>} />
        ) : (
          <div className={styles.filters}>
            <Field label="Find an event">
              <Input type="search" value={search} onChange={(event) => setSearch(event.target.value)} />
            </Field>
            <Field label="Event" hint={events.data && events.data.total > options.length ? `Showing ${options.length} of ${events.data.total}. Search to narrow the list.` : undefined}>
              <Select value={eventId} onChange={(event) => setParams(event.target.value ? { event: event.target.value } : {})}>
                <option value="">{events.data ? (options.length ? 'Choose an event' : 'No matching events') : 'Loading events…'}</option>
                {missing && <option value={missing.id}>{missing.title} ({formatDate(missing.startsAt)})</option>}
                {options.map((item) => <option key={item.id} value={item.id}>{item.title} ({formatDate(item.startsAt)})</option>)}
              </Select>
            </Field>
          </div>
        )}
      {!eventId ? before
        : chosen.error ? <ErrorState error={chosen.error} onRetry={chosen.reload} />
          : !chosen.data ? <Skeleton height={280} />
            : !chosen.data.allowed.includes(action)
              ? <EmptyState title="You can't do this for this event" body={`Your role does not include this for ${chosen.data.title} in its current state.`} />
              : <div key={eventId} className={styles.page}>{children(chosen.data, chosen.reload)}</div>}
    </div>
  )
}
