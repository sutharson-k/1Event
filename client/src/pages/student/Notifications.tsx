import { useState } from 'react'
import { useOutletContext } from 'react-router'
import { Button, ButtonLink, EmptyState, ErrorState, Pagination, Skeleton, useToast } from '../../components/ui'
import { api } from '../../services/api'
import { formatDateTime } from '../../services/format'
import { useQuery } from '../../services/useQuery'
import type { List, Notification } from '../../types/api'
import { errorText } from './lib'
import type { StudentContext } from './context'
import styles from './student.module.scss'

export default function Notifications() {
  const toast = useToast()
  const { reloadUnread } = useOutletContext<StudentContext>()
  const [page, setPage] = useState(1)
  const [readNow, setReadNow] = useState<string[]>([])
  const [busy, setBusy] = useState<string | null>(null)
  const list = useQuery(`me/notifications?${page}`, () => api.get<List<Notification>>('/me/notifications', { page, pageSize: 20 }))

  async function markRead(id: string) {
    setBusy(id)
    try {
      await api.post(`/me/notifications/${id}/read`)
      setReadNow((ids) => [...ids, id])
      reloadUnread()
    } catch (error) {
      toast(errorText(error), 'error')
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className={styles.narrow}>
      <header className={styles.head}><h1>Notifications</h1></header>
      {list.error ? <ErrorState error={list.error} onRetry={list.reload} />
        : !list.data ? <Skeleton height={280} />
          : list.data.items.length === 0 ? <EmptyState title="No notifications yet" body="Registration confirmations, reminders and event changes appear here." />
            : (
              <ul className={styles.notices}>
                {list.data.items.map((item) => {
                  const unread = item.readAt === null && !readNow.includes(item.id)
                  return (
                    <li key={item.id} data-unread={unread || undefined}>
                      <div>
                        <h2>{unread && <span className={styles.newTag}>New</span>}{item.title}</h2>
                        {item.body && <p>{item.body}</p>}
                        <p className={styles.muted}>{formatDateTime(item.createdAt)}</p>
                      </div>
                      <div className={styles.actions}>
                        {item.eventId && <ButtonLink variant="secondary" size="sm" to={`/events/${item.eventId}`}>View event</ButtonLink>}
                        {unread && <Button variant="ghost" size="sm" loading={busy === item.id} onClick={() => markRead(item.id)}>Mark as read</Button>}
                      </div>
                    </li>
                  )
                })}
              </ul>
            )}
      {list.data && <Pagination page={page} pageSize={20} total={list.data.total} onChange={setPage} />}
    </div>
  )
}
