import { ApiError, api } from '../../services/api'
import type { Profile } from '../../types/api'

/** The student's profile, or null when they have not filled it in yet. */
export async function loadProfile(): Promise<Profile | null> {
  try {
    return await api.get<Profile | null>('/me/profile')
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null
    throw error
  }
}

export const isComplete = (profile: Profile | null): profile is Profile =>
  !!(profile?.fullName && profile.registerNumber && profile.departmentId && profile.studyYear && profile.section)
