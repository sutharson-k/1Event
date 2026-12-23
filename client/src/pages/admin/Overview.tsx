import { Link } from 'react-router'
import { ButtonLink, EmptyState, ErrorState, Skeleton, StatusBadge, Table } from '../../components/ui'
import { api } from '../../services/api'
import { formatDateTime } from '../../services/format'
import { useQuery } from '../../services/useQuery'
import type { List, StaffEvent, StaffMedia } from '../../types/api'
import { useStaff } from './context'
import { PageHead } from './shared/PageHead'
import styles from './shared/shared.module.scss'
import { Stat } from './shared/Stat'
import type { ReportSummary } from './types'

export default function Overview() {
  const staff = useStaff()
  const manager = staff.role !== 'coordinator'
  const report = useQuery(manager ? 'admin/reports?' : null, () => api.get<ReportSummary>('/admin/reports/summary'))
  const media = useQuery(manager ? 'admin/media/pending/count' : null, () => api.get<List<StaffMedia>>('/admin/media', { status: 'pending', pageSize: 1 }))
  return (
    <div className={styles.page}>
      <PageHead title={`Welcome, ${staff.name}`} action={<ButtonLink to="/admin/events/new">Create event</ButtonLink>} />
      {report.error && <ErrorState error={report.error} onRetry={report.reload} />}
      {manager && !report.data && !report.error && <Skeleton height={110} />}
      {report.data && (
        <dl className={styles.stats}>
          <Stat label="Published and archived events" value={report.data.totals.events} />
          <Stat label="Registrations" value={report.data.totals.registrations} />
          <Stat label="Attended" value={report.data.totals.attended} />
        </dl>
      )}
      {media.data && media.data.total > 0 && (
        <div className={styles.notice}>
          <p><strong>{media.data.total}</strong> {media.data.total === 1 ? 'image is' : 'images are'} waiting for approval.</p>
          <ButtonLink size="sm" variant="secondary" to="/admin/galleries">Review images</ButtonLink>
        </div>
      )}
      <EventList
        title={manager ? 'Events waiting for approval' : 'Your events sent back for changes'}
        params={{ status: manager ? 'pending_approval' : 'rejected' }}
        empty={manager ? 'No events are waiting' : 'Nothing was sent back'}
      />
      <EventList title="Upcoming and ongoing events" params={{ status: 'published', timing: 'upcoming' }} empty="No published events are coming up" />
    </div>
  )
}

function EventList({ title, params, empty }: { title: string; params: Record<string, string>; empty: string }) {
  const list = useQuery(`admin/overview?${JSON.stringify(params)}`, () => api.get<List<StaffEvent>>('/admin/events', { ...params, sort: 'startsAt', pageSize: 5 }))
  return (
    <section className={styles.stack}>
      <div className={styles.questionHead}>
        <h2>{title}</h2>
        {list.data && list.data.total > 5 && <Link className={styles.jump} to={`/admin/events?${new URLSearchParams(params)}`}>View all {list.data.total}</Link>}
      </div>
      {list.error ? <ErrorState error={list.error} onRetry={list.reload} />
        : !list.data ? <Skeleton height={140} />
          : (
            <Table
              caption={title}
              rows={list.data.items}
              rowKey={(row) => row.id}
              empty={<EmptyState title={empty} />}
              columns={[
                { key: 'title', header: 'Event', render: (row) => <Link className={styles.rowLink} to={`/admin/events/${row.id}`}>{row.title}</Link> },
                { key: 'department', header: 'Department', render: (row) => row.department.code || row.department.name },
                { key: 'starts', header: 'Starts', render: (row) => formatDateTime(row.startsAt) },
                { key: 'status', header: 'Status', render: (row) => <StatusBadge status={row.publicationStatus === 'published' ? row.timing : row.publicationStatus} /> },
                { key: 'registered', header: 'Registered', align: 'right', render: (row) => `${row.registeredCount} of ${row.capacity}` },
              ]}
            />
          )}
    </section>
  )
}
