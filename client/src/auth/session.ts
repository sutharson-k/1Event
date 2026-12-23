import { useEffect, useSyncExternalStore } from 'react'
import { getCatalystToken, readSignedInEmail, signOutOfCatalyst } from './catalyst'

type Snapshot = {
  status: 'loading' | 'signed_out' | 'signed_in'
  email: string | null
  /** True when the sign-in service could not be loaded at all. */
  unavailable: boolean
}
export type Session = Snapshot & { getToken(): Promise<string | null>; signOut(): void }

let snapshot: Snapshot = { status: 'loading', email: null, unavailable: false }
let started = false
const listeners = new Set<() => void>()

function set(next: Snapshot) {
  snapshot = next
  listeners.forEach((listener) => listener())
}

/** Checks who is signed in. Also used to retry after the service was unavailable. */
export async function refreshSession(): Promise<void> {
  started = true
  set({ status: 'loading', email: null, unavailable: false })
  try {
    const email = await readSignedInEmail()
    set({ status: email ? 'signed_in' : 'signed_out', email, unavailable: false })
  } catch {
    set({ status: 'signed_out', email: null, unavailable: true })
  }
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

const actions = {
  getToken: getCatalystToken,
  signOut: () => {
    signOutOfCatalyst().catch(() => window.location.assign('/'))
  },
}

/** Using this hook loads the Catalyst SDK, so public pages avoid it. */
export function useSession(): Session {
  const current = useSyncExternalStore(subscribe, () => snapshot)
  useEffect(() => {
    if (!started) void refreshSession()
  }, [])
  return { ...current, ...actions }
}
