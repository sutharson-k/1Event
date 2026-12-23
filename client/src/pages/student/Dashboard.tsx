import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { useSession } from '../../auth/session'
import { Button, ButtonLink, Card, Dialog, EmptyState, ErrorState, Pagination, Skeleton, StatusBadge, Tabs, useToast } from '../../components/ui'
import { api, mediaUrl } from '../../services/api'
import { formatRange } from '../../services/format'
import { useQuery } from '../../services/useQuery'
import type { List, Registration } from '../../types/api'
import { download, errorText } from './lib'
import { isComplete, loadProfile } from './profileData'
import styles from './student.module.scss'

const TABS = [
  { id: 'upcoming', label: 'Upcoming', empty: 'No upcoming registrations' },
  { id: 'ongoing', label: 'Ongoing', empty: 'None of your events are on right now' },
  { id: 'completed', label: 'Completed', empty: 'No completed events yet' },
  { id: 'cancelled', label: 'Cancelled', empty: 'No cancelled registrations' },
]
const PAGE_SIZE = 12

export default function Dashboard() {
  const { email } = useSession()
  const toast = useToast()
  const [params, setParams] = useSearchParams()
  const tab = TABS.find((item) => item.id === params.get('tab')) ?? TABS[0]
  const page = Math.max(1, Number(params.get('page')) || 1)
  const [cancelling, setCancelling] = useState<Registration | null>(null)
  const [busy, setBusy] = useState(false)
  const profile = useQuery('me/profile', loadProfile)
  const list = useQuery(`me/registrations?${tab.id}&${page}`, () =>
    api.get<List<Registration>>('/me/registrations', { tab: tab.id, page, pageSize: PAGE_SIZE }))

  async function cancel() {
    if (!cancelling) return
    setBusy(true)
    try {
      await api.post(`/me/registrations/${cancelling.id}/cancel`)
      toast(`Registration for ${cancelling.event.title} cancelled.`, 'success')
      setCancelling(null)
      list.reload()
    } catch (error) {
      toast(errorText(error), 'error')
    } finally {
      setBusy(false)
    }
  }

  async function saveCalendar(item: Registration) {
    try {
      await download(`/me/registrations/${item.id}/calendar.ics`, `${item.code}.ics`)
    } catch (error) {
      toast(errorText(error), 'error')
    }
  }

  return (
    <div className={styles.page}>
      <header className={styles.head}>
        <h1>{profile.data?.fullName ? `Hello, ${profile.data.fullName}` : 'Your events'}</h1>
        <p>{email} <span className={styles.verified}>Verified college email</span></p>
      </header>

      {profile.error && <ErrorState error={profile.error} onRetry={profile.reload} />}
      {profile.data !== undefined && (
        <Card className={styles.profileCard}>
          {isComplete(profile.data) ? (
            <dl className={styles.facts}>
              <div><dt>Register number</dt><dd>{profile.data.registerNumber}</dd></div>
              <div><dt>Year</dt><dd>{profile.data.studyYear}</dd></div>
              <div><dt>Section</dt><dd>{profile.data.section}</dd></div>
            </dl>
          ) : <p>Complete your profile before you register for an event.</p>}
          <ButtonLink variant="secondary" size="sm" to="/student/profile">{isComplete(profile.data) ? 'Edit profile' : 'Complete profile'}</ButtonLink>
        </Card>
      )}

      <section className={styles.stack} aria-labelledby="registrations">
        <h2 id="registrations">Registrations</h2>
        <Tabs label="Registrations" value={tab.id} onChange={(id) => setParams({ tab: id }, { replace: true })}
          tabs={TABS.map(({ id, label }) => ({ id, label, count: id === tab.id ? list.data?.total : undefined }))} />
        {list.error ? <ErrorState error={list.error} onRetry={list.reload} />
          : !list.data ? <div className={styles.stack}><Skeleton height={170} /><Skeleton height={170} /></div>
            : list.data.items.length === 0
              ? <EmptyState title={tab.empty} action={<ButtonLink to="/events">Browse events</ButtonLink>} />
              : (
                <ul className={styles.cards}>
                  {list.data.items.map((item) => (
                    <li key={item.id} className={styles.ticket}>
                      <div className={styles.ticketPoster}>
                        {item.event.poster
                          ? <img src={mediaUrl(item.event.poster.thumbUrl)} alt={item.event.poster.altText ?? ''} loading="lazy" />
                          : <span aria-hidden="true">{item.event.department.code}</span>}
                      </div>
                      <div className={styles.ticketBody}>
                        <div className={styles.badges}>
                          <StatusBadge status={item.status} />
                          {item.event.timing === 'cancelled' && item.status !== 'cancelled' && <span className={styles.warn}>Event cancelled</span>}
                          {item.attendance && <span className={styles.badges}><span className={styles.muted}>Attendance</span><StatusBadge status={item.attendance} /></span>}
                        </div>
                        <h3><Link to={`/events/${item.event.id}`}>{item.event.title}</Link></h3>
                        <dl className={styles.facts}>
                          <div><dt>Department</dt><dd>{item.event.department.name}</dd></div>
                          <div><dt>When</dt><dd>{formatRange(item.event.startsAt, item.event.endsAt)}</dd></div>
                          <div><dt>Venue</dt><dd>{item.event.venue ?? 'To be announced'}</dd></div>
                          <div><dt>Registration code</dt><dd className={styles.code}>{item.code}</dd></div>
                          {item.team && <div><dt>Team {item.team.name}</dt><dd>{item.team.members.map((member) => member.email).join(', ')}</dd></div>}
                        </dl>
                        <div className={styles.actions}>
                          {item.meetingLink && item.status === 'confirmed' && /^https?:/i.test(item.meetingLink) && <a href={item.meetingLink} target="_blank" rel="noreferrer">Join online</a>}
                          {item.status === 'confirmed' && item.event.timing === 'upcoming' && <Button variant="secondary" size="sm" onClick={() => saveCalendar(item)}>Add to calendar</Button>}
                          {item.certificateCode && <ButtonLink variant="secondary" size="sm" to="/student/certificates">View certificate</ButtonLink>}
                          {item.canCancel && <Button variant="ghost" size="sm" onClick={() => setCancelling(item)}>Cancel registration</Button>}
                        </div>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
        {list.data && <Pagination page={page} pageSize={PAGE_SIZE} total={list.data.total} onChange={(next) => setParams({ tab: tab.id, page: String(next) })} />}
      </section>

      <Dialog
        open={cancelling !== null}
        title="Cancel this registration?"
        onClose={() => setCancelling(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setCancelling(null)}>Keep registration</Button>
            <Button variant="danger" loading={busy} onClick={cancel}>Cancel registration</Button>
          </>
        }
      >
        <p>
          You will lose your place at <strong>{cancelling?.event.title}</strong>, and it may go to someone else.
          {cancelling?.team && ` This cancels the whole team, ${cancelling.team.name}.`}
        </p>
      </Dialog>
    </div>
  )
}
