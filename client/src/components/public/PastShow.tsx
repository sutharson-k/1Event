import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { mediaUrl } from '../../services/api'
import { formatDate } from '../../services/format'
import type { PastSlide, Slideshow } from '../../types/api'
import { ButtonLink, EmptyState, IconButton } from '../ui'
import { ExpandIcon, NextIcon, PauseIcon, PlayIcon, PreviousIcon } from '../ui/icons'
import { Lightbox } from './Lightbox'
import { Photo } from './Photo'
import { photoAlt } from './photoAlt'
import { useCarousel, useSwipe } from './useCarousel'
import styles from './PastShow.module.scss'

export function PastShow({ show }: { show: Slideshow<PastSlide> }) {
  const { slides } = show
  const [open, setOpen] = useState(false)
  const strip = useRef<HTMLDivElement>(null)
  const carousel = useCarousel(slides.length, { ...show, autoplay: show.autoplay && !open })
  const swipe = useSwipe(carousel.next, carousel.previous)
  const { index } = carousel
  const many = slides.length > 1

  // Scrolls only the strip, never the page.
  useEffect(() => {
    const list = strip.current
    const thumb = list?.children[index] as HTMLElement | undefined
    if (list && thumb) list.scrollTo({ left: thumb.offsetLeft - (list.clientWidth - thumb.clientWidth) / 2, behavior: 'smooth' })
  }, [index])

  if (slides.length === 0) {
    return <EmptyState title="No event photos yet" body="Photos appear here after the college approves them." action={<ButtonLink to="/past-events" variant="secondary">Browse past events</ButtonLink>} />
  }

  const { event, photo } = slides[index]
  return (
    <div
      className={styles.show}
      role="group"
      aria-roledescription={many ? 'carousel' : undefined}
      aria-label="Photos from past events"
      {...carousel.region}
      onKeyDown={(key) => {
        if (!many || open) return
        if (key.key === 'ArrowRight') carousel.next()
        else if (key.key === 'ArrowLeft') carousel.previous()
        else return
        key.preventDefault()
      }}
    >
      <div className={styles.stage} {...(many ? swipe : {})}>
        <Photo photo={photo} alt={photoAlt(photo, event.title)} />
      </div>
      <div className={styles.bar}>
        <div className={styles.about}>
          <h3><Link to={`/events/${event.id}`}>{event.title}</Link></h3>
          <p>{formatDate(event.startsAt)}, {event.department.name}</p>
        </div>
        <div className={styles.controls}>
          {many && (
            <>
              <span className={styles.count} aria-live={carousel.playing ? 'off' : 'polite'}>Photo {index + 1} of {slides.length}</span>
              <IconButton label="Previous photo" onClick={carousel.previous}><PreviousIcon /></IconButton>
              <IconButton label="Next photo" onClick={carousel.next}><NextIcon /></IconButton>
              {carousel.canAutoplay && (
                <IconButton label={carousel.paused ? 'Play slideshow' : 'Pause slideshow'} onClick={() => carousel.setPaused(!carousel.paused)}>
                  {carousel.paused ? <PlayIcon /> : <PauseIcon />}
                </IconButton>
              )}
            </>
          )}
          <IconButton label="Open full screen" onClick={() => setOpen(true)}><ExpandIcon /></IconButton>
          <ButtonLink to={`/events/${event.id}/gallery`} variant="secondary">View Full Gallery</ButtonLink>
        </div>
      </div>
      {many && (
        <div ref={strip} className={styles.strip}>
          {slides.map((slide, i) => (
            <button key={slide.photo.id} type="button" aria-label={`Show photo ${i + 1}, ${slide.event.title}`} aria-current={i === index || undefined} onClick={() => carousel.go(i)}>
              <img src={mediaUrl(slide.photo.thumbUrl)} alt="" loading="lazy" />
            </button>
          ))}
        </div>
      )}
      {open && (
        <Lightbox photos={slides.map((slide) => slide.photo)} titles={slides.map((slide) => slide.event.title)} index={index} onIndex={carousel.go} onClose={() => setOpen(false)} />
      )}
    </div>
  )
}
