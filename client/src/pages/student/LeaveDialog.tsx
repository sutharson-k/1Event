import type { useBlocker } from 'react-router'
import { Button, Dialog } from '../../components/ui'

export function LeaveDialog({ blocker, what }: { blocker: ReturnType<typeof useBlocker>; what: string }) {
  const open = blocker.state === 'blocked'
  return (
    <Dialog
      open={open}
      title="Leave without saving?"
      onClose={() => blocker.reset?.()}
      footer={
        <>
          <Button variant="secondary" onClick={() => blocker.reset?.()}>Keep editing</Button>
          <Button variant="danger" onClick={() => blocker.proceed?.()}>Discard changes</Button>
        </>
      }
    >
      <p>Your changes to {what} have not been saved.</p>
    </Dialog>
  )
}
