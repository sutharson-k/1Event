import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router'
import { Button, ButtonLink, Card, Checkbox, EmptyState, ErrorState, Field, IconButton, Input, Skeleton, StatusBadge, useToast } from '../../components/ui'
import { CloseIcon } from '../../components/ui/icons'
import { ApiError, api, mediaUrl } from '../../services/api'
import { formatDateTime, formatRange } from '../../services/format'
import { useQuery } from '../../services/useQuery'
import type { EventDetail, EventForm, Registration } from '../../types/api'
import { checkAnswer, checkAnswers, toPayload, type Answers } from './answers'
import { DynamicForm } from './DynamicForm'
import { LeaveDialog } from './LeaveDialog'
import { download, errorText, fieldErrors, useUnsavedChanges } from './lib'
import { ProfileForm } from './ProfileForm'
import { isComplete, loadProfile } from './profileData'
import styles from './student.module.scss'

const CLOSED_TITLES = {
  not_yet_open: 'Registration has not opened yet',
  full: 'This event is full',
  closed: 'Registration is closed',
  open: '',
}

export default function RegisterEvent() {
  const { eventId = '' } = useParams()
  return <Register key={eventId} eventId={eventId} />
}

function Register({ eventId }: { eventId: string }) {
  const event = useQuery(`events/${eventId}`, () => api.get<EventDetail>(`/events/${eventId}`))
  const profile = useQuery('me/profile', loadProfile)
  const [done, setDone] = useState<Registration | null>(null)

  if (done) return <Success registration={done} />
  if (event.error?.status === 404) {
    return <EmptyState title="This event could not be found" body="It may have been removed or is not published." action={<ButtonLink to="/events">Browse events</ButtonLink>} />
  }
  if (event.error) return <ErrorState error={event.error} onRetry={event.reload} />
  if (profile.error) return <ErrorState error={profile.error} onRetry={profile.reload} />
  if (!event.data || profile.data === undefined) return <div className={styles.narrow}><Skeleton height={120} /><Skeleton height={320} /></div>

  const detail = event.data
  return (
    <div className={styles.narrow}>
      <header className={styles.head}><h1>Register for {detail.title}</h1></header>
      <Card className={styles.summary}>
        {detail.poster && <img src={mediaUrl(detail.poster.thumbUrl)} alt={detail.poster.altText ?? ''} />}
        <dl className={styles.facts}>
          <div><dt>When</dt><dd>{formatRange(detail.startsAt, detail.endsAt)}</dd></div>
          <div><dt>Venue</dt><dd>{detail.venue ?? 'To be announced'}</dd></div>
          <div><dt>Department</dt><dd>{detail.department.name}</dd></div>
          <div><dt>Registration</dt><dd><StatusBadge status={detail.registrationStatus} /></dd></div>
          {detail.registrationStatus === 'open' && <div><dt>Seats left</dt><dd>{detail.seatsLeft} of {detail.capacity}</dd></div>}
          {detail.registrationStatus === 'open' && <div><dt>Closes</dt><dd>{formatDateTime(detail.regClosesAt)}</dd></div>}
        </dl>
      </Card>
      {detail.registrationStatus !== 'open' ? (
        <EmptyState
          title={CLOSED_TITLES[detail.registrationStatus]}
          body={detail.registrationStatus === 'not_yet_open' ? `It opens on ${formatDateTime(detail.regOpensAt)}.` : detail.registrationStatus === 'full' ? 'A place may open up if someone cancels.' : undefined}
          action={<ButtonLink to="/events">Browse events</ButtonLink>}
        />
      ) : !isComplete(profile.data) ? (
        <Card>
          <div className={styles.head}>
            <h2>First, complete your profile</h2>
            <p>You only do this once. Then you can finish registering.</p>
          </div>
          <ProfileForm profile={profile.data} saveLabel="Save and continue" onSaved={profile.reload} />
        </Card>
      ) : (
        <RegistrationForm event={detail} onDone={setDone} onRefresh={event.reload} />
      )}
    </div>
  )
}

function RegistrationForm({ event, onDone, onRefresh }: { event: EventDetail; onDone: (registration: Registration) => void; onRefresh: () => void }) {
  const form = useQuery(`events/${event.id}/form`, () => api.get<EventForm>(`/events/${event.id}/form`))
  // One key for this visit: a retry after a lost reply finds the first registration instead of making another.
  const [idempotencyKey] = useState(() => crypto.randomUUID())
  const isTeam = event.participation === 'team'
  const smallest = Math.max(0, event.teamMin - 1)
  const largest = Math.max(0, event.teamMax - 1)
  const [answers, setAnswers] = useState<Answers>({})
  const [teamName, setTeamName] = useState('')
  const [members, setMembers] = useState<{ id: number; email: string }[]>(() => Array.from({ length: smallest }, (_, id) => ({ id, email: '' })))
  const nextMember = useRef(smallest)
  const [agreed, setAgreed] = useState(false)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [problem, setProblem] = useState<ApiError | null>(null)
  const [busy, setBusy] = useState(false)
  const [touched, setTouched] = useState(false)
  const [focusError, setFocusError] = useState(0)
  const formRef = useRef<HTMLFormElement>(null)
  const problemRef = useRef<HTMLDivElement>(null)
  const blocker = useUnsavedChanges(touched && !busy)

  useEffect(() => {
    if (focusError === 0) return
    const target = formRef.current?.querySelector<HTMLElement>('[aria-invalid="true"]') ?? problemRef.current
    target?.focus()
  }, [focusError])

  if (form.error) return <ErrorState error={form.error} onRetry={form.reload} />
  if (!form.data) return <Skeleton height={320} />
  const { fields, versionId } = form.data

  function edit(name: string, change: () => void) {
    change()
    setTouched(true)
    setErrors(({ [name]: _removed, ...rest }) => rest)
  }

  function validate(): Record<string, string> {
    const found: Record<string, string> = {}
    for (const [key, message] of Object.entries(checkAnswers(fields, answers))) found[`answers.${key}`] = message
    if (isTeam) {
      if (teamName.trim().length < 2) found['team.name'] = 'Enter a team name.'
      members.forEach((member, index) => {
        const email = member.email.trim().toLowerCase()
        if (!/^[^\s@]+@rmkcet\.ac\.in$/.test(email)) found[`team.memberEmails.${index}`] = 'Enter a college email that ends in @rmkcet.ac.in.'
        else if (members.findIndex((other) => other.email.trim().toLowerCase() === email) < index) found[`team.memberEmails.${index}`] = 'This email is already in the team.'
      })
    }
    if (!agreed) found.agreed = 'Tick this box to register.'
    return found
  }

  async function submit(submitted: FormEvent) {
    submitted.preventDefault()
    setProblem(null)
    const found = validate()
    setErrors(found)
    if (Object.keys(found).length > 0) {
      setFocusError((count) => count + 1)
      return
    }
    setBusy(true)
    try {
      const registration = await api.post<Registration>(
        `/events/${event.id}/registrations`,
        {
          formVersionId: versionId,
          answers: toPayload(fields, answers),
          ...(isTeam && { team: { name: teamName.trim(), memberEmails: members.map((member) => member.email.trim().toLowerCase()) } }),
        },
        { 'Idempotency-Key': idempotencyKey },
      )
      onDone(registration)
    } catch (error) {
      const failure = error instanceof ApiError ? error : new ApiError(0, 'unexpected', errorText(error))
      setErrors(failure.code === 'team_name_taken' ? { 'team.name': failure.message } : fieldErrors(failure))
      setProblem(failure)
      setFocusError((count) => count + 1)
      if (failure.code === 'form_changed') form.reload()
      setBusy(false)
    }
  }

  const answerErrors = Object.fromEntries(
    Object.entries(errors).filter(([name]) => name.startsWith('answers.')).map(([name, message]) => [name.slice(8), message]),
  )
  const known = new Set([...fields.map((field) => `answers.${field.key}`), ...(isTeam ? ['team.name', ...members.map((_, index) => `team.memberEmails.${index}`)] : []), 'agreed'])
  const otherErrors = Object.entries(errors).filter(([name]) => !known.has(name))

  return (
    <form ref={formRef} className={styles.stack} onSubmit={submit} noValidate>
      {problem && (
        <div ref={problemRef} className={styles.problem} role="alert" tabIndex={-1}>
          <strong>{problem.message}</strong>
          {otherErrors.map(([name, message]) => <p key={name}>{message}</p>)}
          {(problem.status === 0 || problem.status >= 500) && <p>Your answers are still here. Trying again will not register you twice.</p>}
          {problem.code === 'already_registered' && <div><ButtonLink variant="secondary" size="sm" to="/student/dashboard" state={{ saved: true }}>View my registrations</ButtonLink></div>}
          {problem.code === 'profile_incomplete' && <div><ButtonLink variant="secondary" size="sm" to="/student/profile">Complete profile</ButtonLink></div>}
          {['event_full', 'registration_closed', 'registration_not_open'].includes(problem.code) && <div><Button variant="secondary" size="sm" onClick={onRefresh}>Check seats again</Button></div>}
        </div>
      )}
      {fields.length > 0 && (
        <Card className={styles.stack}>
          <h2>Your answers</h2>
          <DynamicForm
            name="register"
            fields={fields}
            answers={answers}
            errors={answerErrors}
            onChange={(key, value) => edit(`answers.${key}`, () => setAnswers((current) => ({ ...current, [key]: value })))}
            onBlur={(field) => {
              const message = answers[field.key] ? checkAnswer(field, answers[field.key]) : null
              if (message) setErrors((current) => ({ ...current, [`answers.${field.key}`]: message }))
            }}
          />
        </Card>
      )}
      {isTeam && (
        <Card className={styles.stack}>
          <div>
            <h2>Your team</h2>
            <p className={styles.muted}>
              {event.teamMin === event.teamMax ? `Teams have ${event.teamMin} people` : `Teams have ${event.teamMin} to ${event.teamMax} people`}, including you.
              Each member needs a verified account and a completed profile here.
            </p>
          </div>
          <Field label="Team name" error={errors['team.name']} required>
            <Input value={teamName} maxLength={80} onChange={(change) => edit('team.name', () => setTeamName(change.target.value))} />
          </Field>
          {members.map((member, index) => (
            <div key={member.id} className={styles.memberRow}>
              <Field label={`Member ${index + 2} college email`} error={errors[`team.memberEmails.${index}`]} required>
                <Input
                  type="email"
                  autoComplete="off"
                  value={member.email}
                  onChange={(change) => edit(`team.memberEmails.${index}`, () => setMembers((all) => all.map((item) => (item.id === member.id ? { ...item, email: change.target.value } : item))))}
                />
              </Field>
              {members.length > smallest && (
                <IconButton label={`Remove member ${index + 2}`} onClick={() => {
                  setErrors({})
                  setMembers((all) => all.filter((item) => item.id !== member.id))
                }}><CloseIcon /></IconButton>
              )}
            </div>
          ))}
          {members.length < largest && (
            <div><Button variant="secondary" onClick={() => setMembers((all) => [...all, { id: nextMember.current++, email: '' }])}>Add a member</Button></div>
          )}
        </Card>
      )}
      <Card className={styles.stack}>
        {event.instructions && <div><h2>Before you register</h2><p className={styles.preLine}>{event.instructions}</p></div>}
        <Field label="Consent" error={errors.agreed} required group>
          <Checkbox
            label="My details are correct, and event staff may use them to run this event."
            checked={agreed}
            aria-invalid={!!errors.agreed || undefined}
            onChange={(change) => edit('agreed', () => setAgreed(change.target.checked))}
          />
        </Field>
        <div className={styles.actions}>
          <Button type="submit" size="lg" loading={busy}>{isTeam ? 'Register team' : 'Register'}</Button>
          <ButtonLink variant="ghost" to={`/events/${event.id}`}>Back to event</ButtonLink>
        </div>
      </Card>
      <LeaveDialog blocker={blocker} what="this registration" />
    </form>
  )
}

function Success({ registration }: { registration: Registration }) {
  const toast = useToast()
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => heading.current?.focus(), [])
  const { event } = registration
  return (
    <div className={styles.narrow}>
      <Card className={styles.success}>
        <h1 ref={heading} tabIndex={-1}>You are registered</h1>
        <p>Your place at <Link to={`/events/${event.id}`}>{event.title}</Link> is confirmed.</p>
        <div>
          <p className={styles.muted}>Registration code</p>
          <p className={styles.bigCode}>{registration.code}</p>
          <p className={styles.muted}>Show this code at the event.</p>
        </div>
        <dl className={styles.facts}>
          <div><dt>When</dt><dd>{formatRange(event.startsAt, event.endsAt)}</dd></div>
          <div><dt>Venue</dt><dd>{event.venue ?? 'To be announced'}</dd></div>
          {registration.team && <div><dt>Team</dt><dd>{registration.team.name}</dd></div>}
        </dl>
        <div className={styles.actions}>
          <ButtonLink to="/student/dashboard">View my registrations</ButtonLink>
          <Button variant="secondary" onClick={() => download(`/me/registrations/${registration.id}/calendar.ics`, `${registration.code}.ics`).catch((error) => toast(errorText(error), 'error'))}>Add to calendar</Button>
        </div>
      </Card>
    </div>
  )
}
