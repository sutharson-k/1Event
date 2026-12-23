import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { Button, ButtonLink, Card, Checkbox, EmptyState, ErrorState, Field, Input, Skeleton, StatusBadge, useToast } from '../../components/ui'
import { api, mediaUrl } from '../../services/api'
import { formatRange } from '../../services/format'
import { useQuery } from '../../services/useQuery'
import type { Department, StaffEvent, StaffMedia } from '../../types/api'
import { errorText, getAll } from '../student/lib'
import { useStaff } from './context'
import { EventForm } from './EventForm'
import { Lifecycle } from './Lifecycle'
import { PosterPicker } from './PosterPicker'
import { PageHead } from './shared/PageHead'
import styles from './shared/shared.module.scss'
import { uploadImage } from './shared/upload'
import type { StaffRow } from './types'

export default function EditEvent() {
  const { eventId = '' } = useParams()
  return <Editor key={eventId} eventId={eventId} />
}

function Editor({ eventId }: { eventId: string }) {
  const staff = useStaff()
  const toast = useToast()
  const loaded = useQuery(`admin/events/${eventId}`, () => api.get<StaffEvent>(`/admin/events/${eventId}`))
  const departments = useQuery('departments/all', () => getAll<Department>('/departments'))
  const [changed, setChanged] = useState<StaffEvent | null>(null)
  const [dirty, setDirty] = useState(false)
  const event = changed ?? loaded.data

  if (loaded.error?.status === 404) return <EmptyState title="This event could not be found" body="It may have been removed, or you may not have access to it." action={<ButtonLink to="/admin/events">Go to Events</ButtonLink>} />
  if (loaded.error) return <ErrorState error={loaded.error} onRetry={loaded.reload} />
  if (departments.error) return <ErrorState error={departments.error} onRetry={departments.reload} />
  if (!event || !departments.data) return <Skeleton height={560} />

  const can = (action: string) => event.allowed.includes(action)
  const closed = event.publicationStatus === 'archived' || event.timing === 'cancelled'
  const editable = can('edit') && !closed
  const mine = departments.data.filter((item) => staff.role === 'super_admin' || staff.departmentIds.includes(item.id))
  const targets = mine.some((item) => item.id === event.department.id) ? mine : [event.department, ...mine]

  return (
    <div className={styles.page}>
      <PageHead
        title={event.title}
        body={formatRange(event.startsAt, event.endsAt)}
        action={
          <>
            <StatusBadge status={event.publicationStatus} />
            <StatusBadge status={event.timing} />
          </>
        }
      />
      {event.publicationStatus === 'rejected' && event.reviewNote && (
        <div className={styles.notice} data-tone="danger"><strong>Rejected</strong><p>{event.reviewNote}</p></div>
      )}
      <nav className={styles.actions} aria-label="This event">
        {can('registrations') && <Link className={styles.jump} to={`/admin/registrations?event=${event.id}`}>Registrations</Link>}
        <Link className={styles.jump} to={`/admin/forms?event=${event.id}`}>Form</Link>
        {can('attendance') && <Link className={styles.jump} to={`/admin/attendance?event=${event.id}`}>Attendance</Link>}
        <Link className={styles.jump} to={`/admin/galleries?event=${event.id}`}>Gallery</Link>
        {event.publicationStatus === 'published' && <Link className={styles.jump} to={`/events/${event.id}`}>Public page</Link>}
      </nav>
      <Lifecycle event={event} dirty={dirty} onChanged={setChanged} />
      {!editable && (
        <p className={styles.notice}>
          {closed ? 'Cancelled and archived events cannot be edited.' : 'You can view this event, but you cannot edit it in its current state.'}
        </p>
      )}
      {can('upload') && event.publicationStatus !== 'archived' && <Poster event={event} onEvent={setChanged} />}
      {can('assign') && <Coordinators key={event.department.id} event={event} onChanged={setChanged} />}
      <EventForm
        event={event}
        targets={targets}
        departments={departments.data}
        canFeature={can('publish')}
        readOnly={!editable}
        saveLabel="Save changes"
        onSave={(body) => api.patch<StaffEvent>(`/admin/events/${event.id}`, body)}
        onSaved={(saved) => {
          setChanged(saved)
          toast('Changes saved.', 'success')
        }}
        onDirtyChange={setDirty}
      />
    </div>
  )
}

function Poster({ event, onEvent }: { event: StaffEvent; onEvent: (event: StaffEvent) => void }) {
  const toast = useToast()
  const [file, setFile] = useState<File | null>(null)
  const [round, setRound] = useState(0)
  const [progress, setProgress] = useState<number | null>(null)
  const [alt, setAlt] = useState(event.poster?.altText ?? `Poster for ${event.title}`)
  const [saving, setSaving] = useState(false)

  const refresh = async () => onEvent(await api.get<StaffEvent>(`/admin/events/${event.id}`))

  async function upload() {
    if (!file) return
    setProgress(0)
    try {
      const media = await uploadImage(event.id, 'poster', file, setProgress)
      if (alt.trim() && alt.trim() !== media.altText) await api.patch(`/admin/media/${media.id}`, { altText: alt.trim() })
      setFile(null)
      setRound((count) => count + 1)
      await refresh()
      toast(media.approvalStatus === 'pending' ? 'Poster uploaded. It is shown publicly once it is approved.' : 'Poster updated.', 'success')
    } catch (error) {
      toast(errorText(error), 'error')
    } finally {
      setProgress(null)
    }
  }

  async function saveAlt() {
    if (!event.poster) return
    setSaving(true)
    try {
      await api.patch<StaffMedia>(`/admin/media/${event.poster.id}`, { altText: alt.trim() })
      await refresh()
      toast('Poster description saved.', 'success')
    } catch (error) {
      toast(errorText(error), 'error')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Card className={styles.stack}>
      <h2>Poster</h2>
      <PosterPicker key={round} onChange={setFile} current={event.poster && { url: mediaUrl(event.poster.thumbUrl), alt: event.poster.altText ?? '' }} />
      <Field label="Poster description" hint="Read aloud by screen readers. Include the key text on the poster.">
        <Input value={alt} maxLength={255} onChange={(change) => setAlt(change.target.value)} />
      </Field>
      <div className={styles.actions}>
        <Button disabled={!file} loading={progress !== null} onClick={upload}>{progress === null ? 'Upload poster' : `Uploading ${progress}%`}</Button>
        {event.poster && !file && alt.trim() !== (event.poster.altText ?? '') && <Button variant="secondary" loading={saving} disabled={!alt.trim()} onClick={saveAlt}>Save description</Button>}
      </div>
    </Card>
  )
}

function Coordinators({ event, onChanged }: { event: StaffEvent; onChanged: (event: StaffEvent) => void }) {
  const toast = useToast()
  const people = useQuery(`admin/staff/coordinators/${event.department.id}`, () =>
    getAll<StaffRow>('/admin/staff', { role: 'coordinator', departmentId: event.department.id }))
  const [chosen, setChosen] = useState(event.coordinatorIds)
  const [busy, setBusy] = useState(false)
  const active = people.data?.filter((person) => person.active) ?? []
  const same = chosen.length === event.coordinatorIds.length && chosen.every((id) => event.coordinatorIds.includes(id))

  async function save() {
    setBusy(true)
    try {
      const known = active.map((person) => person.userId)
      onChanged(await api.put<StaffEvent>(`/admin/events/${event.id}/coordinators`, { userIds: chosen.filter((id) => known.includes(id)) }))
      toast('Coordinators saved.', 'success')
    } catch (error) {
      toast(errorText(error), 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className={styles.stack}>
      <h2>Coordinators</h2>
      {people.error ? <ErrorState error={people.error} onRetry={people.reload} />
        : !people.data ? <Skeleton height={60} />
          : active.length === 0 ? <p className={styles.muted}>{event.department.name} has no active coordinators. <Link to="/admin/staff">Add one in Coordinators &amp; Staff</Link>.</p>
            : (
              <>
                <Field label={`Who runs this event (${event.department.name})`} group>
                  <div className={styles.checks}>
                    {active.map((person) => (
                      <Checkbox
                        key={person.id}
                        label={person.name ? `${person.name} (${person.email})` : person.email}
                        checked={chosen.includes(person.userId)}
                        onChange={(change) => setChosen((ids) => (change.target.checked ? [...ids, person.userId] : ids.filter((id) => id !== person.userId)))}
                      />
                    ))}
                  </div>
                </Field>
                <div><Button variant="secondary" disabled={same} loading={busy} onClick={save}>Save coordinators</Button></div>
              </>
            )}
    </Card>
  )
}
