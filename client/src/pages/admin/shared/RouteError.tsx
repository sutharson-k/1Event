import { isRouteErrorResponse, useRouteError } from 'react-router'
import { Button, ButtonLink, EmptyState } from '../../../components/ui'
import styles from './shared.module.scss'

export function RouteError() {
  const error = useRouteError()
  const missing = isRouteErrorResponse(error) && error.status === 404
  return (
    <main className={styles.routeError}>
      <EmptyState
        title={missing ? 'This page could not be found' : 'This page stopped working'}
        body={missing ? 'Check the address, or go back to the start.' : 'Reload to try again. Anything you had not saved may need to be entered again.'}
        action={
          <div className={styles.actions}>
            {!missing && <Button onClick={() => window.location.reload()}>Reload page</Button>}
            <ButtonLink variant="secondary" to="/">Go to the event site</ButtonLink>
          </div>
        }
      />
    </main>
  )
}
