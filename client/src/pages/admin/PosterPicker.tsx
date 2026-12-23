import { useEffect, useState } from 'react'
import { Field, Input } from '../../components/ui'
import { checkImage, IMAGE_TYPES } from './shared/upload'
import styles from './shared/shared.module.scss'

/** Chooses a poster file and previews it. The parent uploads it. */
export function PosterPicker({ onChange, current }: { onChange: (file: File | null) => void; current?: { url: string; alt: string } | null }) {
  const [error, setError] = useState<string>()
  const [preview, setPreview] = useState<string | null>(null)
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview])
  const shown = preview ?? current?.url
  return (
    <div className={styles.posterPicker}>
      <div className={styles.posterFrame}>
        {shown ? <img src={shown} alt={preview ? 'Preview of the chosen poster' : current?.alt ?? ''} /> : <span>No poster yet</span>}
      </div>
      <Field label={current ? 'Replace poster' : 'Poster image'} hint="JPEG, PNG or WebP, up to 10 MB." error={error}>
        <Input
          type="file"
          accept={IMAGE_TYPES}
          onChange={(event) => {
            const chosen = event.target.files?.[0] ?? null
            const problem = chosen ? checkImage(chosen) : null
            setError(problem ?? undefined)
            const accepted = problem ? null : chosen
            setPreview(accepted && URL.createObjectURL(accepted))
            onChange(accepted)
          }}
        />
      </Field>
    </div>
  )
}
