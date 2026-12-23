import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { Button, Card, Checkbox, Dialog, EmptyState, ErrorState, Field, IconButton, Input, Select, Skeleton, Tabs, useToast } from '../../components/ui'
import { api, mediaUrl } from '../../services/api'
import { formatDate, fromInputValue, toInputValue } from '../../services/format'
import { useQuery } from '../../services/useQuery'
import type { StaffEvent, StaffMedia } from '../../types/api'
import { LeaveDialog } from '../student/LeaveDialog'
import { errorText, getAll, useUnsavedChanges } from '../student/lib'
import { Icon } from './shared/Icon'
import { PageHead } from './shared/PageHead'
import styles from './shared/shared.module.scss'
import { SortableList } from './shared/SortableList'
import type { Slide, SlideshowConfig } from './types'

type Name = 'hero' | 'past'
const TABS: { id: Name; label: string }[] = [
  { id: 'hero', label: 'Main posters' },
  { id: 'past', label: 'Past event photos' },
]
const slideKey = (slide: Slide) => `${slide.eventId}:${slide.mediaId ?? 0}`

export default function Slideshows() {
  const [params, setParams] = useSearchParams()
  const name: Name = params.get('show') === 'past' ? 'past' : 'hero'
  const config = useQuery(`admin/slideshows/${name}`, () => api.get<SlideshowConfig>(`/admin/slideshows/${name}`))
  const events = useQuery('admin/events/published', () => getAll<StaffEvent>('/admin/events', { status: 'published' }))
  const error = config.error ?? events.error
  return (
    <div className={styles.page}>
      <PageHead title="Poster & Slideshow Manager" body="Choose what the home page shows, and in what order." />
      <Tabs label="Slideshows" tabs={TABS} value={name} onChange={(id) => setParams({ show: id })} />
      {error ? <ErrorState error={error} onRetry={() => { config.reload(); events.reload() }} />
        : !config.data || !events.data ? <Skeleton height={420} />
          : <Manager key={name} name={name} initial={config.data} events={events.data} />}
    </div>
  )
}

function Manager({ name, initial, events }: { name: Name; initial: SlideshowConfig; events: StaffEvent[] }) {
  const toast = useToast()
  const [saved, setSaved] = useState(initial)
  const [draft, setDraft] = useState(initial)
  const [selected, setSelected] = useState(0)
  const [adding, setAdding] = useState(false)
  const [busy, setBusy] = useState(false)
  const [seconds, setSeconds] = useState(String(initial.intervalMs / 1000))
  const dirty = JSON.stringify(draft) !== JSON.stringify(saved)
  const blocker = useUnsavedChanges(dirty)
  const byId = new Map(events.map((event) => [event.id, event]))
  const title = (slide: Slide) => byId.get(slide.eventId)?.title ?? 'Unavailable event'

  const secondsError = Number(seconds) >= 3 && Number(seconds) <= 15 ? undefined : 'Enter 3 to 15 seconds.'
  const windowError = (slide: Slide) => (slide.visibleFrom && slide.visibleUntil && slide.visibleUntil <= slide.visibleFrom ? 'This must be after the first time.' : undefined)
  const invalid = !!secondsError || draft.items.some((slide) => windowError(slide))
  const setItems = (items: Slide[]) => setDraft((all) => ({ ...all, items }))
  const change = (index: number, patch: Partial<Slide>) => setItems(draft.items.map((slide, position) => (position === index ? { ...slide, ...patch } : slide)))

  async function save() {
    setBusy(true)
    try {
      const body = { ...draft, items: draft.items.map((slide) => ({ ...slide, caption: slide.caption?.trim() || null })) }
      const result = await api.put<SlideshowConfig>(`/admin/slideshows/${name}`, body)
      setSaved(result)
      setDraft(result)
      toast('Slideshow saved.', 'success')
    } catch (error) {
      toast(errorText(error), 'error')
    } finally {
      setBusy(false)
    }
  }

  const current = draft.items[Math.min(selected, draft.items.length - 1)]
  return (
    <div className={styles.builder}>
      <section className={styles.stack} aria-label="Slides">
        <Card className={styles.columns}>
          <Checkbox label="Play automatically" checked={draft.autoplay} onChange={(event) => setDraft((all) => ({ ...all, autoplay: event.target.checked }))} />
          <Field label="Seconds on each slide" error={secondsError}>
            <Input type="number" min={3} max={15} step={0.5} value={seconds} onChange={(event) => {
              setSeconds(event.target.value)
              const value = Number(event.target.value)
              if (value >= 3 && value <= 15) setDraft((all) => ({ ...all, intervalMs: Math.round(value * 1000) }))
            }} />
          </Field>
        </Card>
        {draft.items.length === 0 && (
          <EmptyState title="No slides chosen" body={name === 'hero' ? 'Until you add one, the home page shows upcoming events that are marked as featured.' : 'The home page shows no past event photos until you add some.'} />
        )}
        <SortableList label="Slides" items={draft.items} itemKey={slideKey} itemLabel={title} onReorder={(items) => { setItems(items); setSelected(0) }}>
          {(slide, index) => (
            <div className={styles.stackTight}>
              <div className={styles.questionHead}>
                <h3>{title(slide)}</h3>
                <IconButton label={`Remove ${title(slide)} from the slideshow`} onClick={() => setItems(draft.items.filter((_, position) => position !== index))}><Icon name="remove" /></IconButton>
              </div>
              {!byId.has(slide.eventId) && <p className={styles.errorText}>This event is no longer published, so the slide is hidden. Remove it, or publish the event again.</p>}
              {name === 'hero' && byId.get(slide.eventId)?.timing === 'completed' && <p className={styles.muted}>This event is over, so the slide is hidden.</p>}
              {name === 'hero' && (
                <Field label="Caption"><Input value={slide.caption ?? ''} maxLength={200} onChange={(event) => change(index, { caption: event.target.value })} /></Field>
              )}
              <div className={styles.columns}>
                <Field label="Show from" hint="India time. Empty means now.">
                  <Input type="datetime-local" value={toInputValue(slide.visibleFrom)} onChange={(event) => change(index, { visibleFrom: fromInputValue(event.target.value) })} />
                </Field>
                <Field label="Show until" hint="Empty means no end." error={windowError(slide)}>
                  <Input type="datetime-local" value={toInputValue(slide.visibleUntil)} onChange={(event) => change(index, { visibleUntil: fromInputValue(event.target.value) })} />
                </Field>
              </div>
              <div><Button variant="ghost" size="sm" aria-pressed={current === slide} onClick={() => setSelected(index)}>{current === slide ? 'Shown in preview' : 'Preview slide'}</Button></div>
            </div>
          )}
        </SortableList>
        <div><Button variant="secondary" disabled={draft.items.length >= 30} onClick={() => setAdding(true)}>Add slide</Button></div>
        <div className={styles.saveBar}>
          <Button loading={busy} disabled={!dirty || invalid} onClick={save}>Save slideshow</Button>
          <span role="status">{invalid ? 'Some values need attention' : dirty ? 'Changes not saved' : ''}</span>
        </div>
      </section>

      <aside className={styles.preview} aria-label="Preview">
        <h2>Preview</h2>
        {current
          ? <Preview name={name} slide={current} event={byId.get(current.eventId)} onFocal={(focalX, focalY) => change(draft.items.indexOf(current), { focalX, focalY })} />
          : <p className={styles.muted}>Add a slide to see it here.</p>}
      </aside>

      {adding && (
        <AddSlide
          name={name}
          events={events}
          taken={new Set(draft.items.map(slideKey))}
          onClose={() => setAdding(false)}
          onAdd={(slide) => {
            setItems([...draft.items, slide])
            setSelected(draft.items.length)
            setAdding(false)
          }}
        />
      )}
      <LeaveDialog blocker={blocker} what="this slideshow" />
    </div>
  )
}

const useApproved = (eventId: string | null) =>
  useQuery(eventId ? `admin/media/approved/${eventId}` : null, () => getAll<StaffMedia>('/admin/media', { eventId: eventId!, status: 'approved' }))

function Preview({ name, slide, event, onFocal }: { name: Name; slide: Slide; event?: StaffEvent; onFocal: (x: number, y: number) => void }) {
  const media = useApproved(slide.mediaId ? slide.eventId : null)
  const image = slide.mediaId ? media.data?.find((item) => item.id === slide.mediaId) : event?.poster
  if (media.loading && !media.data) return <Skeleton height={240} />
  if (media.error) return <ErrorState error={media.error} onRetry={media.reload} />
  if (!image) return <p className={styles.muted}>{slide.mediaId ? 'This image is no longer approved, so the slide is hidden.' : 'This event has no poster. The home page shows its department code instead.'}</p>
  const position = `${slide.focalX * 100}% ${slide.focalY * 100}%`
  const frame = (label: string, className: string) => (
    <figure className={styles.previewFigure}>
      <figcaption>{label}</figcaption>
      <div className={`${styles.previewStage} ${className}`}>
        <img className={styles.previewBackdrop} src={mediaUrl(image.thumbUrl)} alt="" style={{ objectPosition: position }} />
        <img className={styles.previewImage} src={mediaUrl(image.thumbUrl)} alt={image.altText ?? ''} />
        {name === 'hero' && <div className={styles.previewText}><strong>{event?.title}</strong>{slide.caption && <span>{slide.caption}</span>}</div>}
      </div>
    </figure>
  )
  return (
    <div className={styles.stackTight}>
      {frame('Desktop', styles.previewDesktop)}
      {frame('Mobile', styles.previewMobile)}
      {name === 'hero' && (
        <Field label="Focal point" hint="The whole poster is always shown. This picks the part that colours the background behind it." group>
          <button
            type="button"
            className={styles.focalPad}
            tabIndex={-1}
            aria-hidden="true"
            onClick={(click) => {
              const box = click.currentTarget.getBoundingClientRect()
              const round = (value: number) => Math.round(Math.min(1, Math.max(0, value)) * 100) / 100
              onFocal(round((click.clientX - box.left) / box.width), round((click.clientY - box.top) / box.height))
            }}
          >
            <img src={mediaUrl(image.thumbUrl)} alt="" />
            <span style={{ left: `${slide.focalX * 100}%`, top: `${slide.focalY * 100}%` }} />
          </button>
          <div className={styles.columns}>
            <label className={styles.range}>Left to right, {Math.round(slide.focalX * 100)}%
              <input type="range" min={0} max={100} value={Math.round(slide.focalX * 100)} onChange={(event) => onFocal(Number(event.target.value) / 100, slide.focalY)} />
            </label>
            <label className={styles.range}>Top to bottom, {Math.round(slide.focalY * 100)}%
              <input type="range" min={0} max={100} value={Math.round(slide.focalY * 100)} onChange={(event) => onFocal(slide.focalX, Number(event.target.value) / 100)} />
            </label>
          </div>
        </Field>
      )}
    </div>
  )
}

function AddSlide({ name, events, taken, onAdd, onClose }: { name: Name; events: StaffEvent[]; taken: Set<string>; onAdd: (slide: Slide) => void; onClose: () => void }) {
  const [eventId, setEventId] = useState('')
  const [mediaId, setMediaId] = useState('')
  const media = useApproved(eventId || null)
  const choices = events.filter((event) => (name === 'past' ? event.timing === 'completed' : event.timing === 'upcoming' || event.timing === 'ongoing'))
  const images = media.data?.filter((item) => name === 'hero' || item.kind === 'gallery') ?? []
  const duplicate = !!eventId && taken.has(`${eventId}:${mediaId || 0}`)
  return (
    <Dialog
      open
      title="Add slide"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Go back</Button>
          <Button
            disabled={!eventId || duplicate || (name === 'past' && !mediaId)}
            onClick={() => onAdd({ eventId, mediaId: mediaId || null, caption: null, focalX: 0.5, focalY: 0.5, visibleFrom: null, visibleUntil: null })}
          >
            Add slide
          </Button>
        </>
      }
    >
      {choices.length === 0 ? <p>{name === 'past' ? 'No published event has finished yet.' : 'No published event is upcoming or on now.'}</p> : (
        <div className={styles.stack}>
          <Field label="Event">
            <Select value={eventId} onChange={(event) => { setEventId(event.target.value); setMediaId('') }}>
              <option value="">Choose an event</option>
              {choices.map((event) => <option key={event.id} value={event.id}>{event.title} ({formatDate(event.startsAt)})</option>)}
            </Select>
          </Field>
          {eventId && (media.error ? <ErrorState error={media.error} onRetry={media.reload} />
            : !media.data ? <Skeleton height={120} />
              : (
                <Field label="Image" error={duplicate ? 'This slide is already in the slideshow.' : undefined} group>
                  {name === 'past' && images.length === 0 && <p className={styles.muted}>This event has no approved gallery photos. Approve some in Past Event Galleries first.</p>}
                  <div className={styles.imageChoices}>
                    {name === 'hero' && (
                      <label><input type="radio" name="slide-image" checked={mediaId === ''} onChange={() => setMediaId('')} /><span>Current event poster</span></label>
                    )}
                    {images.map((item) => (
                      <label key={item.id}>
                        <input type="radio" name="slide-image" checked={mediaId === item.id} onChange={() => setMediaId(item.id)} />
                        <img src={mediaUrl(item.thumbUrl)} alt={item.altText ?? 'Photo without a description'} />
                      </label>
                    ))}
                  </div>
                </Field>
              ))}
        </div>
      )}
    </Dialog>
  )
}
