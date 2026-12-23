/** Staff-only shapes that the contract names but does not spell out. They follow the backend's responses. */
import type { Field } from '../../types/api'

export type Role = 'super_admin' | 'department_admin' | 'coordinator'

export type StaffRow = {
  id: string
  userId: string
  email: string
  name: string | null
  role: Role
  departmentId: string | null
  active: boolean
  createdAt: number | null
}

export type RosterRow = {
  id: string
  code: string
  status: 'confirmed' | 'cancelled'
  createdAt: number | null
  cancelledAt: number | null
  student: {
    fullName: string | null
    email: string | null
    registerNumber: string | null
    department: string | null
    studyYear: number | null
    section: string | null
  }
  team: { name: string; isLeader: boolean } | null
  attendance: 'present' | 'absent' | null
  answers: Record<string, unknown>
}

export type FormDraft = {
  fields: Field[]
  versionId: string | null
  versionNumber: number | null
  hasUnpublishedChanges: boolean
  updatedAt: number | null
}

export type Slide = {
  eventId: string
  mediaId: string | null
  caption: string | null
  focalX: number
  focalY: number
  visibleFrom: number | null
  visibleUntil: number | null
}
export type SlideshowConfig = { autoplay: boolean; intervalMs: number; items: Slide[] }

export type Setting = { key: string; value: string | null; isPublic: boolean }

export type AuditEntry = {
  id: string
  actorId: string
  actorRole: string | null
  action: string
  entityType: string | null
  entityId: string | null
  departmentId: string | null
  detail: Record<string, unknown>
  createdAt: number
}

type Totals = {
  events: number
  cancelledEvents: number
  registrations: number
  attended: number
  capacity: number
  capacityUse: number | null
  conversion: number | null
}
export type ReportSummary = {
  totals: Totals & { cancelledRegistrations: number }
  attendance: { present: number; absent: number; unmarked: number }
  byDepartment: (Totals & { departmentId: string; code: string; name: string })[]
  byMonth: (Totals & { month: string })[]
  byYear: { studyYear: number | null; registrations: number }[]
  popularEvents: { id: string; title: string; registrations: number; capacity: number; attended: number }[]
}
