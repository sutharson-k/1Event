import { Outlet, RouterProvider, ScrollRestoration, createBrowserRouter } from 'react-router'
import { ToastProvider } from './components/ui'
import { PublicLayout } from './layouts/PublicLayout'
import { AdminLogin } from './pages/auth/AdminLogin'
import { StudentLogin } from './pages/auth/StudentLogin'
import { DepartmentPage, Departments, PastEvents, UpcomingEvents } from './pages/public/Events'
import { EventGallery, EventPage } from './pages/public/EventPage'
import { Home } from './pages/public/Home'
import { NotFound, Privacy, RouteError, Terms } from './pages/public/Info'

const ROOT = 'root'
let portalAdded = false

const router = createBrowserRouter(
  [
    {
      id: ROOT,
      element: <ToastProvider><Outlet /><ScrollRestoration /></ToastProvider>,
      errorElement: <RouteError />,
      hydrateFallbackElement: <p role="status" style={{ padding: 24 }}>Loading the page</p>,
      children: [
        {
          element: <PublicLayout />,
          children: [
            { index: true, element: <Home /> },
            { path: 'events', element: <UpcomingEvents /> },
            { path: 'past-events', element: <PastEvents /> },
            { path: 'departments', element: <Departments /> },
            { path: 'departments/:id', element: <DepartmentPage /> },
            { path: 'events/:id', element: <EventPage /> },
            { path: 'events/:id/gallery', element: <EventGallery /> },
            { path: 'student/login', element: <StudentLogin /> },
            { path: 'admin/login', element: <AdminLogin /> },
            { path: 'privacy', element: <Privacy /> },
            { path: 'terms', element: <Terms /> },
            { path: '*', element: <NotFound /> },
          ],
        },
      ],
    },
  ],
  {
    // Both portals are downloaded only when someone first opens a portal address.
    async patchRoutesOnNavigation({ path, patch }) {
      if (portalAdded || !/^\/(student|admin)(\/|$)/.test(path)) return
      const { default: portalRoutes } = await import('./routes/portal')
      if (portalAdded) return
      portalAdded = true
      patch(ROOT, portalRoutes)
    },
  },
)

export default function App() {
  return <RouterProvider router={router} />
}
