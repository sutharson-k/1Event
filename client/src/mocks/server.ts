/**
 * Development-only sample API, used with VITE_USE_MOCKS=1.
 * api.ts loads this file only when import.meta.env.DEV is true, so it never ships.
 */
import { ApiError } from '../services/api'
import type { Params } from '../services/api'
import type { Department, EventCard, EventDetail, Home, Media } from '../types/api'

const HOUR = 3_600_000
const DAY = 24 * HOUR
const today = Math.floor(Date.now() / DAY) * DAY + 4.5 * HOUR // 10:00 in India

const departments: Department[] = [
  { id: 'd1', code: 'CSE', name: 'Computer Science and Engineering', description: 'Sample description for the department page.' },
  { id: 'd2', code: 'ECE', name: 'Electronics and Communication Engineering', description: 'Sample description for the department page.' },
  { id: 'd3', code: 'EEE', name: 'Electrical and Electronics Engineering', description: null },
  { id: 'd4', code: 'MECH', name: 'Mechanical Engineering', description: 'Sample description for the department page.' },
]

function drawing(label: string, note: string, width: number, height: number, hue: number): string {
  const unit = Math.min(width, height)
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}"><rect width="100%" height="100%" fill="hsl(${hue} 55% 22%)"/><path d="M0 ${height * 0.72}L${width * 0.45} ${height * 0.35}L${width} ${height * 0.8}V${height}H0z" fill="hsl(${hue} 65% 34%)"/><rect x="${unit * 0.05}" y="${unit * 0.05}" width="${width - unit * 0.1}" height="${height - unit * 0.1}" fill="none" stroke="#fff" stroke-width="${unit * 0.008}"/><text x="50%" y="47%" text-anchor="middle" fill="#fff" font-family="sans-serif" font-weight="700" font-size="${unit * 0.1}">${label}</text><text x="50%" y="59%" text-anchor="middle" fill="#fff" font-family="sans-serif" font-size="${unit * 0.055}">${note}</text></svg>`
  return `data:image/svg+xml,${encodeURIComponent(svg)}`
}

function media(id: string, label: string, note: string, width: number, height: number, hue: number): Media {
  const url = drawing(label, note, width, height, hue)
  return { id, thumbUrl: url, displayUrl: url, width, height, caption: `${label} ${note}`, altText: `Placeholder drawing: ${label}, ${note}` }
}

type Seed = Partial<EventDetail> & { title: string; dept: number; category: string; inDays: number }
const seeds: Seed[] = [
  { title: 'Sample: 24-hour campus hackathon', dept: 0, category: 'Hackathon', inDays: 9, featured: true, participation: 'team', teamMin: 2, teamMax: 4, capacity: 120, seatsLeft: 34, venue: 'Sample main auditorium' },
  { title: 'Sample: Embedded systems workshop with a deliberately long title to test wrapping', dept: 1, category: 'Workshop', inDays: 14, featured: true, capacity: 60, seatsLeft: 0, registrationStatus: 'full' },
  { title: 'Sample: Solar design challenge', dept: 2, category: 'Competition', inDays: 21, featured: true, registrationStatus: 'not_yet_open', regOpensAt: today + 5 * DAY, capacity: 80, seatsLeft: 80 },
  { title: 'Sample: Robotics expo', dept: 3, category: 'Exhibition', inDays: 5, registrationStatus: 'closed', regClosesAt: today - DAY, capacity: 200, seatsLeft: 12 },
  { title: 'Sample: Cloud careers talk', dept: 0, category: 'Seminar', inDays: 3, capacity: 150, seatsLeft: 71, poster: null },
  { title: 'Sample: Cancelled lab visit', dept: 1, category: 'Visit', inDays: 7, timing: 'cancelled', registrationStatus: 'closed' },
  { title: 'Sample: Coding contest finals', dept: 0, category: 'Competition', inDays: -12, hasGallery: true },
  { title: 'Sample: Drone building workshop', dept: 3, category: 'Workshop', inDays: -30, hasGallery: true },
  { title: 'Sample: Circuit design symposium', dept: 1, category: 'Symposium', inDays: -48 },
]

const events: EventDetail[] = seeds.map(({ dept, inDays, ...seed }, index) => {
  const past = inDays < 0
  const startsAt = today + inDays * DAY
  return {
    id: `e${index + 1}`,
    department: departments[dept],
    eventType: 'In person',
    startsAt,
    endsAt: startsAt + 6 * HOUR,
    venue: 'Sample seminar hall',
    regOpensAt: startsAt - 20 * DAY,
    regClosesAt: startsAt - 2 * DAY,
    timing: past ? 'completed' : 'upcoming',
    registrationStatus: past ? 'closed' : 'open',
    seatsLeft: 20,
    capacity: 60,
    poster: media(`p${index}`, 'Sample poster', seed.category, index % 3 === 1 ? 900 : 1600, index % 3 === 1 ? 1200 : 900, 195 + index * 14),
    featured: false,
    description: 'This is sample text used while building the site. It is not a real event.\n\nA second sample paragraph shows how longer descriptions wrap and space themselves on the page.',
    meetingLink: null,
    eligibility: { departmentIds: index % 2 ? [departments[dept].id] : [], years: index % 2 ? [2, 3] : [] },
    participation: 'individual',
    teamMin: 1,
    teamMax: 1,
    contact: 'Sample coordinator, sample@example.com',
    instructions: 'Sample instruction: bring your college ID card.',
    cancelUntil: startsAt - 3 * DAY,
    certificateEnabled: index % 2 === 0,
    hasGallery: false,
    ...seed,
  }
})

const gallery = (id: string): Media[] =>
  Array.from({ length: 7 }, (_, i) =>
    i % 3 === 1
      ? media(`${id}-${i}`, 'Sample photo', String(i + 1), 900, 1350, 200 + i * 16)
      : media(`${id}-${i}`, 'Sample photo', String(i + 1), 1500, 1000, 200 + i * 16),
  )

function listEvents(params: Params = {}) {
  const words = String(params.q ?? '').toLowerCase()
  const found = events.filter(
    (event) =>
      (!params.timing || (params.timing === 'completed') === (event.timing === 'completed')) &&
      (!params.departmentId || event.department.id === params.departmentId) &&
      (!params.category || event.category === params.category) &&
      event.title.toLowerCase().includes(words),
  )
  found.sort((a, b) => (params.sort === '-startsAt' ? b.startsAt - a.startsAt : a.startsAt - b.startsAt))
  const size = Number(params.pageSize ?? 20)
  const from = (Number(params.page ?? 1) - 1) * size
  return { items: found.slice(from, from + size) as EventCard[], total: found.length }
}

function home(): Home {
  const past = events.filter((event) => event.hasGallery)
  return {
    hero: {
      autoplay: true,
      intervalMs: 6000,
      slides: events.filter((event) => event.featured).map((event) => ({ event, poster: event.poster, caption: null, focalX: 0.5, focalY: 0.5 })),
    },
    past: {
      autoplay: true,
      intervalMs: 5000,
      slides: past.flatMap((event) => gallery(event.id).slice(0, 4).map((photo) => ({ event, photo }))),
    },
  }
}

export async function handleMock(method: string, path: string, params?: Params, _body?: unknown): Promise<unknown> {
  await new Promise((resolve) => setTimeout(resolve, 350))
  const [, resource, id, child] = path.split('?')[0].split('/')
  if (method === 'GET') {
    if (path === '/home') return home()
    if (path === '/site') return { college_name: 'RMKCET (sample contact details)', contact_email: 'sample@example.com', address: 'Sample address line' }
    if (path === '/departments') return { items: departments, total: departments.length }
    if (path === '/events') return listEvents(params)
    if (path === '/me/certificates') {
      const event = events.find((item) => item.timing === 'completed')
      return { items: event ? [{ id: 'c1', certificateCode: 'SAMPLE-CERT-1', registrationCode: 'EVT-SAMPLE1', event, issuedAt: event.endsAt }] : [], total: event ? 1 : 0 }
    }
    if (path === '/me/certificates/c1/file') {
      return { url: URL.createObjectURL(new Blob(['Sample certificate. Not a real document.'], { type: 'text/plain' })) }
    }
    if (resource === 'departments') {
      const department = departments.find((item) => item.id === id)
      if (department) return department
    }
    if (resource === 'events') {
      const event = events.find((item) => item.id === id)
      if (event && !child) return event
      if (event && child === 'gallery') {
        const items = event.hasGallery ? gallery(event.id) : []
        return { items, total: items.length }
      }
      if (event && child === 'form') return { versionId: null, fields: [] }
    }
  }
  throw new ApiError(404, 'not_found', `The sample API has no answer for ${method} ${path}.`)
}
