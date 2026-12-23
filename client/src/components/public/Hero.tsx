import { useEffect } from 'react'
import { mediaUrl } from '../../services/api'
import { formatDateTime, formatRange } from '../../services/format'
import { eventStatus } from '../../services/registration'
import type { HeroSlide, Slideshow } from '../../types/api'
import { ButtonLink, EmptyState, IconButton, Skeleton, StatusBadge } from '../ui'
import { NextIcon, PauseIcon, PlayIcon, PreviousIcon } from '../ui/icons'
import { RegisterAction } from './RegisterAction'
import { useCarousel, useSwipe } from './useCarousel'
import styles from './Hero.module.scss'

/** Focal points are fractions from 0 to 1. */
const percent = (value: number) => `${value * 100}%`

/** The band behind the poster takes its colour from the poster itself. */
export function Hero({ show }: { show: Slideshow<HeroSlide> }) {
  const { slides } = show
  const carousel = useCarousel(slides.length, show)
  const swipe = useSwipe(carousel.next, carousel.previous)
  const { index, canAutoplay, paused, setPaused } = carousel
  const many = slides.length > 1
  const upcoming = many ? slides[(index + 1) % slides.length].poster : null
  const preload = upcoming && mediaUrl(upcoming.displayUrl)

  useEffect(() => {
    if (preload) new Image().src = preload
  }, [preload])

  if (slides.length === 0) {
    return (
      <section className={styles.band} data-theme="dark" aria-label="Featured events">
        <div className={styles.empty}>
          <h1>Find what is happening at RMKCET</h1>
          <EmptyState title="No featured events right now" body="Browse the full list to see what is coming up." action={<ButtonLink to="/events">Browse upcoming events</ButtonLink>} />
        </div>
      </section>
    )
  }

  const { event, poster, caption, focalX, focalY } = slides[index]
  return (
    <section className={styles.band} data-theme="dark" aria-roledescription={many ? 'carousel' : undefined} aria-label="Featured events" {...carousel.region}>
      <h1 className="visually-hidden">RMKCET Event Hub</h1>
      {poster && (
        <img key={`blur-${index}`} className={styles.backdrop} src={mediaUrl(poster.thumbUrl)} alt="" style={{ objectPosition: `${percent(focalX)} ${percent(focalY)}` }} />
      )}
      <div className={styles.layout} aria-live={carousel.playing ? 'off' : 'polite'}>
        <div className={styles.stage} {...(many ? swipe : {})}>
          {poster ? (
            <img
              key={index}
              className={styles.poster}
              src={mediaUrl(poster.displayUrl)}
              alt={poster.altText ?? `Poster for ${event.title}`}
              width={poster.width}
              height={poster.height}
              fetchPriority={index === 0 ? 'high' : 'auto'}
            />
          ) : (
            <div className={styles.noPoster} aria-hidden="true">{event.department.code}</div>
          )}
        </div>
        <div className={styles.panel} role={many ? 'group' : undefined} aria-roledescription={many ? 'slide' : undefined} aria-label={many ? `${index + 1} of ${slides.length}` : undefined}>
          <StatusBadge status={eventStatus(event)} />
          <h2>{event.title}</h2>
          {caption && <p>{caption}</p>}
          <dl>
            <div><dt>Department</dt><dd>{event.department.name}</dd></div>
            <div><dt>Date</dt><dd>{formatRange(event.startsAt, event.endsAt)}</dd></div>
            <div><dt>Venue</dt><dd>{event.venue ?? 'To be announced'}</dd></div>
            <div><dt>Register by</dt><dd>{formatDateTime(event.regClosesAt)}</dd></div>
          </dl>
          <div className={styles.actions}>
            <RegisterAction event={event} />
            <ButtonLink to={`/events/${event.id}`} variant="secondary">View Details</ButtonLink>
          </div>
        </div>
      </div>
      {many && (
        <div className={styles.controls}>
          <IconButton label="Previous event" onClick={carousel.previous}><PreviousIcon /></IconButton>
          <IconButton label="Next event" onClick={carousel.next}><NextIcon /></IconButton>
          {canAutoplay && (
            <IconButton label={paused ? 'Play slideshow' : 'Pause slideshow'} onClick={() => setPaused(!paused)}>
              {paused ? <PlayIcon /> : <PauseIcon />}
            </IconButton>
          )}
          <div className={styles.indicators}>
            {slides.map((slide, i) => (
              <button key={slide.event.id + i} type="button" aria-label={`Show event ${i + 1}: ${slide.event.title}`} aria-current={i === index || undefined} onClick={() => carousel.go(i)} />
            ))}
          </div>
        </div>
      )}
    </section>
  )
}

export function HeroSkeleton() {
  return (
    <section className={styles.band} data-theme="dark" aria-label="Loading featured events" aria-busy="true">
      <div className={styles.layout}>
        <div className={styles.stage}><Skeleton height="100%" /></div>
        <div className={styles.panel}>
          <Skeleton width={130} height={24} />
          <Skeleton height={36} />
          <Skeleton height={150} />
          <Skeleton width="60%" height={46} />
        </div>
      </div>
    </section>
  )
}
