import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router'
import { ButtonLink, IconButton } from '../components/ui'
import { CloseIcon, MenuIcon, MoonIcon, SunIcon } from '../components/ui/icons'
import { api } from '../services/api'
import { useTheme } from '../services/theme'
import { useQuery } from '../services/useQuery'
import type { Department, List, Site } from '../types/api'
import styles from './PublicLayout.module.scss'

const LINKS = [
  { to: '/', label: 'Home', end: true },
  { to: '/events', label: 'Upcoming Events', end: true },
  { to: '/past-events', label: 'Past Events' },
  { to: '/departments', label: 'Departments' },
]

const Wordmark = () => <Link to="/" className={styles.wordmark}>RMKCET <span>Event Hub</span></Link>

export function PublicLayout() {
  const { pathname } = useLocation()
  const main = useRef<HTMLElement>(null)
  const firstPath = useRef(pathname)
  // After a page change, move focus to the new content for keyboard and screen reader users.
  useEffect(() => {
    if (firstPath.current === pathname) return
    firstPath.current = ''
    main.current?.focus({ preventScroll: true })
  }, [pathname])

  return (
    <div className={styles.page}>
      <a className={styles.skip} href="#main">Skip to content</a>
      <Header />
      <main ref={main} id="main" tabIndex={-1}><Outlet /></main>
      <Footer />
    </div>
  )
}

function ThemeToggle() {
  const { theme, toggle } = useTheme()
  return (
    <IconButton label={theme === 'dark' ? 'Use light theme' : 'Use dark theme'} onClick={toggle}>
      {theme === 'dark' ? <SunIcon /> : <MoonIcon />}
    </IconButton>
  )
}

function Header() {
  const [open, setOpen] = useState(false)
  const { pathname } = useLocation()
  const [lastPath, setLastPath] = useState(pathname)
  if (pathname !== lastPath) {
    setLastPath(pathname)
    setOpen(false)
  }
  return (
    <header className={styles.header}>
      <div className={styles.bar}>
        <Wordmark />
        <nav className={styles.nav} aria-label="Main"><NavLinks /></nav>
        <div className={styles.logins}><Logins /></div>
        <ThemeToggle />
        <IconButton className={styles.menu} label="Open menu" aria-haspopup="dialog" aria-expanded={open} onClick={() => setOpen(true)}><MenuIcon /></IconButton>
      </div>
      {open && <Drawer onClose={() => setOpen(false)} />}
    </header>
  )
}

const NavLinks = () => LINKS.map((link) => <NavLink key={link.to} to={link.to} end={link.end}>{link.label}</NavLink>)

const Logins = () => (
  <>
    <ButtonLink to="/student/login" size="sm">Student Login</ButtonLink>
    <ButtonLink to="/admin/login" size="sm" variant="secondary">College Admin Login</ButtonLink>
  </>
)

function Drawer({ onClose }: { onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    const opener = document.activeElement
    dialog?.showModal()
    return () => {
      dialog?.close()
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus()
    }
  }, [])
  // Close if the window grows to where the full header is shown.
  useEffect(() => {
    const wide = window.matchMedia('(min-width: 1121px)')
    wide.addEventListener('change', onClose)
    return () => wide.removeEventListener('change', onClose)
  }, [onClose])
  return (
    <dialog
      ref={ref}
      className={styles.drawer}
      aria-label="Menu"
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
      onClick={(event) => {
        // The backdrop, or any link: a link to the current page would not close it by itself.
        const target = event.target as HTMLElement
        if (target === event.currentTarget || target.closest('a')) onClose()
      }}
    >
      <div className={styles.drawerBody}>
        <div className={styles.drawerHead}><strong>Menu</strong><IconButton label="Close menu" onClick={onClose}><CloseIcon /></IconButton></div>
        <nav aria-label="Main"><NavLinks /></nav>
        <Logins />
      </div>
    </dialog>
  )
}

/** Setting names are stored by the college, so accept snake_case or camelCase and show only text. */
function setting(site: Site | undefined, ...names: string[]): string | null {
  for (const name of names) {
    const value = site?.[name] ?? site?.[name.replace(/_(\w)/g, (_, letter: string) => letter.toUpperCase())]
    if (typeof value === 'string' && value.trim()) return value.trim()
  }
  return null
}

function Footer() {
  const site = useQuery('site', () => api.get<Site>('/site'))
  const departments = useQuery('departments', () => api.get<List<Department>>('/departments', { pageSize: 100 }))
  const name = setting(site.data, 'college_name', 'name')
  const address = setting(site.data, 'address', 'contact_address')
  const email = setting(site.data, 'contact_email', 'email')
  const phone = setting(site.data, 'contact_phone', 'phone')
  return (
    <footer className={styles.footer}>
      <div className={styles.footerGrid}>
        <section>
          <Wordmark />
          <address>
            {name && <p>{name}</p>}
            {address && <p className={styles.address}>{address}</p>}
            {email && <p><a href={`mailto:${email}`}>{email}</a></p>}
            {phone && <p><a href={`tel:${phone.replace(/[^+\d]/g, '')}`}>{phone}</a></p>}
            {site.data && !name && !address && !email && !phone && <p>Contact details will be added by the college.</p>}
          </address>
        </section>
        <nav aria-label="Departments">
          <h2>Departments</h2>
          <ul>
            {departments.data?.items.map((item) => <li key={item.id}><Link to={`/departments/${item.id}`}>{item.name}</Link></li>)}
            <li><Link to="/departments">See all departments</Link></li>
          </ul>
        </nav>
        <nav aria-label="Site information">
          <h2>Site</h2>
          <ul>
            <li><Link to="/privacy">Privacy (draft)</Link></li>
            <li><Link to="/terms">Terms (draft)</Link></li>
          </ul>
        </nav>
      </div>
    </footer>
  )
}
