import { useState } from 'react'
import { ErrorState, Pagination, Skeleton, Table } from '../../components/ui'
import { api } from '../../services/api'
import { formatDateTime } from '../../services/format'
import { useQuery } from '../../services/useQuery'
import type { List } from '../../types/api'
import { plain, ROLE_LABELS } from './context'
import { PageHead } from './shared/PageHead'
import styles from './shared/shared.module.scss'
import type { AuditEntry } from './types'

const show = (value: unknown) => (typeof value === 'object' ? JSON.stringify(value) : String(value))

export default function AuditLogs() {
  const [page, setPage] = useState(1)
  const list = useQuery(`admin/audit?${page}`, () => api.get<List<AuditEntry>>('/admin/audit', { page, pageSize: 50 }))
  return (
    <div className={styles.page}>
      <PageHead title="Audit Logs" body="Every change staff have made, newest first." />
      {list.error ? <ErrorState error={list.error} onRetry={list.reload} />
        : !list.data ? <Skeleton height={400} />
          : (
            <Table
              caption="Audit log"
              rows={list.data.items}
              rowKey={(row) => row.id}
              empty="Nothing has been recorded yet"
              columns={[
                { key: 'when', header: 'When', render: (row) => <span className={styles.nowrap}>{formatDateTime(row.createdAt)}</span> },
                { key: 'who', header: 'Who', render: (row) => <>{ROLE_LABELS[row.actorRole ?? ''] ?? row.actorRole}<br /><span className={styles.muted}>User {row.actorId}</span></> },
                { key: 'action', header: 'Action', render: (row) => plain(row.action) },
                { key: 'item', header: 'Item', render: (row) => [row.entityType && plain(row.entityType), row.entityId].filter(Boolean).join(' ') || '-' },
                { key: 'detail', header: 'Detail', render: (row) => <span className={styles.wrapAnywhere}>{Object.entries(row.detail).map(([key, value]) => `${key}: ${show(value)}`).join('; ') || '-'}</span> },
              ]}
            />
          )}
      {list.data && <Pagination page={page} pageSize={50} total={list.data.total} onChange={setPage} />}
    </div>
  )
}
