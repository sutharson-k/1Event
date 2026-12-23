import { createContext, use, useId } from 'react'
import type { ComponentProps, ReactNode } from 'react'
import { Link } from 'react-router'
import styles from './controls.module.scss'

const join = (...names: (string | false | undefined)[]) => names.filter(Boolean).join(' ')

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'
type Size = 'sm' | 'md' | 'lg'
type Look = { variant?: Variant; size?: Size }

const look = ({ variant = 'primary', size = 'md' }: Look, className?: string) =>
  join(styles.button, styles[variant], styles[size], className)

export function Button({ variant, size, loading, className, children, disabled, type = 'button', ...rest }: ComponentProps<'button'> & Look & { loading?: boolean }) {
  return (
    <button {...rest} type={type} className={look({ variant, size }, className)} disabled={disabled || loading} aria-busy={loading || undefined}>
      {loading && <span className={styles.spinner} aria-hidden="true" />}
      {children}
    </button>
  )
}

/** A link that looks like a button. */
export function ButtonLink({ variant, size, className, ...rest }: ComponentProps<typeof Link> & Look) {
  return <Link {...rest} className={look({ variant, size }, className)} />
}

export function IconButton({ label, className, type = 'button', ...rest }: ComponentProps<'button'> & { label: string }) {
  return <button {...rest} type={type} className={join(styles.icon, className)} aria-label={label} title={label} />
}

type FieldState = { id: string; describedBy?: string; invalid: boolean; required?: boolean }
const FieldContext = createContext<FieldState | null>(null)

type FieldProps = {
  label: ReactNode
  hint?: ReactNode
  error?: string
  children: ReactNode
  /** Marks the field as optional or required in the label. */
  required?: boolean
  /** Use for radio or checkbox sets: renders a fieldset and legend. */
  group?: boolean
}

/** Labels the Input, Textarea or Select inside it and connects the hint and error. */
export function Field({ label, hint, error, children, required, group }: FieldProps) {
  const id = useId()
  const describedBy = join(!!hint && `${id}-hint`, !!error && `${id}-error`) || undefined
  const title = (
    <>
      {label}
      {required && <span className={styles.required}> (required)</span>}
    </>
  )
  const body = (
    <>
      {hint && <p id={`${id}-hint`} className={styles.hint}>{hint}</p>}
      {children}
      {error && <p id={`${id}-error`} className={styles.error} role="alert">{error}</p>}
    </>
  )
  if (group) {
    return (
      <fieldset className={styles.field} aria-describedby={describedBy}>
        <legend className={styles.label}>{title}</legend>
        {body}
      </fieldset>
    )
  }
  return (
    <FieldContext value={{ id, describedBy, invalid: !!error, required }}>
      <div className={styles.field}>
        <label className={styles.label} htmlFor={id}>{title}</label>
        {body}
      </div>
    </FieldContext>
  )
}

function useFieldProps() {
  const field = use(FieldContext)
  return field
    ? {
        id: field.id,
        'aria-describedby': field.describedBy,
        'aria-invalid': field.invalid || undefined,
        'aria-required': field.required || undefined,
      }
    : {}
}

export function Input({ className, ...rest }: ComponentProps<'input'>) {
  return <input {...useFieldProps()} {...rest} className={join(styles.control, className)} />
}

export function Textarea({ className, rows = 4, ...rest }: ComponentProps<'textarea'>) {
  return <textarea {...useFieldProps()} rows={rows} {...rest} className={join(styles.control, styles.textarea, className)} />
}

export function Select({ className, ...rest }: ComponentProps<'select'>) {
  return <select {...useFieldProps()} {...rest} className={join(styles.control, styles.select, className)} />
}

export function Checkbox({ label, className, ...rest }: Omit<ComponentProps<'input'>, 'type'> & { label: ReactNode }) {
  return (
    <label className={join(styles.checkbox, className)}>
      <input {...rest} type="checkbox" />
      <span>{label}</span>
    </label>
  )
}
