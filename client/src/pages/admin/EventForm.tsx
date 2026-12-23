import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect, useId, type ReactNode } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { Button, Checkbox, Field, Input, Select, Textarea, useToast } from '../../components/ui'
import type { Department, StaffEvent } from '../../types/api'
import { LeaveDialog } from '../student/LeaveDialog'
import { errorText, fieldErrors, useUnsavedChanges } from '../student/lib'
import { plain } from './context'
import { CATEGORIES, eventSchema, toBody, toValues, type EventValues } from './eventSchema'
import styles from './shared/shared.module.scss'

type Props = {
  event: StaffEvent | null
  /** Departments this person may put the event in. */
  targets: Department[]
  /** Every active department, for eligibility. */
  departments: Department[]
  canFeature: boolean
  readOnly?: boolean
  saveLabel: string
  /** Sends the event and returns the saved one. */
  onSave: (body: ReturnType<typeof toBody>) => Promise<StaffEvent>
  onSaved: (event: StaffEvent) => void
  onDirtyChange?: (dirty: boolean) => void
  /** Extra sections, such as the poster of a new event. */
  children?: ReactNode
  extraDirty?: boolean
}

export function EventForm({ event, targets, departments, canFeature, readOnly, saveLabel, onSave, onSaved, onDirtyChange, children, extraDirty = false }: Props) {
  const toast = useToast()
  const { register, handleSubmit, control, reset, setError, setFocus, formState: { errors, isDirty, isSubmitting } } = useForm<EventValues>({
    resolver: zodResolver(eventSchema),
    defaultValues: toValues(event, targets.length === 1 ? targets[0].id : ''),
    mode: 'onBlur',
    reValidateMode: 'onChange',
  })
  const blocker = useUnsavedChanges((isDirty || extraDirty) && !readOnly)
  const team = useWatch({ control, name: 'participation' }) === 'team'
  const problems = Object.keys(errors).length

  async function save(values: EventValues) {
    try {
      const saved = await onSave(toBody(values, canFeature))
      reset(toValues(saved))
      onSaved(saved)
    } catch (error) {
      const renamed: Record<string, string> = { eligibility: 'eligibleDepartments', 'eligibility.departmentIds': 'eligibleDepartments', 'eligibility.years': 'eligibleYears' }
      const known = Object.entries(fieldErrors(error))
        .map(([name, message]) => [renamed[name] ?? name, message] as const)
        .filter(([name]) => name in values) as [keyof EventValues, string][]
      for (const [name, message] of known) setError(name, { message })
      if (known.length) setFocus(known[0][0])
      else toast(errorText(error), 'error')
    }
  }

  useEffect(() => onDirtyChange?.(isDirty), [isDirty, onDirtyChange])
  const message = (name: keyof EventValues) => errors[name]?.message

  return (
    <form className={styles.page} onSubmit={handleSubmit(save)} noValidate>
      <fieldset className={styles.plainSet} disabled={readOnly}>
        <Section title="Basics">
          <Field label="Title" error={message('title')} required><Input {...register('title')} /></Field>
          <div className={styles.columns}>
            <Field label="Department" error={message('departmentId')} required>
              <Select {...register('departmentId')}>
                <option value="">Choose a department</option>
                {targets.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </Select>
            </Field>
            <Field label="Category" error={message('category')} required>
              <Select {...register('category')}>
                <option value="">Choose a category</option>
                {CATEGORIES.map((item) => <option key={item} value={item}>{plain(item)}</option>)}
              </Select>
            </Field>
            <Field label="Event type" hint="Optional. For example: technical, non-technical." error={message('eventType')}><Input {...register('eventType')} /></Field>
          </div>
          <Field label="Description" error={message('description')}><Textarea rows={7} {...register('description')} /></Field>
        </Section>

        <Section title="Time and place" note="All times are India time (Asia/Kolkata).">
          <div className={styles.columns}>
            <Field label="Starts" error={message('startsAt')} required><Input type="datetime-local" {...register('startsAt')} /></Field>
            <Field label="Ends" error={message('endsAt')} required><Input type="datetime-local" {...register('endsAt')} /></Field>
          </div>
          <div className={styles.columns}>
            <Field label="Venue" error={message('venue')}><Input {...register('venue')} /></Field>
            <Field label="Meeting link" hint="Only registered students see this." error={message('meetingLink')}><Input type="url" {...register('meetingLink')} /></Field>
          </div>
        </Section>

        <Section title="Registration">
          <div className={styles.columns}>
            <Field label="Registration opens" error={message('regOpensAt')} required><Input type="datetime-local" {...register('regOpensAt')} /></Field>
            <Field label="Registration closes" error={message('regClosesAt')} required><Input type="datetime-local" {...register('regClosesAt')} /></Field>
            <Field label="Students can cancel until" hint="Leave empty to allow it until the event starts." error={message('cancelUntil')}><Input type="datetime-local" {...register('cancelUntil')} /></Field>
          </div>
          <div className={styles.columns}>
            <Field label="Seats" hint={event ? `${event.registeredCount} registered so far.` : 'Each team member uses one seat.'} error={message('capacity')} required><Input type="number" min={1} inputMode="numeric" {...register('capacity')} /></Field>
            <Field label="Participation" error={message('participation')} required>
              <Select {...register('participation')}>
                <option value="individual">Individual</option>
                <option value="team">Team</option>
              </Select>
            </Field>
            {team && <Field label="Smallest team" error={message('teamMin')} required><Input type="number" min={1} inputMode="numeric" {...register('teamMin')} /></Field>}
            {team && <Field label="Largest team" error={message('teamMax')} required><Input type="number" min={2} inputMode="numeric" {...register('teamMax')} /></Field>}
          </div>
        </Section>

        <Section title="Who can register" note="Leave a group empty to allow everyone.">
          <Field label="Departments" error={message('eligibleDepartments')} group>
            <div className={styles.checks}>
              {departments.map((item) => <Checkbox key={item.id} label={item.name} value={item.id} {...register('eligibleDepartments')} />)}
            </div>
          </Field>
          <Field label="Years" error={message('eligibleYears')} group>
            <div className={styles.checks}>
              {['1', '2', '3', '4', '5'].map((year) => <Checkbox key={year} label={`Year ${year}`} value={year} {...register('eligibleYears')} />)}
            </div>
          </Field>
        </Section>

        <Section title="Details for students">
          <Field label="Contact" hint="Shown on the public event page." error={message('contact')}><Textarea rows={2} {...register('contact')} /></Field>
          <Field label="Instructions" hint="What to bring, rules and reporting time." error={message('instructions')}><Textarea rows={5} {...register('instructions')} /></Field>
          <div className={styles.checks}>
            <Checkbox label="This event gives certificates" {...register('certificateEnabled')} />
            {canFeature && <Checkbox label="Feature this event on the home page" {...register('featured')} />}
          </div>
        </Section>
        {children}
      </fieldset>
      {!readOnly && (
        <div className={styles.saveBar}>
          <Button type="submit" loading={isSubmitting}>{saveLabel}</Button>
          <span role="status">
            {problems > 0 ? `${problems} ${problems === 1 ? 'field needs' : 'fields need'} attention` : isDirty || extraDirty ? 'Changes not saved' : ''}
          </span>
        </div>
      )}
      <LeaveDialog blocker={blocker} what="this event" />
    </form>
  )
}

function Section({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  const id = useId()
  return (
    <section className={styles.section} aria-labelledby={id}>
      <div>
        <h2 id={id}>{title}</h2>
        {note && <p className={styles.muted}>{note}</p>}
      </div>
      <div className={styles.sectionBody}>{children}</div>
    </section>
  )
}
