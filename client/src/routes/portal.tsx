import { createElement, lazy, type ComponentType } from 'react'
import { Navigate, type RouteObject } from 'react-router'
import { RouteError } from '../pages/admin/shared/RouteError'

/** Each page is its own download, fetched when it is first opened. */
const page = (load: () => Promise<{ default: ComponentType }>) => createElement(lazy(load))

const routes: RouteObject[] = [
  {
    path: 'student',
    element: page(() => import('../layouts/StudentLayout')),
    errorElement: <RouteError />,
    children: [
      { index: true, element: <Navigate to="/student/dashboard" replace /> },
      { path: 'dashboard', element: page(() => import('../pages/student/Dashboard')) },
      { path: 'profile', element: page(() => import('../pages/student/Profile')) },
      { path: 'notifications', element: page(() => import('../pages/student/Notifications')) },
      { path: 'certificates', element: page(() => import('../pages/student/Certificates')) },
      { path: 'register/:eventId', element: page(() => import('../pages/student/RegisterEvent')) },
    ],
  },
  {
    path: 'admin',
    element: page(() => import('../layouts/AdminLayout')),
    errorElement: <RouteError />,
    children: [
      { index: true, element: page(() => import('../pages/admin/Overview')) },
      { path: 'events', element: page(() => import('../pages/admin/Events')) },
      { path: 'events/new', element: page(() => import('../pages/admin/CreateEvent')) },
      { path: 'events/:eventId', element: page(() => import('../pages/admin/EditEvent')) },
      { path: 'registrations', element: page(() => import('../pages/admin/Registrations')) },
      { path: 'forms', element: page(() => import('../pages/admin/FormBuilder')) },
      { path: 'slideshows', element: page(() => import('../pages/admin/Slideshows')) },
      { path: 'galleries', element: page(() => import('../pages/admin/Galleries')) },
      { path: 'attendance', element: page(() => import('../pages/admin/Attendance')) },
      { path: 'staff', element: page(() => import('../pages/admin/Staff')) },
      { path: 'departments', element: page(() => import('../pages/admin/Departments')) },
      { path: 'reports', element: page(() => import('../pages/admin/Reports')) },
      { path: 'notifications', element: page(() => import('../pages/admin/Notifications')) },
      { path: 'settings', element: page(() => import('../pages/admin/Settings')) },
      { path: 'audit', element: page(() => import('../pages/admin/AuditLogs')) },
    ],
  },
]

export default routes
