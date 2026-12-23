import { useOutletContext } from 'react-router'
import type { StaffMe } from '../../types/api'
import type { IconName } from './shared/Icon'

export const useStaff = () => useOutletContext<StaffMe>()

type NavItem = { to: string; label: string; icon: IconName; roles: string[] }
const EVERYONE = ['super_admin', 'department_admin', 'coordinator']
const MANAGERS = ['super_admin', 'department_admin']
const SUPER = ['super_admin']

export const NAV: NavItem[] = [
  { to: '/admin', label: 'Overview', icon: 'overview', roles: EVERYONE },
  { to: '/admin/events', label: 'Events', icon: 'events', roles: EVERYONE },
  { to: '/admin/registrations', label: 'Registrations', icon: 'registrations', roles: EVERYONE },
  { to: '/admin/attendance', label: 'Attendance', icon: 'attendance', roles: EVERYONE },
  { to: '/admin/forms', label: 'Form Builder', icon: 'form', roles: EVERYONE },
  { to: '/admin/galleries', label: 'Past Event Galleries', icon: 'gallery', roles: EVERYONE },
  { to: '/admin/slideshows', label: 'Poster & Slideshow Manager', icon: 'slideshow', roles: SUPER },
  { to: '/admin/reports', label: 'Reports', icon: 'reports', roles: MANAGERS },
  { to: '/admin/staff', label: 'Coordinators & Staff', icon: 'staff', roles: MANAGERS },
  { to: '/admin/departments', label: 'Departments', icon: 'departments', roles: SUPER },
  { to: '/admin/notifications', label: 'Notifications', icon: 'notifications', roles: EVERYONE },
  { to: '/admin/settings', label: 'Settings', icon: 'settings', roles: SUPER },
  { to: '/admin/audit', label: 'Audit Logs', icon: 'audit', roles: SUPER },
]

export const ROLE_LABELS: Record<string, string> = {
  super_admin: 'Super admin',
  department_admin: 'Department admin',
  coordinator: 'Coordinator',
}

/** Turns `coding_competition` or `event.created` into plain words. */
export function plain(text: string): string {
  const words = text.replace(/[._]/g, ' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}
