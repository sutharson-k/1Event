import { useId, useState } from 'react'
import { Button, Checkbox, EmptyState, ErrorState, Field, IconButton, Input, Select, Skeleton, Textarea, useToast } from '../../components/ui'
import { api } from '../../services/api'
import { useQuery } from '../../services/useQuery'
import type { FieldType, Field as FormField, StaffEvent } from '../../types/api'
import type { Answers } from '../student/answers'
import { DynamicForm } from '../student/DynamicForm'
import { LeaveDialog } from '../student/LeaveDialog'
import { errorText, fieldErrors, useUnsavedChanges } from '../student/lib'
import { ConfirmDialog } from './shared/ConfirmDialog'
import { EventScope } from './shared/EventScope'
import { Icon } from './shared/Icon'
import styles from './shared/shared.module.scss'
import { SortableList } from './shared/SortableList'
import type { FormDraft } from './types'

const TYPES: Record<FieldType, string> = {
  short_text: 'Short text',
  long_text: 'Long text',
  number: 'Number',
  dropdown: 'Dropdown',
  radio: 'One choice',
  checkbox: 'Several choices',
  date: 'Date',
  consent: 'Consent',
}
const hasOptions = (type: FieldType) => type === 'dropdown' || type === 'radio' || type === 'checkbox'
const newKey = () => `q_${crypto.randomUUID().slice(0, 8)}`
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)

export default function FormBuilder() {
  return (
    <EventScope title="Form Builder" body="Build the questions students answer when they register." action="view">
      {(event) => <Loader event={event} />}
    </EventScope>
  )
}

function Loader({ event }: { event: StaffEvent }) {
  const form = useQuery(`admin/form/${event.id}`, () => api.get<FormDraft>(`/admin/events/${event.id}/form`))
  if (form.error) return <ErrorState error={form.error} onRetry={form.reload} />
  if (!form.data) return <Skeleton height={360} />
  return <Builder event={event} initial={form.data} />
}

/** Removes settings that do not belong to the field's type, and blank options. */
function clean(field: FormField): FormField {
  const { key, type, label, help, required, options, min, max, maxLength } = field
  return {
    key,
    type,
    label: label.trim(),
    required,
    ...(help?.trim() && { help: help.trim() }),
    ...(hasOptions(type) && { options: (options ?? []).map((option) => option.trim()).filter(Boolean) }),
    ...(type === 'number' && min != null && { min }),
    ...(type === 'number' && max != null && { max }),
    ...((type === 'short_text' || type === 'long_text') && maxLength != null && { maxLength }),
  }
}

function check(fields: FormField[]): Record<string, string> {
  const errors: Record<string, string> = {}
  fields.forEach((field, index) => {
    if (!field.label.trim()) errors[`${index}.label`] = 'Enter the question.'
    const options = clean(field).options
    if (options && options.length === 0) errors[`${index}.options`] = 'Add at least one option.'
    else if (options && new Set(options).size !== options.length) errors[`${index}.options`] = 'Each option must be different.'
    if (field.type === 'number' && field.min != null && field.max != null && field.min > field.max) errors[`${index}.max`] = 'The largest value is below the smallest.'
  })
  return errors
}

function Builder({ event, initial }: { event: StaffEvent; initial: FormDraft }) {
  const toast = useToast()
  const [saved, setSaved] = useState(initial)
  const [fields, setFields] = useState(initial.fields)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const [publishing, setPublishing] = useState(false)
  const [answers, setAnswers] = useState<Answers>({})
  const editable = event.allowed.includes('edit')
  const dirty = !same(fields.map(clean), saved.fields.map(clean))
  const blocker = useUnsavedChanges(dirty)

  function change(index: number, patch: Partial<FormField>) {
    setFields((all) => all.map((field, position) => (position === index ? { ...field, ...patch } : field)))
    setErrors({})
  }

  async function save(): Promise<FormDraft | null> {
    const found = check(fields)
    setErrors(found)
    if (Object.keys(found).length > 0) {
      toast('Some questions need attention.', 'error')
      return null
    }
    try {
      const result = await api.put<FormDraft>(`/admin/events/${event.id}/form`, { fields: fields.map(clean) })
      setSaved(result)
      setFields(result.fields)
      return result
    } catch (error) {
      const server = fieldErrors(error, 'fields.')
      setErrors(server)
      toast(Object.values(server)[0] ?? errorText(error), 'error')
      return null
    }
  }

  async function saveDraft() {
    setBusy(true)
    if (await save()) toast('Draft saved.', 'success')
    setBusy(false)
  }

  async function publish() {
    if (dirty && !(await save())) return
    try {
      const result = await api.post<FormDraft>(`/admin/events/${event.id}/form/publish`)
      setSaved(result)
      setFields(result.fields)
      toast(result.versionNumber ? `Version ${result.versionNumber} published.` : 'Form published with no questions.', 'success')
    } catch (error) {
      setErrors(fieldErrors(error, 'fields.'))
      throw error
    }
  }

  return (
    <div className={styles.builder}>
      <section className={styles.stack} aria-labelledby="questions">
        <div className={styles.pageHead}>
          <div>
            <h2 id="questions">Questions for {event.title}</h2>
            <p>
              {saved.versionNumber ? `Version ${saved.versionNumber} is live.` : 'No form is published. Students register without extra questions.'}
              {(dirty || saved.hasUnpublishedChanges) && ' You have changes that are not published.'}
            </p>
          </div>
        </div>
        {!editable && <p className={styles.notice}>You can view this form, but you cannot edit it while the event is in its current state.</p>}
        {fields.length === 0 && <EmptyState title="No questions yet" body="Name, register number, department, year and section already come from each student's profile." />}
        <fieldset className={styles.plainSet} disabled={!editable} hidden={fields.length === 0}>
          <SortableList
            label="Questions"
            items={fields}
            itemKey={(field) => field.key}
            itemLabel={(field) => field.label || 'Untitled question'}
            disabled={!editable}
            onReorder={(next) => { setFields(next); setErrors({}) }}
          >
            {(field, index) => (
              <FieldEditor
                field={field}
                index={index}
                errors={errors}
                onChange={(patch) => change(index, patch)}
                onRemove={() => { setFields((all) => all.filter((_, position) => position !== index)); setErrors({}) }}
              />
            )}
          </SortableList>
        </fieldset>
        {editable && (
          <>
            <div>
              <Button variant="secondary" disabled={fields.length >= 50} onClick={() => setFields((all) => [...all, { key: newKey(), type: 'short_text', label: '', required: false }])}>Add question</Button>
            </div>
            <div className={styles.saveBar}>
              <Button variant="secondary" loading={busy} disabled={!dirty} onClick={saveDraft}>Save draft</Button>
              <Button disabled={!dirty && !saved.hasUnpublishedChanges} onClick={() => setPublishing(true)}>Publish form</Button>
              <span role="status">{dirty ? 'Changes not saved' : saved.updatedAt ? 'Draft saved' : ''}</span>
            </div>
          </>
        )}
      </section>

      <aside className={styles.preview} aria-labelledby="preview">
        <h2 id="preview">Preview</h2>
        <p className={styles.muted}>What students see. Nothing you enter here is saved.</p>
        {fields.length === 0
          ? <p className={styles.muted}>Add a question to see it here.</p>
          : <DynamicForm name="preview" fields={fields.map((field) => ({ ...clean(field), label: field.label.trim() || 'Untitled question' }))} answers={answers} errors={{}} onChange={(key, value) => setAnswers((all) => ({ ...all, [key]: value }))} />}
      </aside>

      {publishing && (
        <ConfirmDialog title="Publish this form?" confirmLabel="Publish form" onConfirm={publish} onClose={() => setPublishing(false)}>
          <p>New registrations for <strong>{event.title}</strong> will use this version. Existing responses keep the version they were given on.</p>
        </ConfirmDialog>
      )}
      <LeaveDialog blocker={blocker} what="this form" />
    </div>
  )
}

type EditorProps = { field: FormField; index: number; errors: Record<string, string>; onChange: (patch: Partial<FormField>) => void; onRemove: () => void }

function FieldEditor({ field, index, errors, onChange, onRemove }: EditorProps) {
  const id = useId()
  const error = (name: string) => errors[`${index}.${name}`]
  const number = (text: string) => (text === '' || Number.isNaN(Number(text)) ? undefined : Number(text))
  return (
    <div className={styles.stackTight} role="group" aria-labelledby={id}>
      <div className={styles.questionHead}>
        <h3 id={id}>Question {index + 1}</h3>
        <IconButton label={`Remove ${field.label || `question ${index + 1}`}`} onClick={onRemove}><Icon name="remove" /></IconButton>
      </div>
      {errors[index] && <p className={styles.errorText} role="alert">{errors[index]}</p>}
      <div className={styles.columns}>
        <Field label="Question" error={error('label')} required><Input value={field.label} maxLength={200} onChange={(change) => onChange({ label: change.target.value })} /></Field>
        <Field label="Answer type" error={error('type') ?? error('key')}>
          {/* A published key keeps its type for good, so changing the type starts a new key. */}
          <Select value={field.type} onChange={(change) => onChange({ type: change.target.value as FieldType, key: newKey() })}>
            {Object.entries(TYPES).map(([type, label]) => <option key={type} value={type}>{label}</option>)}
          </Select>
        </Field>
      </div>
      <Field label="Help text" error={error('help')}><Input value={field.help ?? ''} maxLength={500} onChange={(change) => onChange({ help: change.target.value })} /></Field>
      {hasOptions(field.type) && (
        <Field label="Options" hint="One on each line, up to 50." error={error('options')} required>
          <Textarea rows={4} value={(field.options ?? []).join('\n')} onChange={(change) => onChange({ options: change.target.value.split('\n') })} />
        </Field>
      )}
      {field.type === 'number' && (
        <div className={styles.columns}>
          <Field label="Smallest value" error={error('min')}><Input type="number" step="any" value={field.min ?? ''} onChange={(change) => onChange({ min: number(change.target.value) })} /></Field>
          <Field label="Largest value" error={error('max')}><Input type="number" step="any" value={field.max ?? ''} onChange={(change) => onChange({ max: number(change.target.value) })} /></Field>
        </div>
      )}
      {(field.type === 'short_text' || field.type === 'long_text') && (
        <div className={styles.columns}>
          <Field label="Longest answer (characters)" hint={`Leave empty for ${field.type === 'short_text' ? 200 : '2,000'}.`} error={error('maxLength')}>
            <Input type="number" min={1} max={5000} value={field.maxLength ?? ''} onChange={(change) => onChange({ maxLength: number(change.target.value) })} />
          </Field>
        </div>
      )}
      <Checkbox label="Students must answer this" checked={field.required} onChange={(change) => onChange({ required: change.target.checked })} />
    </div>
  )
}
