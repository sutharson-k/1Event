import { isRouteErrorResponse, useRouteError } from 'react-router'
import { Button, ButtonLink, EmptyState } from '../../components/ui'
import styles from './public.module.scss'

const Draft = () => <p className={styles.draft} role="note">Draft for the college to review and approve. It is not yet an official policy.</p>

export function Privacy() {
  return (
    <div className={styles.page}>
      <title>Privacy (draft) | RMKCET Event Hub</title>
      <h1>Privacy</h1>
      <Draft />
      <div className={styles.legal}>
        <h2>What the site stores</h2>
        <p>Your college email address, the profile you fill in (name, register number, department, year, section and an optional mobile number), your event registrations and answers, attendance, and any certificates.</p>
        <h2>What it is used for</h2>
        <p>Running college events: confirming your place, contacting you about an event, recording attendance and issuing certificates.</p>
        <h2>Who can see it</h2>
        <p>You, and the college staff who manage the events you register for. Event photos are public only after staff approve them.</p>
        <h2>Sign-in</h2>
        <p>Sign-in is provided by Zoho Catalyst. This site never receives your password.</p>
        <h2>For the college to decide</h2>
        <p>How long records are kept, how to ask for a correction or deletion, how to ask for a photo to be removed, and who to contact.</p>
      </div>
    </div>
  )
}

export function Terms() {
  return (
    <div className={styles.page}>
      <title>Terms (draft) | RMKCET Event Hub</title>
      <h1>Terms</h1>
      <Draft />
      <div className={styles.legal}>
        <h2>Who can register</h2>
        <p>Students with a verified @rmkcet.ac.in email address who meet the eligibility rules shown on each event.</p>
        <h2>Your registration</h2>
        <p>Give accurate details. A place is yours only after the site shows a registration code. If you cannot attend, cancel before the date shown on the event so that someone else can take the seat.</p>
        <h2>Changes to events</h2>
        <p>The organising department may change or cancel an event. The event page shows the current details.</p>
        <h2>For the college to decide</h2>
        <p>Rules on conduct, attendance, certificates and photography at events.</p>
      </div>
    </div>
  )
}

export function NotFound() {
  return (
    <div className={styles.page}>
      <title>Page not found | RMKCET Event Hub</title>
      <h1>Page not found</h1>
      <EmptyState title="Nothing is published at this address" body="Check the link for typing mistakes, or start from the event list." action={<ButtonLink to="/events">Browse upcoming events</ButtonLink>} />
    </div>
  )
}

/** Shown when a page crashes or its code cannot be downloaded. */
export function RouteError() {
  const error = useRouteError()
  if (isRouteErrorResponse(error) && error.status === 404) return <NotFound />
  return (
    <main className={styles.page}>
      <title>Page problem | RMKCET Event Hub</title>
      <h1>This page could not be shown</h1>
      <EmptyState title="Something stopped the page from loading" body="Reload to try again. If a new version of the site was just released, reloading fixes it." action={<Button onClick={() => window.location.reload()}>Reload this page</Button>} />
    </main>
  )
}
