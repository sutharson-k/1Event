# API contract and build ownership

Base path `/api/v1`. JSON is camelCase. IDs are strings. Times are UTC epoch milliseconds. Lists return `{"items": [...], "total": n}` and accept `page` (from 1) and `pageSize` (max 100). Errors are `{"error": {"code", "message", "requestId", "fields"?: [{"field","message"}]}}`. Signed-in calls send the Catalyst token in `Authorization`.

## Shapes
```ts
type Department = { id; code; name; description: string|null }
type EventCard = { id; title; department: Department; category; eventType: string|null; startsAt; endsAt; venue: string|null;
  regOpensAt; regClosesAt; timing: "upcoming"|"ongoing"|"completed"|"cancelled";
  registrationStatus: "not_yet_open"|"open"|"full"|"closed"; seatsLeft: number; capacity: number;
  poster: Media|null; featured: boolean }
type EventDetail = EventCard & { description; meetingLink: null /* only shown to registrants */; eligibility: { departmentIds: string[]; years: number[] };
  participation: "individual"|"team"; teamMin; teamMax; contact; instructions; cancelUntil: number|null; certificateEnabled; hasGallery: boolean }
type Media = { id; thumbUrl; displayUrl; width; height; caption: string|null; altText: string|null }
type HeroSlide = { event: EventCard; poster: Media|null; caption: string|null; focalX: number; focalY: number }
type PastSlide = { event: EventCard; photo: Media }
type Field = { key; type: "short_text"|"long_text"|"number"|"dropdown"|"radio"|"checkbox"|"date"|"consent"; label; help?; required: boolean; options?: string[]; min?; max?; maxLength? }
type Registration = { id; code; status: "confirmed"|"cancelled"; event: EventCard; meetingLink: string|null; createdAt; attendance: "present"|"absent"|null;
  canCancel: boolean; team: { name; members: { email; status }[] } | null; certificateCode: string|null }
type Notification = { id; kind; title; body; eventId: string|null; createdAt; readAt: number|null }
type StaffEvent = EventDetail & { publicationStatus: "draft"|"pending_approval"|"published"|"rejected"|"archived"; reviewNote; meetingLink: string|null; registeredCount; coordinatorIds: string[]; allowed: string[] /* policy actions */ }
type StaffMedia = Media & { eventId; kind: "poster"|"gallery"; approvalStatus: "pending"|"approved"|"rejected"|"unpublished"; displayOrder; isCover; uploadedBy; createdAt }
```

## Public (backend A)
- `GET /departments`, `GET /departments/{id}`
- `GET /events?timing=upcoming|completed&departmentId&category&q&sort=startsAt|-startsAt`, `GET /events/{id}`, `GET /events/{id}/gallery` -> Media list
- `GET /home` -> `{ hero: { autoplay, intervalMs, slides: HeroSlide[] }, past: { autoplay, intervalMs, slides: PastSlide[] } }`
- `GET /site` -> public CollegeSettings as an object
- `GET /media/{id}/{variant}` (`thumb|display`): approved public media, or staff with access; redirects to a short-lived signed URL

## Student (backend B). Verified college email needed
- `GET /me`; `GET|PUT /me/profile` `{ fullName, registerNumber, departmentId, studyYear, section, mobile? }`
- `GET /events/{id}/form` -> `{ versionId: string|null, fields: Field[] }`
- `POST /events/{id}/registrations`, header `Idempotency-Key`, body `{ formVersionId, answers, team?: { name, memberEmails: string[] } }` -> Registration
- `GET /me/registrations?tab=upcoming|ongoing|completed|cancelled`; `POST /me/registrations/{id}/cancel`; `GET /me/registrations/{id}/calendar.ics`
- `GET /me/notifications`; `POST /me/notifications/{id}/read`; `GET /me/certificates`; `GET /me/certificates/{id}/file` → `{url}` (valid 2 minutes)

## Staff: `/admin` (every route uses `app.permissions.policy`)
Backend A:
- `GET /admin/me` -> `{ email, name, role, departmentIds }`
- `GET|POST /admin/events`, `GET|PATCH /admin/events/{id}`, `POST /admin/events/{id}/{submit|publish|reject|cancel|archive}`; `PUT /admin/events/{id}/coordinators` `{ userIds }`
- `POST /admin/events/{id}/media` (multipart `kind`, `file`), `GET /admin/media?eventId&status`, `PATCH|DELETE /admin/media/{id}`, `POST /admin/media/{id}/{approve|reject|unpublish}`, `PUT /admin/events/{id}/media/order` `{ ids }`
- `GET|PUT /admin/slideshows/{hero|past}` `{ autoplay, intervalMs, items: [{ eventId, mediaId, caption, focalX, focalY, visibleFrom, visibleUntil }] }`
- `GET|POST /admin/staff`, `PATCH /admin/staff/{assignmentId}`; `GET|POST|PATCH /admin/departments[/{id}]` (GET includes inactive ones, super admin only); `GET|PUT /admin/settings`; `GET /admin/audit`
Backend B:
- `GET|PUT /admin/events/{id}/form` (draft `{ fields }`), `POST /admin/events/{id}/form/publish`
- `GET /admin/events/{id}/registrations`, `GET /admin/events/{id}/registrations.csv`
- `PUT /admin/events/{id}/attendance` `{ marks: [{ registrationCode, status: "present"|"absent" }] }`
- `GET /admin/reports/summary?departmentId`; `GET /admin/notifications`

## Data rules
- `Registrations.active_key` = `{eventId}:{userId}`, `seat_key` = `{eventId}:{seat 1..capacity}`; on cancel both become `cancelled:{registration_code}[:seat]`. `idempotency_key` = `{userId}:{eventId}:{client key}`.
- Catalyst refused 4 unique text columns on Registrations, so only `active_key` and `seat_key` are unique there. `idempotency_key` and `registration_code` are ordinary columns: look the idempotency key up before inserting, and treat an `active_key` clash as "already registered" (return the existing registration).
- `RoleAssignments.assignment_key` = `{userId}:{role}:{departmentId or 0}`. `EventCoordinators.assignment_key` = `{eventId}:{userId}`.
- A team uses one seat per member. The leader registers; each member must be an existing verified student profile.
- Use `Store`, `load_event`, `audit.record`, `status`. No raw ZCQL and no direct SDK use outside repositories.

## Shared frontend modules (owned by frontend A; frontend B imports them)
`src/services/api.ts`: `api.get<T>(path, params?)`, `api.post/put/patch/delete<T>(path, body?, headers?)`, throws `ApiError { status, code, message, fields }`.
`src/auth/session.ts`: `useSession(): { status: "loading"|"signed_out"|"signed_in"; email: string|null; getToken(): Promise<string|null>; signOut(): void }`.
`src/types/api.ts`: the shapes above.
`src/services/useQuery.ts`: `useQuery<T>(key: string|null, load: () => Promise<T>): { data?: T; error?: ApiError; loading: boolean; reload(): void }`.
`src/components/ui`: `Button {variant?: "primary"|"secondary"|"ghost"|"danger"; size?; loading?}`, `IconButton {label}`, `Field {label; hint?; error?; children}`, `Input`, `Textarea`, `Select`, `Checkbox {label}`, `StatusBadge {status: string}`, `Card`, `Dialog {open; title; onClose; children; footer?}`, `Tabs {tabs: {id,label,count?}[]; value; onChange}`, `Table<T> {columns: {key,header,render,align?}[]; rows; rowKey; empty}`, `Skeleton`, `EmptyState {title; body?; action?}`, `ErrorState {error; onRetry}`, `Pagination {page; pageSize; total; onChange}`, `useToast(): (message, tone?) => void`.
`src/services/format.ts`: `formatDate(ms)`, `formatDateTime(ms)`, `formatRange(start, end)` in Asia/Kolkata; `toInputValue(ms)`, `fromInputValue(text)` for datetime-local in Asia/Kolkata.

## File ownership
| Owner | Files |
|---|---|
| Backend A | `routers/{public,admin_events,admin_media,admin_org}.py`, `services/{events,media,slideshow,org}.py`, `repositories/storage.py`, matching `schemas/` and `tests/` |
| Backend B | `routers/{student,admin_registrations,admin_reports}.py`, `services/{registration,forms,attendance,notifications,reports,profiles}.py`, matching `schemas/` and `tests/` |
| Frontend A | `client/` except the folders below |
| Frontend B | `client/src/pages/student`, `client/src/pages/admin`, `client/src/layouts/{Student,Admin}Layout*`, `client/src/routes/portal.tsx` (default export: route objects array) |
| Automation | `functions/`, `docs/operations.md` |
| Lead | everything else, including `main.py`, `requirements.txt`, deployment and git |
