import type { Field } from '../../types/api'

export type Answer = string | number | boolean | string[]
export type Answers = Record<string, Answer | undefined>

const isEmpty = (value: Answer | undefined) =>
  value === undefined || value === '' || value === false || (Array.isArray(value) && value.length === 0)

/** The same rules the server applies, so most mistakes are caught before sending. */
export function checkAnswer(field: Field, value: Answer | undefined): string | null {
  if (isEmpty(value)) {
    if (!field.required) return null
    if (field.type === 'consent') return 'Tick this box to continue.'
    if (field.type === 'dropdown' || field.type === 'radio') return 'Choose an option.'
    if (field.type === 'checkbox') return field.options?.length ? 'Choose at least one option.' : 'Tick this box to continue.'
    return 'This is required.'
  }
  if (field.type === 'number') {
    const number = Number(value)
    if (!Number.isFinite(number)) return 'Enter a number.'
    if (field.min != null && number < field.min) return `Enter ${field.min} or more.`
    if (field.max != null && number > field.max) return `Enter ${field.max} or less.`
  }
  if (typeof value === 'string' && field.maxLength != null && value.length > field.maxLength) {
    return `Use ${field.maxLength} characters or fewer.`
  }
  return null
}

export function checkAnswers(fields: Field[], answers: Answers): Record<string, string> {
  const errors: Record<string, string> = {}
  for (const field of fields) {
    const message = checkAnswer(field, answers[field.key])
    if (message) errors[field.key] = message
  }
  return errors
}

/** Drops empty answers and turns number text into numbers. */
export function toPayload(fields: Field[], answers: Answers): Record<string, Answer> {
  const payload: Record<string, Answer> = {}
  for (const field of fields) {
    const value = answers[field.key]
    if (value === undefined || isEmpty(value)) continue
    payload[field.key] = field.type === 'number' ? Number(value) : value
  }
  return payload
}
