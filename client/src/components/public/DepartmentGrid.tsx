import { Link } from 'react-router'
import { api } from '../../services/api'
import { useQuery } from '../../services/useQuery'
import type { Department, List } from '../../types/api'
import { EmptyState, ErrorState, Skeleton } from '../ui'
import styles from './DepartmentGrid.module.scss'

export function DepartmentGrid() {
  const departments = useQuery('departments', () => api.get<List<Department>>('/departments', { pageSize: 100 }))
  if (departments.error) return <ErrorState error={departments.error} onRetry={departments.reload} />
  if (!departments.data) return <Skeleton height={180} />
  if (departments.data.items.length === 0) return <EmptyState title="No departments listed yet" body="They appear here once the college adds them." />
  return (
    <ul className={styles.list}>
      {departments.data.items.map((item) => (
        <li key={item.id}>
          <span className={styles.code} aria-hidden="true">{item.code}</span>
          <div>
            <h3><Link to={`/departments/${item.id}`}>{item.name}</Link></h3>
            {item.description && <p>{item.description}</p>}
          </div>
        </li>
      ))}
    </ul>
  )
}
