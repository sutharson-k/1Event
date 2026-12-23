import { Link, useSearchParams } from 'react-router'
import { useEffect, useState } from 'react'
import { Button, ButtonLink, EmptyState, ErrorState, Field, Input, Pagination, Select, Skeleton, StatusBadge, Table } from '../../components/ui'
import { api } from '../../services/api'
import { formatDateTime } from '../../services/format'
import { useQuery } from '../../services/useQuery'
import type { Department, List, StaffEvent } from '../../types/api'
import { useDebounced } from '../student/lib'
import { useStaff } from './context'
import { PageHead } from './shared/PageHead'
import styles from './shared/shared.module.scss'

const PAGE_SIZE = 20
const STATUSES = { draft: 'Draft', pending_approval: 'Pending approval', published: 'Published', rejected: 'Rejected', archived: 'Archived' }

export default function Events() {
  const staff = useStaff()
  const [params, setParams] = useSearchParams()
  const status = params.get('status') ?? ''
  const timing = params.get('timing') ?? ''
  const departmentId = params.get('departmentId') ?? ''
  const q = params.get('q') ?? ''
  const page = Math.max(1, Number(params.get('page')) || 1)
  const [search, setSearch] = useState(q)
  const settled = useDebounced(search.trim())
  const departments = useQuery('departments', () => api.get<List<Department>>('/departments', { pageSize: 100 }))
  const list = useQuery(`admin/events?${params}`, () =>
    api.get<List<StaffEvent>>('/admin/events', { status, timing, departmentId, q, page, pageSize: PAGE_SIZE }))
  const filtered = !!(status || timing || departmentId || q)

  function set(name: string, value: string) {
    setParams((current) => {
      const next = new URLSearchParams(current)
      if (value) next.set(name, value)
      else next.delete(name)
      if (name !== 'page') next.delete('page')
      return next
    }, { replace: name === 'q' })
  }
  useEffect(() => {
    if (settled !== q) set('q', settled)
    // Only typing should update the address.
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [settled])

  const showDepartments = staff.role === 'super_admin' || staff.departmentIds.length > 1
  return (
    <div className={styles.page}>
      <PageHead title="Events" body="Create, review and publish events." action={<ButtonLink to="/admin/events/new">Create event</ButtonLink>} />
      <div className={styles.filters}>
        <Field label="Search events"><Input type="search" value={search} onChange={(event) => setSearch(event.target.value)} /></Field>
        <Field label="Status">
          <Select value={status} onChange={(event) => set('status', event.target.value)}>
            <option value="">All statuses</option>
            {Object.entries(STATUSES).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
          </Select>
        </Field>
        <Field label="When">
          <Select value={timing} onChange={(event) => set('timing', event.target.value)}>
            <option value="">Any time</option>
            <option value="upcoming">Upcoming and ongoing</option>
            <option value="completed">Completed</option>
          </Select>
        </Field>
        {showDepartments && (
          <Field label="Department">
            <Select value={departmentId} onChange={(event) => set('departmentId', event.target.value)}>
              <option value="">All departments</option>
              {departments.data?.items
                .filter((item) => staff.role === 'super_admin' || staff.departmentIds.includes(item.id))
                .map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
          </Field>
        )}
      </div>
      {list.error ? <ErrorState error={list.error} onRetry={list.reload} />
        : !list.data ? <Skeleton height={360} />
          : (
            <Table
              caption="Events"
              rows={list.data.items}
              rowKey={(row) => row.id}
              empty={filtered
                ? <EmptyState title="No events match these filters" action={<Button variant="secondary" onClick={() => { setSearch(''); setParams({}) }}>Clear filters</Button>} />
                : <EmptyState title="No events yet" body="Create the first one. It stays a draft until it is published." action={<ButtonLink to="/admin/events/new">Create event</ButtonLink>} />}
              columns={[
                { key: 'title', header: 'Event', render: (row) => <Link className={styles.rowLink} to={`/admin/events/${row.id}`}>{row.title}</Link> },
                { key: 'department', header: 'Department', render: (row) => row.department.code || row.department.name },
                { key: 'starts', header: 'Starts', render: (row) => formatDateTime(row.startsAt) },
                { key: 'status', header: 'Status', render: (row) => <StatusBadge status={row.publicationStatus} /> },
                { key: 'timing', header: 'Timing', render: (row) => <StatusBadge status={row.timing} /> },
                { key: 'registered', header: 'Registered', align: 'right', render: (row) => `${row.registeredCount} of ${row.capacity}` },
              ]}
            />
          )}
      {list.data && <Pagination page={page} pageSize={PAGE_SIZE} total={list.data.total} onChange={(next) => set('page', String(next))} />}
    </div>
  )
}
