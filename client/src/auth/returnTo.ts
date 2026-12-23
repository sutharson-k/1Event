/**
 * Login pages take the page to return to as ?next=/student/registrations.
 * Only a path on this site is accepted; anything else gives the fallback.
 */
export function safeReturnPath(value: string | null | undefined, fallback: string): string {
  if (!value || !value.startsWith('/') || /[\\\p{Cc}]/u.test(value)) return fallback
  try {
    const url = new URL(value, window.location.origin)
    const path = url.pathname + url.search + url.hash
    const leavesSite = url.origin !== window.location.origin || path.startsWith('//')
    const loops = /^\/(student\/login|admin\/login|__catalyst)(\/|$)/.test(url.pathname)
    return leavesSite || loops ? fallback : path
  } catch {
    return fallback
  }
}

/** Where to send someone who must sign in first. */
export function loginPath(portal: 'student' | 'admin', next: string): string {
  return `/${portal}/login?next=${encodeURIComponent(next)}`
}
