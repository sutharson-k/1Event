import { Checkbox, Field, Input, Select, Textarea } from '../../components/ui'
import type { Field as FormField } from '../../types/api'
import type { Answer, Answers } from './answers'
import styles from './student.module.scss'

type Props = {
  fields: FormField[]
  answers: Answers
  errors: Record<string, string>
  onChange: (key: string, value: Answer) => void
  onBlur?: (field: FormField) => void
  /** Keeps radio names apart when two forms are on one page. */
  name: string
}

/** Draws the questions of one published form version. */
export function DynamicForm({ fields, answers, errors, onChange, onBlur, name }: Props) {
  return (
    <div className={styles.formStack}>
      {fields.map((field) => {
        const value = answers[field.key]
        const error = errors[field.key]
        const text = typeof value === 'string' || typeof value === 'number' ? String(value) : ''
        const blur = () => onBlur?.(field)
        const labels = { label: field.label, hint: field.help, error, required: field.required }

        if (field.type === 'consent' || (field.type === 'checkbox' && !field.options?.length)) {
          return (
            <Field key={field.key} {...labels} group>
              <Checkbox label={field.type === 'consent' ? 'I agree' : 'Yes'} checked={value === true} aria-invalid={!!error || undefined} onChange={(event) => onChange(field.key, event.target.checked)} />
            </Field>
          )
        }
        if (field.type === 'radio') {
          return (
            <Field key={field.key} {...labels} group>
              {field.options?.map((option) => (
                <label key={option} className={styles.choice}>
                  <input type="radio" name={`${name}-${field.key}`} checked={value === option} aria-invalid={!!error || undefined} onChange={() => onChange(field.key, option)} />
                  <span>{option}</span>
                </label>
              ))}
            </Field>
          )
        }
        if (field.type === 'checkbox') {
          const chosen = Array.isArray(value) ? value : []
          return (
            <Field key={field.key} {...labels} group>
              {field.options?.map((option) => (
                <Checkbox
                  key={option}
                  className={styles.block}
                  label={option}
                  checked={chosen.includes(option)}
                  aria-invalid={!!error || undefined}
                  onChange={(event) => onChange(field.key, event.target.checked ? [...chosen, option] : chosen.filter((item) => item !== option))}
                />
              ))}
            </Field>
          )
        }
        return (
          <Field key={field.key} {...labels}>
            {field.type === 'dropdown' ? (
              <Select value={text} onChange={(event) => onChange(field.key, event.target.value)} onBlur={blur}>
                <option value="">Choose an option</option>
                {field.options?.map((option) => <option key={option}>{option}</option>)}
              </Select>
            ) : field.type === 'long_text' ? (
              <Textarea value={text} maxLength={field.maxLength ?? 2000} onChange={(event) => onChange(field.key, event.target.value)} onBlur={blur} />
            ) : (
              <Input
                type={field.type === 'number' ? 'number' : field.type === 'date' ? 'date' : 'text'}
                value={text}
                step={field.type === 'number' ? 'any' : undefined}
                min={field.min ?? undefined}
                max={field.max ?? undefined}
                maxLength={field.type === 'short_text' ? field.maxLength ?? 200 : undefined}
                onChange={(event) => onChange(field.key, event.target.value)}
                onBlur={blur}
              />
            )}
          </Field>
        )
      })}
    </div>
  )
}
