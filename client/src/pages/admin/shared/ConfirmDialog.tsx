import { useState, type ReactNode } from 'react'
import { Button, Dialog, useToast } from '../../../components/ui'
import { errorText } from '../../student/lib'

type Props = {
  title: string
  children: ReactNode
  confirmLabel: string
  keepLabel?: string
  danger?: boolean
  /** Return false to keep the dialog open, for example when a field in it needs attention. */
  onConfirm: () => Promise<void | false>
  onClose: () => void
}

/** Mount it to ask, unmount it to close. Stays open if the action fails. */
export function ConfirmDialog({ title, children, confirmLabel, keepLabel = 'Go back', danger, onConfirm, onClose }: Props) {
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  async function confirm() {
    setBusy(true)
    try {
      if ((await onConfirm()) === false) setBusy(false)
      else onClose()
    } catch (error) {
      toast(errorText(error), 'error')
      setBusy(false)
    }
  }
  return (
    <Dialog
      open
      title={title}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>{keepLabel}</Button>
          <Button variant={danger ? 'danger' : 'primary'} loading={busy} onClick={confirm}>{confirmLabel}</Button>
        </>
      }
    >
      {children}
    </Dialog>
  )
}
