import { useParams } from 'react-router'
import { DepartmentGrid } from '../../components/public/DepartmentGrid'
import { EventBrowser } from '../../components/public/EventBrowser'
import { ButtonLink, EmptyState, ErrorState, Skeleton } from '../../components/ui'
import { api } from '../../services/api'
import { useQuery } from '../../services/useQuery'
import type { Department } from '../../types/api'
import styles from './public.module.scss'

export function UpcomingEvents() {
  return (
    <div className={styles.page}>
      <title>Upcoming events | RMKCET Event Hub</title>
      <h1>Upcoming events</h1>
      <EventBrowser timing="upcoming" />
    </div>
  )
}

export function PastEvents() {
  return (
    <div className={styles.page}>
      <title>Past events | RMKCET Event Hub</title>
      <h1>Past events</h1>
      <EventBrowser timing="completed" />
    </div>
  )
}

export function Departments() {
  return (
    <div className={styles.page}>
      <title>Departments | RMKCET Event Hub</title>
      <h1>Departments</h1>
      <p className={styles.lead}>Choose a department to see the events it runs.</p>
      <DepartmentGrid />
    </div>
  )
}

export function DepartmentPage() {
  const { id = '' } = useParams()
  const department = useQuery(`department:${id}`, () => api.get<Department>(`/departments/${encodeURIComponent(id)}`))
  if (department.error?.status === 404) {
    return (
      <div className={styles.page}>
        <h1>Department not found</h1>
        <EmptyState title="This department is not listed" body="It may have been renamed or removed." action={<ButtonLink to="/departments">See all departments</ButtonLink>} />
      </div>
    )
  }
  if (department.error) return <div className={styles.page}><ErrorState error={department.error} onRetry={department.reload} /></div>
  if (!department.data) return <div className={styles.page} aria-busy="true"><Skeleton height={48} width="60%" /><Skeleton height={320} /></div>
  const { name, description } = department.data
  return (
    <div className={styles.page}>
      <title>{`${name} | RMKCET Event Hub`}</title>
      <h1>{name}</h1>
      {description && <p className={styles.lead}>{description}</p>}
      <h2>Upcoming events</h2>
      {/* The key resets the list when moving between departments. */}
      <EventBrowser key={id} timing="upcoming" departmentId={id} />
      <p><ButtonLink to={`/past-events?department=${encodeURIComponent(id)}`} variant="secondary">See past events from this department</ButtonLink></p>
    </div>
  )
}
