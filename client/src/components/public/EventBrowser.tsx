import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import { api } from '../../services/api'
import { useQuery } from '../../services/useQuery'
import type { Department, EventCard as Event, List } from '../../types/api'
import { Button, EmptyState, ErrorState, Field, Input, Pagination, Select } from '../ui'
import { EventCard, EventCardSkeleton } from './EventCard'
import styles from './EventBrowser.module.scss'

type Props = {
  timing: 'upcoming' | 'completed'
  pageSize?: number
  /** Fixes the department and hides its filter. */
  departmentId?: string
}

/** Event grid with filters kept in the address, so a filtered list can be shared. */
export function EventBrowser({ timing, pageSize = 12, departmentId }: Props) {
  const [params, setParams] = useSearchParams()
  const newestFirst = timing === 'completed'
  const filters = {
    q: params.get('q') ?? '',
    departmentId: departmentId ?? params.get('department') ?? '',
    category: params.get('category') ?? '',
    sort: params.get('sort') ?? (newestFirst ? '-startsAt' : 'startsAt'),
    page: Math.max(1, Number.parseInt(params.get('page') ?? '1', 10) || 1),
  }

  function change(name: string, value: string) {
    setParams((current) => {
      const next = new URLSearchParams(current)
      if (value) next.set(name, value)
      else next.delete(name)
      if (name !== 'page') next.delete('page')
      return next
    }, { replace: true, preventScrollReset: true })
  }

  const query = { timing, ...filters, pageSize }
  const events = useQuery(`events:${JSON.stringify(query)}`, () => api.get<List<Event>>('/events', query))
  const departments = useQuery(departmentId ? null : 'departments', () => api.get<List<Department>>('/departments', { pageSize: 100 }))
  // The API has no category list, so the choices come from the events themselves.
  const sample = useQuery(`categories:${timing}:${departmentId ?? ''}`, () =>
    api.get<List<Event>>('/events', { timing, departmentId, pageSize: 100 }))
  const categories = [...new Set([...(sample.data?.items.map((event) => event.category) ?? []), filters.category])].filter(Boolean).sort()

  const filtered = !!(filters.q || filters.category || (!departmentId && filters.departmentId))
  const clear = () => setParams({}, { replace: true, preventScrollReset: true })

  return (
    <div>
      <div className={styles.filters} role="search" aria-label="Filter events">
        <Field label="Search events"><SearchInput value={filters.q} onChange={(value) => change('q', value)} /></Field>
        {!departmentId && (
          <Field label="Department">
            <Select value={filters.departmentId} onChange={(event) => change('department', event.target.value)}>
              <option value="">All departments</option>
              {departments.data?.items.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
          </Field>
        )}
        <Field label="Category">
          <Select value={filters.category} onChange={(event) => change('category', event.target.value)}>
            <option value="">All categories</option>
            {categories.map((name) => <option key={name}>{name}</option>)}
          </Select>
        </Field>
        <Field label="Sort by date">
          <Select value={filters.sort} onChange={(event) => change('sort', event.target.value)}>
            <option value="startsAt">{newestFirst ? 'Oldest first' : 'Soonest first'}</option>
            <option value="-startsAt">{newestFirst ? 'Most recent first' : 'Latest first'}</option>
          </Select>
        </Field>
      </div>

      <p className="visually-hidden" role="status">
        {events.data && `${events.data.total} ${events.data.total === 1 ? 'event' : 'events'} found`}
      </p>
      {events.error ? (
        <ErrorState error={events.error} onRetry={events.reload} />
      ) : !events.data ? (
        <div className={styles.grid} aria-busy="true">
          {Array.from({ length: 3 }, (_, i) => <EventCardSkeleton key={i} />)}
        </div>
      ) : events.data.items.length === 0 ? (
        filtered ? (
          <EmptyState title="No events match these filters" body="Try a shorter search, or clear the filters to see every event." action={<Button variant="secondary" onClick={clear}>Clear filters</Button>} />
        ) : newestFirst ? (
          <EmptyState title="No past events yet" body="Events appear here once they have finished." />
        ) : (
          <EmptyState title="No upcoming events right now" body="New events appear here as soon as the college publishes them." />
        )
      ) : (
        <>
          <div className={styles.grid}>
            {events.data.items.map((event) => <EventCard key={event.id} event={event} />)}
          </div>
          <div className={styles.pages}>
            <Pagination page={filters.page} pageSize={pageSize} total={events.data.total} onChange={(page) => change('page', String(page))} />
          </div>
        </>
      )}
    </div>
  )
}

/** Waits for a pause in typing before changing the address and reloading. */
function SearchInput({ value, onChange, ...field }: { value: string; onChange: (value: string) => void }) {
  const [text, setText] = useState(value)
  const [seen, setSeen] = useState(value)
  if (value !== seen) {
    setSeen(value)
    setText(value)
  }
  useEffect(() => {
    if (text.trim() === value) return
    const timer = setTimeout(() => onChange(text.trim()), 300)
    return () => clearTimeout(timer)
  })
  return <Input {...field} type="search" value={text} maxLength={100} onChange={(event) => setText(event.target.value)} />
}
