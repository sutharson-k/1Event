import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { Lightbox } from '../../components/public/Lightbox'
import { Poster } from '../../components/public/Poster'
import { RegisterAction } from '../../components/public/RegisterAction'
import { photoAlt } from '../../components/public/photoAlt'
import { ButtonLink, Card, EmptyState, ErrorState, Skeleton, StatusBadge } from '../../components/ui'
import { api, mediaUrl } from '../../services/api'
import type { ApiError } from '../../services/api'
import { formatDateTime, formatRange } from '../../services/format'
import { eventStatus } from '../../services/registration'
import { useQuery } from '../../services/useQuery'
import type { Department, EventDetail, List, Media } from '../../types/api'
import styles from './public.module.scss'

const useEvent = (id: string) => useQuery(`event:${id}`, () => api.get<EventDetail>(`/events/${encodeURIComponent(id)}`))

function EventProblem({ error, onRetry }: { error: ApiError; onRetry: () => void }) {
  return (
    <div className={styles.page}>
      {error.status === 404 ? (
        <>
          <h1>Event not found</h1>
          <EmptyState title="This event is not available" body="It may not be published yet, or the link may be out of date." action={<ButtonLink to="/events">Browse upcoming events</ButtonLink>} />
        </>
      ) : (
        <ErrorState error={error} onRetry={onRetry} />
      )}
    </div>
  )
}

const joinWords = (words: string[]) => new Intl.ListFormat('en-IN').format(words)

function eligibilityText({ eligibility }: EventDetail, departments: Department[] | undefined): string {
  const { departmentIds, years } = eligibility
  const names = departmentIds.map((id) => departments?.find((item) => item.id === id)?.name ?? 'a listed department')
  const who = names.length ? `Students of ${joinWords([...new Set(names)])}` : 'Students of every department'
  return years.length ? `${who}, year ${joinWords(years.map(String))}` : `${who}, every year`
}

export function EventPage() {
  const { id = '' } = useParams()
  const event = useEvent(id)
  const limited = !!event.data?.eligibility.departmentIds.length
  const departments = useQuery(limited ? 'departments' : null, () => api.get<List<Department>>('/departments', { pageSize: 100 }))

  if (event.error) return <EventProblem error={event.error} onRetry={event.reload} />
  if (!event.data) {
    return (
      <div className={styles.page} aria-busy="true">
        <Skeleton height={48} width="70%" />
        <Skeleton height="min(52vw, 440px)" />
        <Skeleton height={160} />
      </div>
    )
  }

  const data = event.data
  const completed = data.timing === 'completed'
  const facts: [string, string | null][] = [
    ['Date and time', formatRange(data.startsAt, data.endsAt)],
    ['Venue', data.venue ?? 'To be announced'],
    ['Category', data.eventType ? `${data.category}, ${data.eventType}` : data.category],
    ['Registration opens', formatDateTime(data.regOpensAt)],
    ['Registration closes', formatDateTime(data.regClosesAt)],
    ['Cancel your place by', data.cancelUntil ? formatDateTime(data.cancelUntil) : null],
    ['Who can take part', eligibilityText(data, departments.data?.items)],
    ['Taking part', data.participation === 'team'
      ? data.teamMin === data.teamMax ? `In teams of ${data.teamMin}` : `In teams of ${data.teamMin} to ${data.teamMax}`
      : 'Individually'],
    ['Certificate', data.certificateEnabled ? 'Given to participants marked present' : 'Not offered'],
    ['Contact', data.contact],
  ]

  return (
    <div className={styles.page}>
      <title>{`${data.title} | RMKCET Event Hub`}</title>
      <div className={styles.title}>
        <div className={styles.badges}><StatusBadge status={eventStatus(data)} /></div>
        <h1>{data.title}</h1>
        <Link to={`/departments/${data.department.id}`}>{data.department.name}</Link>
      </div>
      <div className={styles.detail}>
        <Poster event={data} size="display" eager className={styles.poster} />
        <Card className={styles.aside}>
          {completed ? (
            <>
              <h2>This event has ended</h2>
              {data.hasGallery ? (
                <ButtonLink to={`/events/${data.id}/gallery`}>View Full Gallery</ButtonLink>
              ) : (
                <p className={styles.seats}>No photos have been published for it.</p>
              )}
            </>
          ) : (
            <>
              <h2>Registration</h2>
              {data.timing !== 'cancelled' && (
                <div className={styles.seats}>
                  <strong>{data.seatsLeft}</strong> of {data.capacity} seats left
                  <div className={styles.meter} aria-hidden="true"><span style={{ width: `${data.capacity ? (100 * (data.capacity - data.seatsLeft)) / data.capacity : 100}%` }} /></div>
                </div>
              )}
              {data.participation === 'team' && <p className={styles.seats}>One person registers the whole team. Each member uses one seat and needs a student profile here first.</p>}
              <div className={styles.actions}><RegisterAction event={data} /></div>
              {data.registrationStatus === 'open' && data.timing === 'upcoming' && <p className={styles.seats}>You need to sign in with your @rmkcet.ac.in email address.</p>}
              {data.hasGallery && <ButtonLink to={`/events/${data.id}/gallery`} variant="secondary">View Full Gallery</ButtonLink>}
            </>
          )}
        </Card>
        <div className={styles.main}>
          <section>
            <h2>About this event</h2>
            <p className={styles.prose}>{data.description}</p>
          </section>
          <section>
            <h2>Details</h2>
            <dl className={styles.facts}>
              {facts.map(([label, value]) => value && <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
            </dl>
          </section>
          {data.instructions && (
            <section>
              <h2>Instructions</h2>
              <p className={styles.prose}>{data.instructions}</p>
            </section>
          )}
        </div>
      </div>
    </div>
  )
}

export function EventGallery() {
  const { id = '' } = useParams()
  const event = useEvent(id)
  const photos = useQuery(`gallery:${id}`, () => api.get<List<Media>>(`/events/${encodeURIComponent(id)}/gallery`, { pageSize: 100 }))
  const [openAt, setOpenAt] = useState<number | null>(null)

  if (event.error) return <EventProblem error={event.error} onRetry={event.reload} />
  const title = event.data?.title
  const items = photos.data?.items
  return (
    <div className={styles.page}>
      <title>{`Photos${title ? ` from ${title}` : ''} | RMKCET Event Hub`}</title>
      <Link className={styles.back} to={`/events/${id}`}>Back to event details</Link>
      <h1>{title ? `Photos from ${title}` : <Skeleton width="60%" />}</h1>
      {photos.error ? (
        <ErrorState error={photos.error} onRetry={photos.reload} />
      ) : !items ? (
        <Skeleton height={420} />
      ) : items.length === 0 ? (
        <EmptyState title="No photos published yet" body="Photos appear here after the college approves them." action={<ButtonLink to="/past-events" variant="secondary">Browse past events</ButtonLink>} />
      ) : (
        <ul className={styles.gallery}>
          {items.map((photo, i) => {
            const ratio = photo.width > 0 && photo.height > 0 ? photo.width / photo.height : 1.5
            return (
              <li key={photo.id} style={{ flex: `${ratio * 10} 1 ${Math.round(ratio * 210)}px` }}>
                <button type="button" onClick={() => setOpenAt(i)} aria-label={`Open photo ${i + 1} of ${items.length}: ${photoAlt(photo, title ?? 'this event')}`}>
                  <img src={mediaUrl(photo.thumbUrl)} alt="" loading="lazy" />
                </button>
              </li>
            )
          })}
        </ul>
      )}
      {items && openAt !== null && (
        <Lightbox photos={items} titles={items.map(() => title ?? 'Event photos')} index={openAt} onIndex={setOpenAt} onClose={() => setOpenAt(null)} />
      )}
    </div>
  )
}
