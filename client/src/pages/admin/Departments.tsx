import { zodResolver } from '@hookform/resolvers/zod'
import { useId, useState } from 'react'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { Button, Dialog, EmptyState, ErrorState, Field, Input, Skeleton, Table, Textarea, useToast } from '../../components/ui'
import { api } from '../../services/api'
import { useQuery } from '../../services/useQuery'
import type { Department } from '../../types/api'
import { errorText, fieldErrors, getAll } from '../student/lib'
import { ConfirmDialog } from './shared/ConfirmDialog'
import { PageHead } from './shared/PageHead'
import styles from './shared/shared.module.scss'

export default function Departments() {
  const toast = useToast()
  const list = useQuery('admin/departments', () => getAll<Department>('/departments'))
  const [editing, setEditing] = useState<Department | 'new' | null>(null)
  const [closing, setClosing] = useState<Department | null>(null)
  // The API lists active departments only, so this is the one chance to undo from here.
  const [closed, setClosed] = useState<Department[]>([])

  async function restore(item: Department) {
    try {
      await api.patch(`/admin/departments/${item.id}`, { active: true })
      setClosed((all) => all.filter((other) => other.id !== item.id))
      toast(`${item.name} is active again.`, 'success')
      list.reload()
    } catch (error) {
      toast(errorText(error), 'error')
    }
  }

  return (
    <div className={styles.page}>
      <PageHead title="Departments" body="Active departments. Events and profiles belong to one of these." action={<Button onClick={() => setEditing('new')}>Add department</Button>} />
      {closed.map((item) => (
        <div key={item.id} className={styles.notice}>
          <p><strong>{item.name}</strong> was deactivated and is hidden from this list.</p>
          <Button size="sm" variant="secondary" aria-label={`Restore ${item.name}`} onClick={() => restore(item)}>Restore department</Button>
        </div>
      ))}
      {list.error ? <ErrorState error={list.error} onRetry={list.reload} />
        : !list.data ? <Skeleton height={280} />
          : (
            <Table
              caption="Departments"
              rows={list.data}
              rowKey={(row) => row.id}
              empty={<EmptyState title="No departments yet" body="Add one before you create events." action={<Button onClick={() => setEditing('new')}>Add department</Button>} />}
              columns={[
                { key: 'code', header: 'Code', render: (row) => <strong>{row.code}</strong> },
                { key: 'name', header: 'Name', render: (row) => row.name },
                { key: 'description', header: 'Description', render: (row) => row.description || '-' },
                {
                  key: 'actions',
                  header: 'Change',
                  render: (row) => (
                    <div className={styles.actions}>
                      <Button size="sm" variant="secondary" aria-label={`Edit ${row.name}`} onClick={() => setEditing(row)}>Edit</Button>
                      <Button size="sm" variant="ghost" aria-label={`Deactivate ${row.name}`} onClick={() => setClosing(row)}>Deactivate</Button>
                    </div>
                  ),
                },
              ]}
            />
          )}
      {editing && <Editor department={editing === 'new' ? null : editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); list.reload() }} />}
      {closing && (
        <ConfirmDialog
          title="Deactivate this department?"
          confirmLabel="Deactivate department"
          keepLabel="Keep department"
          danger
          onClose={() => setClosing(null)}
          onConfirm={async () => {
            await api.patch(`/admin/departments/${closing.id}`, { active: false })
            setClosed((all) => [...all, closing])
            list.reload()
          }}
        >
          <p><strong>{closing.name}</strong> and its events will be hidden from the public site.</p>
        </ConfirmDialog>
      )}
    </div>
  )
}

const schema = z.object({
  code: z.string().trim().min(1, 'Enter a code.').max(50, 'Use 50 characters or fewer.'),
  name: z.string().trim().min(1, 'Enter a name.').max(120, 'Use 120 characters or fewer.'),
  description: z.string().trim().max(10000, 'Use 10,000 characters or fewer.'),
  displayOrder: z.string().regex(/^\d{0,4}$/, 'Enter a whole number.'),
})
type Values = z.infer<typeof schema>

function Editor({ department, onSaved, onClose }: { department: Department | null; onSaved: () => void; onClose: () => void }) {
  const toast = useToast()
  const formId = useId()
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<Values>({
    resolver: zodResolver(schema),
    mode: 'onBlur',
    defaultValues: { code: department?.code ?? '', name: department?.name ?? '', description: department?.description ?? '', displayOrder: '' },
  })
  async function save({ displayOrder, description, ...values }: Values) {
    const body = { ...values, description: description || null, ...(displayOrder && { displayOrder: Number(displayOrder) }) }
    try {
      await (department ? api.patch(`/admin/departments/${department.id}`, body) : api.post('/admin/departments', body))
      toast('Department saved.', 'success')
      onSaved()
    } catch (error) {
      const known = Object.entries(fieldErrors(error)).filter(([name]) => name in schema.shape)
      for (const [name, message] of known) setError(name as keyof Values, { message })
      if (known.length === 0) toast(errorText(error), 'error')
    }
  }
  return (
    <Dialog open title={department ? `Edit ${department.name}` : 'Add department'} onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>Go back</Button><Button type="submit" form={formId} loading={isSubmitting}>Save department</Button></>}>
      <form id={formId} className={styles.stack} onSubmit={handleSubmit(save)} noValidate>
        <div className={styles.columns}>
          <Field label="Code" hint="For example: CSE" error={errors.code?.message} required><Input {...register('code')} /></Field>
          <Field label="Position in lists" hint={department ? 'Leave empty to keep it as it is.' : 'Lower numbers come first.'} error={errors.displayOrder?.message}><Input type="number" min={0} max={9999} {...register('displayOrder')} /></Field>
        </div>
        <Field label="Name" error={errors.name?.message} required><Input {...register('name')} /></Field>
        <Field label="Description" error={errors.description?.message}><Textarea {...register('description')} /></Field>
      </form>
    </Dialog>
  )
}
