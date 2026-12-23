import { useId } from 'react'
import { registerPath, whyRegistrationIsUnavailable } from '../../services/registration'
import type { EventCard } from '../../types/api'
import { Button, ButtonLink } from '../ui'
import styles from './RegisterAction.module.scss'

/** Register Now, or a disabled button with the reason in words. */
export function RegisterAction({ event }: { event: EventCard }) {
  const reasonId = useId()
  const reason = whyRegistrationIsUnavailable(event)
  if (!reason) return <ButtonLink to={registerPath(event.id)}>Register Now</ButtonLink>
  return (
    <>
      <p id={reasonId} className={styles.reason}>{reason}</p>
      <Button disabled aria-describedby={reasonId}>Register Now</Button>
    </>
  )
}
