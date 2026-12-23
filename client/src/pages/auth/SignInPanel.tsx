import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { mockSignIn, showSignInFrame, usingMocks } from '../../auth/catalyst'
import { safeReturnPath } from '../../auth/returnTo'
import { refreshSession, useSession } from '../../auth/session'
import { Button, EmptyState, Skeleton } from '../../components/ui'
import styles from './auth.module.scss'

const pendingKey = (loginPath: string) => `eventhub.sign-in:${loginPath}`
const FRAME_ID = 'catalyst-sign-in'

/** Session storage can be blocked; sign-in then ends on the login page with a Continue button. */
const storage = {
  read: (key: string) => { try { return sessionStorage.getItem(key) } catch { return null } },
  write: (key: string, value: string) => { try { sessionStorage.setItem(key, value) } catch { /* see above */ } },
  clear: (key: string) => { try { sessionStorage.removeItem(key) } catch { /* see above */ } },
}

type Props = { loginPath: string; home: string; portalName: string }

/**
 * Catalyst sends people back to this login page after sign-in. The page they wanted is kept in
 * session storage meanwhile, because ?next= does not survive that round trip.
 */
export function SignInPanel({ loginPath, home, portalName }: Props) {
  const session = useSession()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const requested = params.get('next')
  const [returned] = useState(() => storage.read(pendingKey(loginPath)))
  const [frameFailed, setFrameFailed] = useState(false)
  const target = safeReturnPath(requested ?? returned, home)
  const justSignedIn = returned !== null
  const { status, unavailable } = session

  useEffect(() => {
    if (status === 'signed_in') {
      storage.clear(pendingKey(loginPath))
      if (justSignedIn) navigate(target, { replace: true })
    }
    if (status === 'signed_out' && !unavailable) {
      storage.write(pendingKey(loginPath), target)
      if (!usingMocks) showSignInFrame(FRAME_ID, loginPath).catch(() => setFrameFailed(true))
    }
  }, [status, unavailable, justSignedIn, target, loginPath, navigate])

  if (status === 'loading' || (status === 'signed_in' && justSignedIn)) {
    return <div aria-busy="true"><p className="visually-hidden" role="status">Checking whether you are signed in</p><Skeleton height={420} /></div>
  }
  if (status === 'signed_in') {
    return (
      <div className={styles.signedIn}>
        <p>You are signed in as <strong>{session.email}</strong>.</p>
        <Button onClick={() => navigate(target)}>Continue to {portalName}</Button>
        <Button variant="secondary" onClick={session.signOut}>Sign out to use another account</Button>
      </div>
    )
  }
  if (unavailable || frameFailed) {
    return (
      <div role="alert">
        <EmptyState
          title="Sign-in could not load"
          body="Check your connection and turn off any blocker that stops zohocdn.com, then try again."
          action={<Button onClick={() => { setFrameFailed(false); void refreshSession() }}>Try again</Button>}
        />
      </div>
    )
  }
  if (usingMocks) {
    return (
      <div className={styles.signedIn}>
        <p><strong>Sample data mode.</strong> The real sign-in form appears here on the hosted site.</p>
        <Button onClick={() => { mockSignIn(`sample.${home.slice(1)}@rmkcet.ac.in`); void refreshSession(); navigate(target, { replace: true }) }}>Continue as sample user</Button>
      </div>
    )
  }
  // Catalyst fills this element with its own frame; React leaves the contents alone.
  return <div id={FRAME_ID} className={styles.frame} />
}
