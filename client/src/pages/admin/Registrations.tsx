import { useState } from 'react'
import { Button, Dialog, EmptyState, ErrorState, Field, Pagination, Select, Skeleton, StatusBadge, Table, useToast } from '../../components/ui'
import { api } from '../../services/api'
import { formatDateTime } from '../../services/format'
import { useQuery } from '../../services/useQuery'
import type { List, StaffEvent } from '../../types/api'
import { download, errorText } from '../student/lib'
import { EventScope } from './shared/EventScope'
import styles from './shared/shared.module.scss'
import type { FormDraft, RosterRow } from './types'

const PAGE_SIZE = 50

export default function Registrations() {
  return (
    <EventScope title="Registrations" body="See who registered and download the list." action="registrations">
      {(event) => <Roster event={event} />}
    </EventScope>
  )
}

function Roster({ event }: { event: StaffEvent }) {
  const toast = useToast()
  const [status, setStatus] = useState('')
  const [page, setPage] = useState(1)
  const [saving, setSaving] = useState(false)
  const [open, setOpen] = useState<RosterRow | null>(null)
  const list = useQuery(`admin/registrations/${event.id}?${status}&${page}`, () =>
    api.get<List<RosterRow>>(`/admin/events/${event.id}/registrations`, { status, page, pageSize: PAGE_SIZE }))

  async function saveCsv() {
    setSaving(true)
    try {
      await download(`/admin/events/${event.id}/registrations.csv`, `registrations-${event.id}.csv`)
    } catch (error) {
      toast(errorText(error), 'error')
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className={styles.stack} aria-labelledby="roster">
      <div className={styles.pageHead}>
        <div>
          <h2 id="roster">{event.title}</h2>
          <p>{event.registeredCount} of {event.capacity} seats taken</p>
        </div>
        <Button variant="secondary" loading={saving} onClick={saveCsv}>Download CSV</Button>
      </div>
      <div className={styles.filters}>
        <Field label="Status">
          <Select value={status} onChange={(change) => { setStatus(change.target.value); setPage(1) }}>
            <option value="">Confirmed and cancelled</option>
            <option value="confirmed">Confirmed</option>
            <option value="cancelled">Cancelled</option>
          </Select>
        </Field>
      </div>
      {list.error ? <ErrorState error={list.error} onRetry={list.reload} />
        : !list.data ? <Skeleton height={320} />
          : (
            <Table
              caption={`Registrations for ${event.title}`}
              rows={list.data.items}
              rowKey={(row) => row.id}
              empty={status
                ? <EmptyState title={`No ${status} registrations`} action={<Button variant="secondary" onClick={() => setStatus('')}>Show all</Button>} />
                : <EmptyState title="Nobody has registered yet" />}
              columns={[
                { key: 'name', header: 'Student', render: (row) => <><strong>{row.student.fullName ?? 'No profile'}</strong><br /><span className={styles.muted}>{row.student.email}</span></> },
                { key: 'number', header: 'Register no.', render: (row) => row.student.registerNumber ?? '-' },
                { key: 'class', header: 'Class', render: (row) => [row.student.department, row.student.studyYear && `Year ${row.student.studyYear}`, row.student.section].filter(Boolean).join(', ') || '-' },
                ...(event.participation === 'team' ? [{ key: 'team', header: 'Team', render: (row: RosterRow) => (row.team ? `${row.team.name}${row.team.isLeader ? ' (leader)' : ''}` : '-') }] : []),
                { key: 'code', header: 'Code', render: (row) => <span className={styles.nowrap}>{row.code}</span> },
                { key: 'when', header: 'Registered', render: (row) => (row.createdAt ? formatDateTime(row.createdAt) : '-') },
                { key: 'status', header: 'Status', render: (row) => <StatusBadge status={row.attendance ?? row.status} /> },
                { key: 'answers', header: 'Answers', render: (row) => (Object.keys(row.answers).length > 0 ? <Button variant="ghost" size="sm" aria-label={`View answers from ${row.student.fullName ?? row.code}`} onClick={() => setOpen(row)}>View answers</Button> : '-') },
              ]}
            />
          )}
      {list.data && <Pagination page={page} pageSize={PAGE_SIZE} total={list.data.total} onChange={setPage} />}
      {open && <Answers eventId={event.id} row={open} onClose={() => setOpen(null)} />}
    </section>
  )
}

function Answers({ eventId, row, onClose }: { eventId: string; row: RosterRow; onClose: () => void }) {
  const form = useQuery(`admin/form/${eventId}`, () => api.get<FormDraft>(`/admin/events/${eventId}/form`))
  const labels = new Map(form.data?.fields.map((field) => [field.key, field.label]))
  const show = (value: unknown) => (Array.isArray(value) ? value.join(', ') : value === true ? 'Yes' : value === false ? 'No' : String(value))
  return (
    <Dialog open title={`Answers from ${row.student.fullName ?? row.code}`} onClose={onClose}>
      {form.loading && !form.data ? <Skeleton height={120} /> : (
        <dl className={styles.answers}>
          {Object.entries(row.answers).map(([key, value]) => (
            <div key={key}><dt>{labels.get(key) ?? `${key} (no longer on the form)`}</dt><dd>{show(value)}</dd></div>
          ))}
        </dl>
      )}
    </Dialog>
  )
}
