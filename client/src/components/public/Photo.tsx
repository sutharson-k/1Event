import { useState } from 'react'
import { mediaUrl } from '../../services/api'
import type { Media } from '../../types/api'
import styles from './Photo.module.scss'

/** Shows the thumbnail at once and swaps in the full-size photo when it has loaded. */
export function Photo({ photo, alt }: { photo: Media; alt: string }) {
  const [loadedId, setLoadedId] = useState<string | null>(null)
  const ready = loadedId === photo.id
  return (
    <div className={styles.photo}>
      {!ready && <img src={mediaUrl(photo.thumbUrl)} alt="" />}
      <img key={photo.id} src={mediaUrl(photo.displayUrl)} alt={alt} data-ready={ready} onLoad={() => setLoadedId(photo.id)} />
    </div>
  )
}
