import { useRef, useState, type DragEvent } from 'react'
import { Link } from 'react-router'
import { Button, Card, EmptyState, ErrorState, Field, Input, Pagination, Skeleton, StatusBadge, useToast } from '../../components/ui'
import { api, mediaUrl } from '../../services/api'
import { formatDateTime } from '../../services/format'
import { useQuery } from '../../services/useQuery'
import type { List, StaffEvent, StaffMedia } from '../../types/api'
import { LeaveDialog } from '../student/LeaveDialog'
import { errorText, getAll, useUnsavedChanges } from '../student/lib'
import { useStaff } from './context'
import { ConfirmDialog } from './shared/ConfirmDialog'
import { EventScope } from './shared/EventScope'
import styles from './shared/shared.module.scss'
import { SortableList } from './shared/SortableList'
import { checkImage, IMAGE_TYPES, uploadImage } from './shared/upload'

export default function Galleries() {
  const staff = useStaff()
  return (
    <EventScope
      title="Past Event Galleries"
      body="Add photos from finished events. Photos are public only after they are approved."
      action="view"
      timing="completed"
      before={staff.role === 'coordinator' ? undefined : <Waiting />}
    >
      {(event) => <Gallery event={event} />}
    </EventScope>
  )
}

const nameOf = (item: StaffMedia) => item.altText || `photo ${item.displayOrder + 1}`

/** Every image waiting for approval, across the events this person manages. */
function Waiting() {
  const [page, setPage] = useState(1)
  const list = useQuery(`admin/media/pending?${page}`, () => api.get<List<StaffMedia>>('/admin/media', { status: 'pending', page, pageSize: 20 }))
  return (
    <section className={styles.stack} aria-labelledby="waiting">
      <h2 id="waiting">Waiting for approval</h2>
      {list.error ? <ErrorState error={list.error} onRetry={list.reload} />
        : !list.data ? <Skeleton height={200} />
          : list.data.items.length === 0 ? <EmptyState title="No images are waiting" body="Choose an event above to manage its photos." />
            : (
              <ul className={styles.mediaGrid}>
                {list.data.items.map((item) => (
                  <li key={item.id}>
                    <img src={mediaUrl(item.thumbUrl)} alt={item.altText ?? 'Photo without a description'} loading="lazy" />
                    <div className={styles.stackTight}>
                      <p>{item.kind === 'poster' ? 'Poster' : 'Gallery photo'}, added {formatDateTime(item.createdAt)}</p>
                      {!item.altText && <p className={styles.muted}>Needs a description before it can be approved.</p>}
                      <div className={styles.actions}>
                        <Review item={item} canReview onChanged={list.reload} />
                        <Link className={styles.jump} to={item.kind === 'poster' ? `/admin/events/${item.eventId}` : `/admin/galleries?event=${item.eventId}`}>Open event</Link>
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            )}
      {list.data && <Pagination page={page} pageSize={20} total={list.data.total} onChange={setPage} />}
    </section>
  )
}

function Review({ item, canReview, onChanged }: { item: StaffMedia; canReview: boolean; onChanged: () => void }) {
  const toast = useToast()
  const [asking, setAsking] = useState<'reject' | 'unpublish' | 'delete' | null>(null)
  const [busy, setBusy] = useState(false)
  const canDelete = canReview || item.approvalStatus === 'pending' || item.approvalStatus === 'rejected'

  async function approve() {
    setBusy(true)
    try {
      await api.post(`/admin/media/${item.id}/approve`)
      toast('Image approved.', 'success')
      onChanged()
    } catch (error) {
      toast(errorText(error), 'error')
    } finally {
      setBusy(false)
    }
  }
  const decide = (decision: 'reject' | 'unpublish') => async () => {
    await api.post(`/admin/media/${item.id}/${decision}`)
    toast(decision === 'reject' ? 'Image rejected.' : 'Image unpublished.', 'success')
    onChanged()
  }

  return (
    <>
      {canReview && item.approvalStatus !== 'approved' && <Button size="sm" loading={busy} disabled={!item.altText} onClick={approve}>Approve image</Button>}
      {canReview && item.approvalStatus === 'pending' && <Button size="sm" variant="secondary" onClick={() => setAsking('reject')}>Reject image</Button>}
      {canReview && item.approvalStatus === 'approved' && <Button size="sm" variant="secondary" onClick={() => setAsking('unpublish')}>Unpublish image</Button>}
      {canDelete && <Button size="sm" variant="ghost" onClick={() => setAsking('delete')}>Delete image</Button>}
      {asking === 'reject' && <ConfirmDialog title="Reject this image?" confirmLabel="Reject image" danger onConfirm={decide('reject')} onClose={() => setAsking(null)}><p>“{nameOf(item)}” will not be shown publicly.</p></ConfirmDialog>}
      {asking === 'unpublish' && <ConfirmDialog title="Unpublish this image?" confirmLabel="Unpublish image" danger onConfirm={decide('unpublish')} onClose={() => setAsking(null)}><p>“{nameOf(item)}” will be removed from the public site. You can approve it again later.</p></ConfirmDialog>}
      {asking === 'delete' && (
        <ConfirmDialog
          title="Delete this image?"
          confirmLabel="Delete image"
          keepLabel="Keep image"
          danger
          onClose={() => setAsking(null)}
          onConfirm={async () => {
            await api.delete(`/admin/media/${item.id}`)
            toast('Image deleted.', 'success')
            onChanged()
          }}
        >
          <p>“{nameOf(item)}” will be deleted for good, and removed from any slideshow. This cannot be undone.</p>
        </ConfirmDialog>
      )}
    </>
  )
}

function Gallery({ event }: { event: StaffEvent }) {
  const toast = useToast()
  const list = useQuery(`admin/media/${event.id}`, () => getAll<StaffMedia>('/admin/media', { eventId: event.id }))
  const [order, setOrder] = useState<string[] | null>(null)
  const [edited, setEdited] = useState<Record<string, boolean>>({})
  const [uploading, setUploading] = useState(false)
  const manager = event.allowed.includes('approve_media')
  const canUpload = event.allowed.includes('upload') && event.publicationStatus !== 'archived'
  const blocker = useUnsavedChanges(uploading || Object.values(edited).some(Boolean))

  if (list.error && !list.data) return <ErrorState error={list.error} onRetry={list.reload} />
  if (!list.data) return <Skeleton height={320} />

  const photos = list.data.filter((item) => item.kind === 'gallery')
  const shown = order ? [...photos].sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id)) : photos
  const undescribed = photos.filter((item) => !item.altText).length

  async function reorder(next: StaffMedia[]) {
    const ids = next.map((item) => item.id)
    setOrder(ids)
    try {
      await api.put(`/admin/events/${event.id}/media/order`, { ids })
    } catch (error) {
      setOrder(null)
      toast(errorText(error), 'error')
      list.reload()
    }
  }

  return (
    <section className={styles.stack} aria-labelledby="gallery">
      <h2 id="gallery">Photos from {event.title}</h2>
      {canUpload && <Uploader eventId={event.id} onUploaded={() => { setOrder(null); list.reload() }} onBusy={setUploading} />}
      {undescribed > 0 && <p className={styles.notice}>{undescribed} {undescribed === 1 ? 'photo needs' : 'photos need'} a description before approval.</p>}
      {photos.length === 0
        ? <EmptyState title="No photos yet" body={canUpload ? 'Add photos above. They wait for approval before anyone can see them.' : undefined} />
        : (
          <SortableList label="Photos" items={shown} itemKey={(item) => item.id} itemLabel={nameOf} disabled={!manager} onReorder={reorder}>
            {(item) => <Photo item={item} manager={manager} onChanged={list.reload} onEdited={(value) => setEdited((all) => (!!all[item.id] === value ? all : { ...all, [item.id]: value }))} />}
          </SortableList>
        )}
      <LeaveDialog blocker={blocker} what={uploading ? 'uploads in progress' : 'photo details'} />
    </section>
  )
}

function Photo({ item, manager, onChanged, onEdited }: { item: StaffMedia; manager: boolean; onChanged: () => void; onEdited: (edited: boolean) => void }) {
  const toast = useToast()
  const [alt, setAlt] = useState(item.altText ?? '')
  const [caption, setCaption] = useState(item.caption ?? '')
  const [error, setError] = useState<string>()
  const [busy, setBusy] = useState(false)
  const editable = manager || item.approvalStatus === 'pending' || item.approvalStatus === 'rejected'
  const differs = (nextAlt: string, nextCaption: string) => nextAlt !== (item.altText ?? '') || nextCaption !== (item.caption ?? '')
  const changed = differs(alt, caption)

  async function patch(body: Record<string, unknown>, done: string) {
    setBusy(true)
    try {
      await api.patch(`/admin/media/${item.id}`, body)
      toast(done, 'success')
      onChanged()
      return true
    } catch (problem) {
      toast(errorText(problem), 'error')
      return false
    } finally {
      setBusy(false)
    }
  }
  async function save() {
    if (!alt.trim()) return setError('Describe the photo for people who cannot see it.')
    const values = { altText: alt.trim(), caption: caption.trim() || null }
    if (await patch(values, 'Photo details saved.')) {
      setAlt(values.altText)
      setCaption(values.caption ?? '')
      onEdited(false)
    }
  }

  return (
    <div className={styles.photoRow}>
      <img src={mediaUrl(item.thumbUrl)} alt={item.altText ?? 'Photo without a description'} loading="lazy" />
      <div className={styles.stackTight}>
        <div className={styles.actions}>
          <StatusBadge status={item.approvalStatus} />
          {item.isCover && <strong>Cover photo</strong>}
        </div>
        {editable ? (
          <>
            <Field label="Description" hint="What the photo shows. Screen readers read this." error={error} required>
              <Input value={alt} maxLength={255} onChange={(event) => { setAlt(event.target.value); setError(undefined); onEdited(differs(event.target.value, caption)) }} />
            </Field>
            <Field label="Caption"><Input value={caption} maxLength={255} onChange={(event) => { setCaption(event.target.value); onEdited(differs(alt, event.target.value)) }} /></Field>
          </>
        ) : <p>{item.altText}{item.caption && <><br /><span className={styles.muted}>{item.caption}</span></>}</p>}
        <div className={styles.actions}>
          {editable && changed && <Button size="sm" loading={busy} onClick={save}>Save details</Button>}
          {editable && !item.isCover && <Button size="sm" variant="ghost" disabled={busy} onClick={() => patch({ isCover: true }, 'Cover photo set.')}>Use as cover</Button>}
          <Review item={item} canReview={manager} onChanged={onChanged} />
        </div>
      </div>
    </div>
  )
}

type Job = { id: number; file: File; percent: number; state: 'waiting' | 'sending' | 'done' | 'failed'; error?: string; retry: boolean }

function Uploader({ eventId, onUploaded, onBusy }: { eventId: string; onUploaded: () => void; onBusy: (busy: boolean) => void }) {
  const [jobs, setJobs] = useState<Job[]>([])
  const [over, setOver] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const nextId = useRef(0)
  const queue = useRef<Job[]>([])
  const running = useRef(false)
  const update = (id: number, patch: Partial<Job>) => setJobs((all) => all.map((job) => (job.id === id ? { ...job, ...patch } : job)))

  async function run() {
    if (running.current) return
    running.current = true
    onBusy(true)
    for (let job = queue.current.shift(); job; job = queue.current.shift()) {
      const { id, file } = job
      update(id, { state: 'sending', percent: 0, error: undefined })
      try {
        await uploadImage(eventId, 'gallery', file, (percent) => update(id, { percent }))
        update(id, { state: 'done', percent: 100 })
        onUploaded()
      } catch (error) {
        update(id, { state: 'failed', error: errorText(error) })
      }
    }
    running.current = false
    onBusy(false)
  }

  function add(files: File[]) {
    const added = files.map((file): Job => {
      const error = checkImage(file)
      return { id: nextId.current++, file, percent: 0, state: error ? 'failed' : 'waiting', error: error ?? undefined, retry: !error }
    })
    setJobs((all) => [...all.filter((job) => job.state !== 'done'), ...added])
    queue.current.push(...added.filter((job) => job.retry))
    void run()
  }

  function drop(event: DragEvent) {
    event.preventDefault()
    setOver(false)
    add([...event.dataTransfer.files])
  }

  return (
    <Card className={styles.stack}>
      <div
        className={styles.dropzone}
        data-over={over || undefined}
        onDragOver={(event) => { event.preventDefault(); setOver(true) }}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
      >
        <p><strong>Drop photos here</strong></p>
        <p className={styles.muted}>JPEG, PNG or WebP, up to 10 MB each.</p>
        <Button variant="secondary" onClick={() => input.current?.click()}>Choose photos</Button>
        <input
          ref={input}
          type="file"
          multiple
          hidden
          accept={IMAGE_TYPES}
          aria-label="Photos"
          onChange={(event) => { add([...(event.target.files ?? [])]); event.target.value = '' }}
        />
      </div>
      {jobs.length > 0 && (
        <ul className={styles.jobs} aria-label="Uploads">
          {jobs.map((job) => (
            <li key={job.id}>
              <span className={styles.jobName}>{job.file.name}</span>
              {job.state === 'sending' && <progress max={100} value={job.percent} aria-label={`Uploading ${job.file.name}`} />}
              <span role={job.state === 'failed' ? 'alert' : undefined} className={job.state === 'failed' ? styles.errorText : styles.muted}>
                {job.state === 'waiting' ? 'Waiting' : job.state === 'sending' ? (job.percent < 100 ? `${job.percent}%` : 'Processing') : job.state === 'done' ? 'Uploaded' : job.error}
              </span>
              {job.state === 'failed' && job.retry && (
                <Button size="sm" variant="secondary" aria-label={`Upload ${job.file.name} again`} onClick={() => { update(job.id, { state: 'waiting' }); queue.current.push(job); void run() }}>Upload again</Button>
              )}
              {job.state === 'failed' && <Button size="sm" variant="ghost" aria-label={`Dismiss ${job.file.name}`} onClick={() => setJobs((all) => all.filter((item) => item.id !== job.id))}>Dismiss</Button>}
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
