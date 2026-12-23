import { Suspense, useEffect, useRef, useState } from 'react'
import { Link, Navigate, NavLink, Outlet, useLocation } from 'react-router'
import { loginPath } from '../auth/returnTo'
import { useSession } from '../auth/session'
import { Button, ButtonLink, EmptyState, ErrorState, IconButton, Skeleton } from '../components/ui'
import { NAV, ROLE_LABELS } from '../pages/admin/context'
import { Icon } from '../pages/admin/shared/Icon'
import { api } from '../services/api'
import { useQuery } from '../services/useQuery'
import type { StaffMe } from '../types/api'
import styles from './AdminLayout.module.scss'

const COLLAPSED_KEY = 'eventhub.admin-sidebar'

export default function AdminLayout() {
  const session = useSession()
  const location = useLocation()
  const me = useQuery(session.status === 'signed_in' ? `admin/me/${session.email}` : null, () => api.get<StaffMe>('/admin/me'))
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem(COLLAPSED_KEY) === 'collapsed')
  const drawer = useRef<HTMLDialogElement>(null)

  useEffect(() => drawer.current?.close(), [location.pathname])

  if (session.status === 'signed_out') {
    return <Navigate to={loginPath('admin', location.pathname + location.search)} replace />
  }
  if (me.error?.status === 403) {
    return (
      <main className={styles.alone}>
        <EmptyState
          title="You don't have staff access"
          body={`${session.email} is not set up as event staff. Ask a department admin or super admin to add you.`}
          action={
            <div className={styles.row}>
              <ButtonLink to="/">Go to the event site</ButtonLink>
              <Button variant="secondary" onClick={session.signOut}>Sign out</Button>
            </div>
          }
        />
      </main>
    )
  }
  if (me.error && !me.data) return <main className={styles.alone}><ErrorState error={me.error} onRetry={me.reload} /></main>
  if (!me.data) return <main className={styles.alone} aria-busy="true"><Skeleton height={48} /><Skeleton height={320} /></main>

  const staff = me.data
  const current = [...NAV].reverse().find((item) => location.pathname === item.to || location.pathname.startsWith(`${item.to}/`))
  const permitted = !current || current.roles.includes(staff.role)

  function toggle() {
    const next = !collapsed
    setCollapsed(next)
    localStorage.setItem(COLLAPSED_KEY, next ? 'collapsed' : 'open')
  }

  const links = (compact: boolean) => (
    <nav className={styles.nav} aria-label="Staff">
      {NAV.filter((item) => item.roles.includes(staff.role)).map((item) => (
        <NavLink key={item.to} to={item.to} end={item.to === '/admin'} title={compact ? item.label : undefined} onClick={() => drawer.current?.close()}>
          <Icon name={item.icon} />
          <span className={compact ? 'visually-hidden' : undefined}>{item.label}</span>
        </NavLink>
      ))}
    </nav>
  )
  const person = (
    <div className={styles.person}>
      <strong>{staff.name}</strong>
      <span>{ROLE_LABELS[staff.role] ?? staff.role}</span>
    </div>
  )

  return (
    <div className={styles.shell} data-collapsed={collapsed || undefined}>
      <a className={styles.skip} href="#content">Skip to content</a>
      <aside className={styles.sidebar}>
        <div className={styles.sidebarHead}>
          {!collapsed && <Link className={styles.brand} to="/admin">Event Hub staff</Link>}
          <IconButton label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} aria-expanded={!collapsed} onClick={toggle}>
            <Icon name={collapsed ? 'expand' : 'collapse'} />
          </IconButton>
        </div>
        {links(collapsed)}
      </aside>

      <header className={styles.topbar}>
        <IconButton className={styles.menuButton} label="Open menu" onClick={() => drawer.current?.showModal()}><Icon name="menu" /></IconButton>
        <span className={styles.topTitle}>{current?.label ?? 'Event Hub staff'}</span>
        {person}
        <Button variant="secondary" size="sm" onClick={session.signOut}>Sign out</Button>
      </header>

      <dialog ref={drawer} className={styles.drawer} aria-label="Staff menu" onClick={(event) => event.target === event.currentTarget && event.currentTarget.close()}>
        <div className={styles.drawerInner}>
          <div className={styles.sidebarHead}>
            {person}
            <IconButton label="Close menu" onClick={() => drawer.current?.close()}><Icon name="close" /></IconButton>
          </div>
          {links(false)}
        </div>
      </dialog>

      <main id="content" className={styles.main} tabIndex={-1}>
        {permitted
          ? <Suspense fallback={<Skeleton height={320} />}><Outlet context={staff} /></Suspense>
          : <EmptyState title="You don't have access to this page" body={`${current?.label} is not part of the ${ROLE_LABELS[staff.role] ?? staff.role} role.`} action={<ButtonLink to="/admin">Go to Overview</ButtonLink>} />}
      </main>
    </div>
  )
}
