import type { CSSProperties } from 'react'
import { mediaUrl } from '../../services/api'
import type { EventCard } from '../../types/api'
import styles from './Poster.module.scss'

type Props = { event: EventCard; size?: 'thumb' | 'display'; eager?: boolean; className?: string; style?: CSSProperties }

/** The whole poster on a blurred, darkened copy of itself, so its text is never cropped. */
export function Poster({ event, size = 'thumb', eager, className }: Props) {
  const { poster, department } = event
  if (!poster) {
    return (
      <div className={`${styles.frame} ${styles.missing} ${className ?? ''}`}>
        <span aria-hidden="true">{department.code}</span>
      </div>
    )
  }
  return (
    <div className={`${styles.frame} ${className ?? ''}`}>
      <img className={styles.blur} src={mediaUrl(poster.thumbUrl)} alt="" loading={eager ? 'eager' : 'lazy'} />
      <img
        className={styles.poster}
        src={mediaUrl(size === 'thumb' ? poster.thumbUrl : poster.displayUrl)}
        alt={poster.altText ?? `Poster for ${event.title}`}
        width={poster.width}
        height={poster.height}
        loading={eager ? 'eager' : 'lazy'}
        fetchPriority={eager ? 'high' : 'auto'}
      />
    </div>
  )
}
