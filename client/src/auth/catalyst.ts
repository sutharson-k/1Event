/**
 * The only file that touches the Catalyst Web SDK (4.6.2).
 * Methods used, all documented: auth.signIn, auth.signUp, auth.isUserAuthenticated,
 * auth.generateAuthToken and auth.signOut.
 *
 * init.js exists only on a Catalyst-hosted domain, so sign-in cannot work on localhost.
 */
const SDK_URL = 'https://static.zohocdn.com/catalyst/sdk/js/4.6.2/catalystWebSDK.js'
const INIT_URL = '/__catalyst/sdk/init.js'

type SignInConfig = {
  css_url?: string
  service_url?: string
  is_customize_forgot_password?: boolean
  forgot_password_id?: string
  forgot_password_css_url?: string
}
type CatalystAuth = {
  signIn(elementId: string, config?: SignInConfig): void
  signUp(data: {
    first_name: string
    last_name: string
    email_id: string
    platform_type: 'web'
    redirect_url?: string
  }): Promise<{ status: number; message?: string }>
  isUserAuthenticated(): Promise<{ content: { email_id: string } }>
  generateAuthToken(): Promise<{ access_token: string }>
  signOut(redirectUrl: string): void
}

declare global {
  interface Window {
    catalyst?: { auth: CatalystAuth }
  }
}

export const usingMocks = import.meta.env.DEV && import.meta.env.VITE_USE_MOCKS === '1'
const MOCK_EMAIL_KEY = 'eventhub.mock-email'

function addScript(src: string): Promise<void> {
  return new Promise((resolve, reject) => {
    const script = document.createElement('script')
    script.src = src
    // A host without the file may answer with an HTML page, which "loads" but does not parse.
    let broken = false
    const onError = (event: ErrorEvent) => {
      if (event.filename?.endsWith(src)) broken = true
    }
    const finish = (ok: boolean) => {
      window.removeEventListener('error', onError)
      if (ok) resolve()
      else {
        script.remove()
        reject(new Error(`Could not load ${src}`))
      }
    }
    window.addEventListener('error', onError)
    script.onload = () => finish(!broken)
    script.onerror = () => finish(false)
    document.head.append(script)
  })
}

let loading: Promise<CatalystAuth> | null = null

function loadAuth(): Promise<CatalystAuth> {
  loading ??= (async () => {
    if (!window.catalyst) await addScript(SDK_URL)
    await addScript(INIT_URL)
    if (!window.catalyst?.auth) throw new Error('The Catalyst Web SDK did not start')
    return window.catalyst.auth
  })().catch((cause) => {
    loading = null // let a retry start again
    throw cause
  })
  return loading
}

/** The signed-in email, or null. Throws only when the SDK itself cannot load. */
export async function readSignedInEmail(): Promise<string | null> {
  if (usingMocks) return sessionStorage.getItem(MOCK_EMAIL_KEY)
  const auth = await loadAuth()
  try {
    return (await auth.isUserAuthenticated()).content.email_id
  } catch {
    return null
  }
}

/** Value for the Authorization header. The SDK caches it and renews it when it expires. */
export async function getCatalystToken(): Promise<string | null> {
  if (usingMocks) return sessionStorage.getItem(MOCK_EMAIL_KEY) && 'mock-token'
  try {
    return (await (await loadAuth()).generateAuthToken()).access_token
  } catch {
    return null
  }
}

/** Puts the Catalyst sign-in frame inside the element. Passwords stay inside that frame. */
export async function showSignInFrame(elementId: string, returnPath: string): Promise<void> {
  const auth = await loadAuth()
  if (!document.getElementById(elementId)) return
  auth.signIn(elementId, {
    service_url: returnPath,
    // Catalyst's default stylesheet fails to load on Slate; see the note in these files.
    css_url: '/auth/signin-1.css',
    is_customize_forgot_password: true,
    forgot_password_id: elementId,
    forgot_password_css_url: '/auth/password-1.css',
  })
}

export async function signUpStudent(person: { firstName: string; lastName: string; email: string }): Promise<void> {
  if (usingMocks) return
  const auth = await loadAuth()
  const result = await auth.signUp({
    first_name: person.firstName,
    last_name: person.lastName,
    email_id: person.email,
    platform_type: 'web',
  })
  if (result.status !== 200) throw new Error(result.message ?? 'Sign-up was not accepted')
}

export async function signOutOfCatalyst(): Promise<void> {
  if (usingMocks) {
    sessionStorage.removeItem(MOCK_EMAIL_KEY)
    window.location.assign('/')
    return
  }
  ;(await loadAuth()).signOut('/')
}

/** Development only: pretends to sign in as a sample person. */
export function mockSignIn(email: string): void {
  if (usingMocks) sessionStorage.setItem(MOCK_EMAIL_KEY, email)
}
