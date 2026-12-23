import { useEffect, useRef } from 'react'
import type { Media } from '../../types/api'
import { IconButton } from '../ui'
import { CloseIcon, NextIcon, PreviousIcon } from '../ui/icons'
import { Photo } from './Photo'
import { photoAlt } from './photoAlt'
import { useSwipe } from './useCarousel'
import styles from './Lightbox.module.scss'

type Props = { photos: Media[]; titles: string[]; index: number; onIndex: (index: number) => void; onClose: () => void }

/** Full-screen gallery. Mount it to open it. */
export function Lightbox({ photos, titles, index, onIndex, onClose }: Props) {
  const ref = useRef<HTMLDialogElement>(null)
  const next = () => onIndex((index + 1) % photos.length)
  const previous = () => onIndex((index - 1 + photos.length) % photos.length)
  const swipe = useSwipe(next, previous)
  const photo = photos[index]
  const many = photos.length > 1

  useEffect(() => {
    const dialog = ref.current
    const opener = document.activeElement
    const { overflow } = document.body.style
    dialog?.showModal()
    document.body.style.overflow = 'hidden'
    return () => {
      dialog?.close()
      document.body.style.overflow = overflow
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus()
    }
  }, [])

  return (
    <dialog
      ref={ref}
      className={styles.lightbox}
      data-theme="dark"
      aria-label={`Photos from ${titles[index]}`}
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
      onKeyDown={(event) => {
        // Keep Tab inside; <dialog> alone lets it leave for the browser's own controls.
        if (event.key === 'Tab') {
          const buttons = [...event.currentTarget.querySelectorAll<HTMLElement>('button')]
          const edge = event.shiftKey ? buttons[0] : buttons.at(-1)
          if (document.activeElement === edge || !buttons.includes(document.activeElement as HTMLElement)) {
            event.preventDefault()
            ;(event.shiftKey ? buttons.at(-1) : buttons[0])?.focus()
          }
        }
        if (!many) return
        if (event.key === 'ArrowRight') next()
        if (event.key === 'ArrowLeft') previous()
      }}
    >
      <header>
        <p aria-live="polite"><strong>{titles[index]}</strong> <span>Photo {index + 1} of {photos.length}</span></p>
        <IconButton label="Close full screen" onClick={onClose}><CloseIcon /></IconButton>
      </header>
      <div className={styles.stage} {...(many ? swipe : {})}><Photo photo={photo} alt={photoAlt(photo, titles[index])} /></div>
      <footer>
        {many && <IconButton label="Previous photo" onClick={previous}><PreviousIcon /></IconButton>}
        <p>{photo.caption}</p>
        {many && <IconButton label="Next photo" onClick={next}><NextIcon /></IconButton>}
      </footer>
    </dialog>
  )
}
