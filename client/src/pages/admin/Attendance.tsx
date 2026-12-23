import { useMemo, useState } from 'react'
import { Button, EmptyState, ErrorState, Field, Input, Select, Skeleton, useToast } from '../../components/ui'
import { formatDateTime } from '../../services/format'
import { useQuery } from '../../services/useQuery'
import type { StaffEvent } from '../../types/api'
import { LeaveDialog } from '../student/LeaveDialog'
import { getAll, useUnsavedChanges } from '../student/lib'
import { ConfirmDialog } from './shared/ConfirmDialog'
import { EventScope } from './shared/EventScope'
import styles from './shared/shared.module.scss'
import type { RosterRow } from './types'
import { useAttendance } from './useAttendance'

const HOUR = 60 * 60 * 1000
const SHOWN = 200

export default function Attendance() {
  return (
    <EventScope title="Attendance" body="Mark who came. Marks save as you go." action="attendance">
      {(event) => <Marking event={event} />}
    </EventScope>
  )
}

function Marking({ event }: { event: StaffEvent }) {
  const toast = useToast()
  const list = useQuery(`admin/attendance/${event.id}`, () => getAll<RosterRow>(`/admin/events/${event.id}/registrations`, { status: 'confirmed' }))
  const { marks, mark, state, problem, waiting, retry } = useAttendance(event.id, (message) => toast(message, 'error'))
  const [search, setSearch] = useState('')
  const [show, setShow] = useState('all')
  const [confirming, setConfirming] = useState(false)
  const [limit, setLimit] = useState(SHOWN)
  const [openedAt] = useState(() => Date.now())
  const blocker = useUnsavedChanges(state === 'failed')

  const people = useMemo(() => {
    const words = search.trim().toLowerCase().split(/\s+/)
    return (list.data ?? [])
      .map((row) => ({ ...row, mark: marks[row.code] ?? row.attendance }))
      .filter((row) => {
        const text = [row.student.fullName, row.student.registerNumber, row.student.email, row.code, row.team?.name].join(' ').toLowerCase()
        return words.every((word) => text.includes(word)) && (show === 'all' || (show === 'unmarked' ? !row.mark : row.mark === show))
      })
      .sort((a, b) => (a.student.fullName ?? '').localeCompare(b.student.fullName ?? ''))
  }, [list.data, marks, search, show])

  if (event.publicationStatus !== 'published' || event.timing === 'cancelled') {
    return <EmptyState title="Attendance is not available" body="Only published events that were not cancelled can have attendance." />
  }
  if (list.error) return <ErrorState error={list.error} onRetry={list.reload} />
  if (!list.data) return <Skeleton height={360} />
  if (list.data.length === 0) return <EmptyState title="Nobody has registered" body={`${event.title} has no confirmed registrations to mark.`} />

  const all = list.data.map((row) => marks[row.code] ?? row.attendance)
  const present = all.filter((value) => value === 'present').length
  const absent = all.filter((value) => value === 'absent').length
  const early = openedAt < event.startsAt - HOUR
  const notPresent = people.filter((row) => row.mark !== 'present')

  return (
    <section className={styles.stack} aria-labelledby="marking">
      <div className={styles.pageHead}>
        <div>
          <h2 id="marking">{event.title}</h2>
          <p>{present} present, {absent} absent, {all.length - present - absent} not marked</p>
        </div>
        <div className={styles.saveState} data-state={state} role="status">
          {state === 'saving' ? `Saving ${waiting} ${waiting === 1 ? 'mark' : 'marks'}…`
            : state === 'failed' ? <><span>{waiting} {waiting === 1 ? 'mark is' : 'marks are'} not saved. {problem}</span><Button size="sm" onClick={retry}>Save again</Button></>
              : 'All marks saved'}
        </div>
      </div>
      {early && <p className={styles.notice}>Attendance opens one hour before the event, at {formatDateTime(event.startsAt - HOUR)}. Reload this page then.</p>}
      <div className={styles.filters}>
        <Field label="Find a student" hint="Name, register number, email or code">
          <Input type="search" value={search} onChange={(change) => { setSearch(change.target.value); setLimit(SHOWN) }} />
        </Field>
        <Field label="Show">
          <Select value={show} onChange={(change) => { setShow(change.target.value); setLimit(SHOWN) }}>
            <option value="all">Everyone</option>
            <option value="unmarked">Not marked</option>
            <option value="present">Present</option>
            <option value="absent">Absent</option>
          </Select>
        </Field>
        <Button variant="secondary" disabled={early || notPresent.length === 0} onClick={() => setConfirming(true)}>Mark all present</Button>
      </div>
      {people.length === 0
        ? <EmptyState title="No students match" action={<Button variant="secondary" onClick={() => { setSearch(''); setShow('all') }}>Clear filters</Button>} />
        : (
          <ul className={styles.attendance}>
            {people.slice(0, limit).map((row) => (
              <li key={row.id}>
                <div>
                  <strong>{row.student.fullName ?? row.code}</strong>
                  <span className={styles.muted}>{[row.student.registerNumber, row.student.department, row.code, row.team?.name].filter(Boolean).join(' · ')}</span>
                </div>
                <div className={styles.toggle} role="group" aria-label={`Attendance for ${row.student.fullName ?? row.code}`}>
                  <button type="button" aria-pressed={row.mark === 'present'} disabled={early} data-mark="present" onClick={() => mark([row.code], 'present')}>Present</button>
                  <button type="button" aria-pressed={row.mark === 'absent'} disabled={early} data-mark="absent" onClick={() => mark([row.code], 'absent')}>Absent</button>
                </div>
              </li>
            ))}
          </ul>
        )}
      {people.length > limit && <div><Button variant="secondary" onClick={() => setLimit(limit + SHOWN)}>Show {Math.min(SHOWN, people.length - limit)} more</Button></div>}
      {confirming && (
        <ConfirmDialog
          title="Mark everyone in this list present?"
          confirmLabel={`Mark ${notPresent.length} present`}
          onConfirm={async () => mark(notPresent.map((row) => row.code), 'present')}
          onClose={() => setConfirming(false)}
        >
          <p>
            {notPresent.length} {notPresent.length === 1 ? 'student' : 'students'} at <strong>{event.title}</strong> will be marked present
            {notPresent.some((row) => row.mark === 'absent') && ', including those now marked absent'}.
          </p>
        </ConfirmDialog>
      )}
      <LeaveDialog blocker={blocker} what="attendance" />
    </section>
  )
}
