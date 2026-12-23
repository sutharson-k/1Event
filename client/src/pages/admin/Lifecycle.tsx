import { useState } from 'react'
import { Button, Field, Textarea, useToast } from '../../components/ui'
import { api } from '../../services/api'
import type { StaffEvent } from '../../types/api'
import { ConfirmDialog } from './shared/ConfirmDialog'
import styles from './shared/shared.module.scss'

type Step = 'submit' | 'publish' | 'reject' | 'cancel' | 'archive'
const DONE: Record<Step, string> = {
  submit: 'Submitted for approval.',
  publish: 'Event published.',
  reject: 'Event rejected.',
  cancel: 'Event cancelled.',
  archive: 'Event archived.',
}

export function Lifecycle({ event, dirty, onChanged }: { event: StaffEvent; dirty: boolean; onChanged: (event: StaffEvent) => void }) {
  const toast = useToast()
  const [step, setStep] = useState<Step | null>(null)
  const [reason, setReason] = useState('')
  const [reasonError, setReasonError] = useState<string>()
  const status = event.publicationStatus
  const running = event.timing === 'upcoming' || event.timing === 'ongoing'
  const manager = event.allowed.includes('publish')
  const unpublished = status === 'draft' || status === 'rejected'

  const steps: { id: Step; label: string; variant: 'primary' | 'secondary' | 'danger' }[] = []
  if (manager && (unpublished || status === 'pending_approval')) steps.push({ id: 'publish', label: status === 'pending_approval' ? 'Approve and publish' : 'Publish event', variant: 'primary' })
  if (!manager && event.allowed.includes('submit') && unpublished) steps.push({ id: 'submit', label: 'Submit for approval', variant: 'primary' })
  if (manager && status === 'pending_approval') steps.push({ id: 'reject', label: 'Reject event', variant: 'secondary' })
  if (manager && status === 'published' && running) steps.push({ id: 'cancel', label: 'Cancel event', variant: 'danger' })
  if (manager && status !== 'archived' && !(status === 'published' && running)) steps.push({ id: 'archive', label: 'Archive event', variant: 'secondary' })
  if (steps.length === 0) return null

  async function run(name: Step) {
    if (name === 'reject' && !reason.trim()) {
      setReasonError('Enter a reason so the coordinator knows what to change.')
      return false
    }
    onChanged(await api.post<StaffEvent>(`/admin/events/${event.id}/${name}`, name === 'reject' ? { reviewNote: reason.trim() } : undefined))
    toast(DONE[name], 'success')
  }

  const title = <strong>{event.title}</strong>
  const close = () => setStep(null)
  return (
    <div className={styles.lifecycle}>
      <div className={styles.actions}>
        {steps.map((item) => <Button key={item.id} variant={item.variant} disabled={dirty} onClick={() => setStep(item.id)}>{item.label}</Button>)}
      </div>
      {dirty && <p className={styles.muted}>Save your changes before you change the event's status.</p>}

      {step === 'submit' && <ConfirmDialog title="Submit for approval?" confirmLabel="Submit event" onConfirm={() => run('submit')} onClose={close}><p>A department admin will review {title}. You cannot edit it while it waits.</p></ConfirmDialog>}
      {step === 'publish' && <ConfirmDialog title="Publish this event?" confirmLabel="Publish event" onConfirm={() => run('publish')} onClose={close}><p>{title} becomes visible to everyone on the event site.</p></ConfirmDialog>}
      {step === 'cancel' && <ConfirmDialog title="Cancel this event?" confirmLabel="Cancel event" keepLabel="Keep event" danger onConfirm={() => run('cancel')} onClose={close}><p>{title} will show as cancelled, and {event.registeredCount} registered {event.registeredCount === 1 ? 'student is' : 'students are'} affected. This cannot be undone.</p></ConfirmDialog>}
      {step === 'archive' && <ConfirmDialog title="Archive this event?" confirmLabel="Archive event" danger onConfirm={() => run('archive')} onClose={close}><p>{title} will no longer be public, and it can no longer be edited. This cannot be undone.</p></ConfirmDialog>}
      {step === 'reject' && (
        <ConfirmDialog title="Reject this event?" confirmLabel="Reject event" danger onConfirm={() => run('reject')} onClose={close}>
          <div className={styles.stack}>
            <p>{title} goes back to its coordinator.</p>
            <Field label="Reason" error={reasonError} required>
              <Textarea value={reason} maxLength={2000} onChange={(change) => { setReason(change.target.value); setReasonError(undefined) }} />
            </Field>
          </div>
        </ConfirmDialog>
      )}
    </div>
  )
}
