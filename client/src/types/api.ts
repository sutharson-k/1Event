/** Shapes from docs/api-contract.md. Times are UTC epoch milliseconds. */
export type List<T> = { items: T[]; total: number }

export type Department = { id: string; code: string; name: string; description: string | null }

export type Media = {
  id: string
  thumbUrl: string
  displayUrl: string
  width: number
  height: number
  caption: string | null
  altText: string | null
}

export type EventTiming = 'upcoming' | 'ongoing' | 'completed' | 'cancelled'
export type RegistrationStatus = 'not_yet_open' | 'open' | 'full' | 'closed'

export type EventCard = {
  id: string
  title: string
  department: Department
  category: string
  eventType: string | null
  startsAt: number
  endsAt: number
  venue: string | null
  regOpensAt: number
  regClosesAt: number
  timing: EventTiming
  registrationStatus: RegistrationStatus
  seatsLeft: number
  capacity: number
  poster: Media | null
  featured: boolean
}

export type EventDetail = EventCard & {
  description: string
  /** Always null on public routes; registrants get it on their Registration. */
  meetingLink: string | null
  eligibility: { departmentIds: string[]; years: number[] }
  participation: 'individual' | 'team'
  teamMin: number
  teamMax: number
  contact: string | null
  instructions: string | null
  cancelUntil: number | null
  certificateEnabled: boolean
  hasGallery: boolean
}

export type HeroSlide = {
  event: EventCard
  poster: Media | null
  caption: string | null
  focalX: number
  focalY: number
}
export type PastSlide = { event: EventCard; photo: Media }
export type Slideshow<T> = { autoplay: boolean; intervalMs: number; slides: T[] }
export type Home = { hero: Slideshow<HeroSlide>; past: Slideshow<PastSlide> }
export type Site = Record<string, unknown>

export type FieldType =
  | 'short_text'
  | 'long_text'
  | 'number'
  | 'dropdown'
  | 'radio'
  | 'checkbox'
  | 'date'
  | 'consent'

export type Field = {
  key: string
  type: FieldType
  label: string
  help?: string
  required: boolean
  options?: string[]
  min?: number
  max?: number
  maxLength?: number
}
export type EventForm = { versionId: string | null; fields: Field[] }

export type Registration = {
  id: string
  code: string
  status: 'confirmed' | 'cancelled'
  event: EventCard
  meetingLink: string | null
  createdAt: number
  attendance: 'present' | 'absent' | null
  canCancel: boolean
  team: { name: string; members: { email: string; status: string }[] } | null
  certificateCode: string | null
}

export type Notification = {
  id: string
  kind: string
  title: string
  body: string
  eventId: string | null
  createdAt: number
  readAt: number | null
}

export type Profile = {
  fullName: string
  registerNumber: string
  departmentId: string
  studyYear: number
  section: string
  mobile?: string | null
}

export type PublicationStatus = 'draft' | 'pending_approval' | 'published' | 'rejected' | 'archived'

export type StaffEvent = EventDetail & {
  publicationStatus: PublicationStatus
  reviewNote: string | null
  registeredCount: number
  coordinatorIds: string[]
  /** Policy actions this person may take on this event. */
  allowed: string[]
}

export type StaffMedia = Media & {
  eventId: string
  kind: 'poster' | 'gallery'
  approvalStatus: 'pending' | 'approved' | 'rejected' | 'unpublished'
  displayOrder: number
  isCover: boolean
  uploadedBy: string
  createdAt: number
}

export type StaffMe = { email: string; name: string; role: string; departmentIds: string[] }
