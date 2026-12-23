import { useState } from 'react'
import { EmptyState, ErrorState, Pagination, Skeleton, Table } from '../../components/ui'
import { api } from '../../services/api'
import { formatDateTime } from '../../services/format'
import { useQuery } from '../../services/useQuery'
import type { List, Notification } from '../../types/api'
import { Link } from 'react-router'
import { PageHead } from './shared/PageHead'
import styles from './shared/shared.module.scss'

export default function Notifications() {
  const [page, setPage] = useState(1)
  const list = useQuery(`admin/notifications?${page}`, () => api.get<List<Notification>>('/admin/notifications', { page, pageSize: 20 }))
  return (
    <div className={styles.page}>
      <PageHead title="Notifications" body="Messages sent to you about your events." />
      {list.error ? <ErrorState error={list.error} onRetry={list.reload} />
        : !list.data ? <Skeleton height={280} />
          : (
            <Table
              caption="Notifications"
              rows={list.data.items}
              rowKey={(row) => row.id}
              empty={<EmptyState title="No notifications yet" />}
              columns={[
                { key: 'message', header: 'Message', render: (row) => <><strong>{row.title}</strong><br />{row.body}</> },
                { key: 'when', header: 'Received', render: (row) => formatDateTime(row.createdAt) },
                { key: 'event', header: 'Event', render: (row) => (row.eventId ? <Link className={styles.rowLink} to={`/admin/events/${row.eventId}`}>Open event</Link> : '-') },
              ]}
            />
          )}
      {list.data && <Pagination page={page} pageSize={20} total={list.data.total} onChange={setPage} />}
    </div>
  )
}
