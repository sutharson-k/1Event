import { zodResolver } from '@hookform/resolvers/zod'
import { useId, useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { z } from 'zod'
import { Button, Dialog, EmptyState, ErrorState, Field, Input, Pagination, Select, Skeleton, StatusBadge, Table, useToast } from '../../components/ui'
import { api } from '../../services/api'
import { useQuery } from '../../services/useQuery'
import type { Department, List } from '../../types/api'
import { errorText, fieldErrors, getAll } from '../student/lib'
import { ROLE_LABELS, useStaff } from './context'
import { ConfirmDialog } from './shared/ConfirmDialog'
import { PageHead } from './shared/PageHead'
import styles from './shared/shared.module.scss'
import type { StaffRow } from './types'

const PAGE_SIZE = 20

export default function Staff() {
  const me = useStaff()
  const toast = useToast()
  const [role, setRole] = useState('')
  const [departmentId, setDepartmentId] = useState('')
  const [page, setPage] = useState(1)
  const [adding, setAdding] = useState(false)
  const [changing, setChanging] = useState<StaffRow | null>(null)
  const departments = useQuery('departments/all', () => getAll<Department>('/departments'))
  const list = useQuery(`admin/staff?${role}&${departmentId}&${page}`, () =>
    api.get<List<StaffRow>>('/admin/staff', { role, departmentId, page, pageSize: PAGE_SIZE }))
  const isSuper = me.role === 'super_admin'
  const mine = departments.data?.filter((item) => isSuper || me.departmentIds.includes(item.id)) ?? []
  const names = new Map(departments.data?.map((item) => [item.id, item.name]))
  const personOf = (row: StaffRow) => row.name ?? row.email

  return (
    <div className={styles.page}>
      <PageHead title="Coordinators & Staff" body={isSuper ? 'Give people access and choose what they can manage.' : 'Add coordinators for your department.'} action={<Button disabled={!departments.data} onClick={() => setAdding(true)}>Add staff</Button>} />
      <div className={styles.filters}>
        <Field label="Role">
          <Select value={role} onChange={(event) => { setRole(event.target.value); setPage(1) }}>
            <option value="">All roles</option>
            {Object.entries(ROLE_LABELS).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
          </Select>
        </Field>
        {mine.length > 1 && (
          <Field label="Department">
            <Select value={departmentId} onChange={(event) => { setDepartmentId(event.target.value); setPage(1) }}>
              <option value="">All departments</option>
              {mine.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
          </Field>
        )}
      </div>
      {departments.error && <ErrorState error={departments.error} onRetry={departments.reload} />}
      {list.error ? <ErrorState error={list.error} onRetry={list.reload} />
        : !list.data ? <Skeleton height={280} />
          : (
            <Table
              caption="Staff"
              rows={list.data.items}
              rowKey={(row) => row.id}
              empty={role || departmentId
                ? <EmptyState title="Nobody matches these filters" action={<Button variant="secondary" onClick={() => { setRole(''); setDepartmentId('') }}>Clear filters</Button>} />
                : <EmptyState title="No staff yet" action={<Button onClick={() => setAdding(true)}>Add staff</Button>} />}
              columns={[
                { key: 'person', header: 'Person', render: (row) => <><strong>{personOf(row)}</strong>{row.name && <><br /><span className={styles.muted}>{row.email}</span></>}</> },
                { key: 'role', header: 'Role', render: (row) => ROLE_LABELS[row.role] },
                { key: 'department', header: 'Department', render: (row) => (row.departmentId ? names.get(row.departmentId) ?? 'Inactive department' : 'All') },
                { key: 'status', header: 'Status', render: (row) => <StatusBadge status={row.active ? 'active' : 'inactive'} /> },
                {
                  key: 'action',
                  header: 'Access',
                  render: (row) => (row.email === me.email ? 'You' : isSuper || row.role === 'coordinator'
                    ? <Button size="sm" variant="secondary" aria-label={`${row.active ? 'Remove' : 'Restore'} access for ${personOf(row)}`} onClick={() => setChanging(row)}>{row.active ? 'Remove access' : 'Restore access'}</Button>
                    : '-'),
                },
              ]}
            />
          )}
      {list.data && <Pagination page={page} pageSize={PAGE_SIZE} total={list.data.total} onChange={setPage} />}

      {adding && <AddStaff isSuper={isSuper} departments={mine} onClose={() => setAdding(false)} onAdded={() => { setAdding(false); list.reload() }} />}
      {changing && (
        <ConfirmDialog
          title={changing.active ? 'Remove this access?' : 'Restore this access?'}
          confirmLabel={changing.active ? 'Remove access' : 'Restore access'}
          danger={changing.active}
          onClose={() => setChanging(null)}
          onConfirm={async () => {
            await api.patch(`/admin/staff/${changing.id}`, { active: !changing.active })
            toast(changing.active ? 'Access removed.' : 'Access restored.', 'success')
            list.reload()
          }}
        >
          <p>
            <strong>{personOf(changing)}</strong> {changing.active ? 'will no longer be' : 'will be'} a {ROLE_LABELS[changing.role].toLowerCase()}
            {changing.departmentId && ` for ${names.get(changing.departmentId) ?? 'this department'}`}.
            {changing.active && changing.role === 'coordinator' && ' They are also removed from the events they coordinate there.'}
          </p>
        </ConfirmDialog>
      )}
    </div>
  )
}

const schema = z.object({
  email: z.string().trim().toLowerCase().regex(/^[a-z0-9][a-z0-9._+-]*@[a-z0-9-]+(\.[a-z0-9-]+)+$/, 'Enter a full email address.'),
  firstName: z.string().trim().min(1, 'Enter a first name.').max(75, 'Use 75 characters or fewer.'),
  lastName: z.string().trim().max(75, 'Use 75 characters or fewer.'),
  role: z.enum(['super_admin', 'department_admin', 'coordinator']),
  departmentId: z.string(),
}).refine((value) => value.role === 'super_admin' || value.departmentId, { path: ['departmentId'], message: 'Choose a department.' })
type Values = z.infer<typeof schema>

function AddStaff({ isSuper, departments, onAdded, onClose }: { isSuper: boolean; departments: Department[]; onAdded: () => void; onClose: () => void }) {
  const toast = useToast()
  const formId = useId()
  const { register, control, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<Values>({
    resolver: zodResolver(schema),
    mode: 'onBlur',
    defaultValues: { email: '', firstName: '', lastName: '', role: 'coordinator', departmentId: departments.length === 1 ? departments[0].id : '' },
  })
  const role = useWatch({ control, name: 'role' })
  async function save(values: Values) {
    try {
      await api.post('/admin/staff', { ...values, departmentId: values.role === 'super_admin' ? null : values.departmentId })
      toast(`${values.firstName} was added.`, 'success')
      onAdded()
    } catch (error) {
      const known = Object.entries(fieldErrors(error)).filter(([name]) => name in values)
      for (const [name, message] of known) setError(name as keyof Values, { message })
      if (known.length === 0) toast(errorText(error), 'error')
    }
  }
  return (
    <Dialog open title="Add staff" onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>Go back</Button><Button type="submit" form={formId} loading={isSubmitting}>Add staff</Button></>}>
      <form id={formId} className={styles.stack} onSubmit={handleSubmit(save)} noValidate>
        <Field label="Email" hint="If they have no account, Catalyst emails them an invitation." error={errors.email?.message} required><Input type="email" autoComplete="off" {...register('email')} /></Field>
        <div className={styles.columns}>
          <Field label="First name" error={errors.firstName?.message} required><Input autoComplete="off" {...register('firstName')} /></Field>
          <Field label="Last name" error={errors.lastName?.message}><Input autoComplete="off" {...register('lastName')} /></Field>
        </div>
        {isSuper && (
          <Field label="Role" error={errors.role?.message} required>
            <Select {...register('role')}>{Object.entries(ROLE_LABELS).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</Select>
          </Field>
        )}
        {role !== 'super_admin' && (
          <Field label="Department" error={errors.departmentId?.message} required>
            <Select {...register('departmentId')}>
              <option value="">Choose a department</option>
              {departments.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
          </Field>
        )}
      </form>
    </Dialog>
  )
}
