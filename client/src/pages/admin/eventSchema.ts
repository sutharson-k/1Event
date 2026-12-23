import { z } from 'zod'
import { fromInputValue, toInputValue } from '../../services/format'
import type { StaffEvent } from '../../types/api'

export const CATEGORIES = [
  'symposium', 'workshop', 'hackathon', 'coding_competition', 'cybersecurity_event', 'seminar',
  'cultural_event', 'sports', 'industrial_visit', 'guest_lecture', 'placement_training', 'other',
]

const text = (max: number) => z.string().trim().max(max, `Use ${max.toLocaleString('en-IN')} characters or fewer.`)
const when = (message: string) => z.string().min(1, message)
const isWhole = (value: string, low: number, high: number) => /^\d+$/.test(value) && Number(value) >= low && Number(value) <= high

export const eventSchema = z.object({
  title: text(200).min(1, 'Enter a title.'),
  description: text(10000),
  departmentId: z.string().min(1, 'Choose a department.'),
  category: z.string().min(1, 'Choose a category.'),
  eventType: text(30),
  startsAt: when('Enter when the event starts.'),
  endsAt: when('Enter when the event ends.'),
  venue: text(200),
  meetingLink: text(2000).refine((value) => value === '' || /^https?:\/\/[^\s"'<>]+$/.test(value), 'Enter a full link that starts with https://.'),
  regOpensAt: when('Enter when registration opens.'),
  regClosesAt: when('Enter when registration closes.'),
  cancelUntil: z.string(),
  capacity: z.string().refine((value) => isWhole(value, 1, 100_000), 'Enter a whole number from 1 to 1,00,000.'),
  participation: z.enum(['individual', 'team']),
  teamMin: z.string(),
  teamMax: z.string(),
  eligibleDepartments: z.array(z.string()),
  eligibleYears: z.array(z.string()),
  contact: text(2000),
  instructions: text(10000),
  featured: z.boolean(),
  certificateEnabled: z.boolean(),
}).superRefine((value, context) => {
  const issue = (path: string, message: string) => context.addIssue({ code: 'custom', path: [path], message })
  const [start, end, opens, closes] = [value.startsAt, value.endsAt, value.regOpensAt, value.regClosesAt].map(fromInputValue)
  if (start && end && end <= start) issue('endsAt', 'The event must end after it starts.')
  if (opens && closes && closes <= opens) issue('regClosesAt', 'Registration must close after it opens.')
  else if (closes && end && closes > end) issue('regClosesAt', 'Registration must close by the end of the event.')
  if (value.participation === 'team') {
    if (!isWhole(value.teamMin, 1, 100)) issue('teamMin', 'Enter a whole number from 1 to 100.')
    if (!isWhole(value.teamMax, 2, 100)) issue('teamMax', 'Enter a whole number from 2 to 100.')
    else if (Number(value.teamMax) < Number(value.teamMin)) issue('teamMax', 'This must not be smaller than the smallest team.')
    else if (Number(value.teamMax) > Number(value.capacity)) issue('teamMax', 'A team cannot be larger than the number of seats.')
  }
})

export type EventValues = z.infer<typeof eventSchema>

export function toValues(event: StaffEvent | null, departmentId = ''): EventValues {
  return {
    title: event?.title ?? '',
    description: event?.description ?? '',
    departmentId: event?.department.id ?? departmentId,
    category: event?.category ?? '',
    eventType: event?.eventType ?? '',
    startsAt: toInputValue(event?.startsAt),
    endsAt: toInputValue(event?.endsAt),
    venue: event?.venue ?? '',
    meetingLink: event?.meetingLink ?? '',
    regOpensAt: toInputValue(event?.regOpensAt),
    regClosesAt: toInputValue(event?.regClosesAt),
    cancelUntil: toInputValue(event?.cancelUntil),
    capacity: event ? String(event.capacity) : '',
    participation: event?.participation ?? 'individual',
    teamMin: event?.teamMin ? String(event.teamMin) : '',
    teamMax: event?.teamMax ? String(event.teamMax) : '',
    eligibleDepartments: event?.eligibility.departmentIds ?? [],
    eligibleYears: event?.eligibility.years.map(String) ?? [],
    contact: event?.contact ?? '',
    instructions: event?.instructions ?? '',
    featured: event?.featured ?? false,
    certificateEnabled: event?.certificateEnabled ?? false,
  }
}

export function toBody(values: EventValues, canFeature: boolean) {
  const { eligibleDepartments, eligibleYears, featured, ...rest } = values
  const team = values.participation === 'team'
  return {
    ...rest,
    eventType: values.eventType || null,
    venue: values.venue || null,
    meetingLink: values.meetingLink || null,
    contact: values.contact || null,
    instructions: values.instructions || null,
    startsAt: fromInputValue(values.startsAt),
    endsAt: fromInputValue(values.endsAt),
    regOpensAt: fromInputValue(values.regOpensAt),
    regClosesAt: fromInputValue(values.regClosesAt),
    cancelUntil: fromInputValue(values.cancelUntil),
    capacity: Number(values.capacity),
    teamMin: team ? Number(values.teamMin) : null,
    teamMax: team ? Number(values.teamMax) : null,
    eligibility: { departmentIds: eligibleDepartments, years: eligibleYears.map(Number) },
    ...(canFeature && { featured }),
  }
}
