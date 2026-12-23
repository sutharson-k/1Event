import { Suspense } from 'react'
import { Link, Navigate, NavLink, Outlet, useLocation } from 'react-router'
import { loginPath } from '../auth/returnTo'
import { useSession } from '../auth/session'
import { Button, Skeleton } from '../components/ui'
import type { StudentContext } from '../pages/student/context'
import { api } from '../services/api'
import { useQuery } from '../services/useQuery'
import type { List, Notification } from '../types/api'
import styles from './StudentLayout.module.scss'

export default function StudentLayout() {
  const session = useSession()
  const location = useLocation()
  const signedIn = session.status === 'signed_in'
  const recent = useQuery(signedIn ? 'me/notifications/recent' : null, () => api.get<List<Notification>>('/me/notifications', { pageSize: 50 }))

  if (session.status === 'signed_out') {
    return <Navigate to={loginPath('student', location.pathname + location.search)} replace />
  }
  const unread = recent.data?.items.filter((item) => item.readAt === null).length ?? 0
  const context: StudentContext = { reloadUnread: recent.reload }

  return (
    <div className={styles.shell}>
      <a className={styles.skip} href="#content">Skip to content</a>
      <header className={styles.header}>
        <Link className={styles.brand} to="/">RMKCET Event Hub</Link>
        <nav className={styles.nav} aria-label="Student">
          <NavLink to="/student/dashboard">Dashboard</NavLink>
          <NavLink to="/events">Events</NavLink>
          <NavLink to="/student/certificates">Certificates</NavLink>
          <NavLink to="/student/notifications">
            Notifications
            {unread > 0 && <span className={styles.unread}>{unread}<span className="visually-hidden"> unread</span></span>}
          </NavLink>
          <NavLink to="/student/profile">Profile</NavLink>
        </nav>
        <Button variant="secondary" size="sm" onClick={session.signOut}>Sign out</Button>
      </header>
      <main id="content" className={styles.main} tabIndex={-1}>
        {signedIn ? <Suspense fallback={<Skeleton height={320} />}><Outlet context={context} /></Suspense> : <Skeleton height={320} />}
      </main>
    </div>
  )
}
