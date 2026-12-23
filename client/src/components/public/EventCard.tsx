import { Link } from 'react-router'
import { dateParts, formatTime } from '../../services/format'
import { eventStatus } from '../../services/registration'
import type { EventCard as Event } from '../../types/api'
import { Skeleton, StatusBadge } from '../ui'
import { Poster } from './Poster'
import styles from './EventCard.module.scss'

export function EventCard({ event }: { event: Event }) {
  const { weekday, day, month } = dateParts(event.startsAt)
  const showSeats = event.timing === 'upcoming' && event.registrationStatus === 'open'
  return (
    <article className={styles.card}>
      <Poster event={event} />
      <div className={styles.body}>
        <time className={styles.date} dateTime={new Date(event.startsAt).toISOString()}>
          <strong>{day}</strong>
          <span>{month}</span>
          <span>{weekday}</span>
        </time>
        <div className={styles.text}>
          <h3><Link to={`/events/${event.id}`}>{event.title}</Link></h3>
          <p>{event.department.name}</p>
          <p>{formatTime(event.startsAt)}{event.venue && `, ${event.venue}`}</p>
        </div>
      </div>
      <div className={styles.foot}>
        <StatusBadge status={eventStatus(event)} />
        <span>{showSeats ? `${event.seatsLeft} of ${event.capacity} seats left` : event.category}</span>
      </div>
    </article>
  )
}

export function EventCardSkeleton() {
  return (
    <div className={styles.card} aria-hidden="true">
      <Skeleton height="auto" className={styles.posterSkeleton} />
      <div className={styles.body}>
        <Skeleton width={44} height={72} />
        <div className={styles.text}>
          <Skeleton height={22} />
          <Skeleton width="70%" />
          <Skeleton width="50%" />
        </div>
      </div>
      <div className={styles.foot}><Skeleton width={120} height={24} /></div>
    </div>
  )
}
