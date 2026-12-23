import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link } from 'react-router'
import { z } from 'zod'
import { signUpStudent, usingMocks } from '../../auth/catalyst'
import { COLLEGE_EMAIL_MESSAGE, isCollegeEmail } from '../../auth/collegeEmail'
import { Button, Field, Input, Tabs } from '../../components/ui'
import { SignInPanel } from './SignInPanel'
import styles from './auth.module.scss'

const name = (label: string) => z.string().trim().min(1, `Enter your ${label}.`).max(60, `Keep your ${label} under 60 characters.`)
const schema = z.object({
  firstName: name('first name'),
  lastName: name('last name'),
  email: z.string().trim().toLowerCase().refine(isCollegeEmail, COLLEGE_EMAIL_MESSAGE),
})
type Person = z.infer<typeof schema>

export function StudentLogin() {
  const [view, setView] = useState('sign-in')
  return (
    <div className={styles.student}>
      <title>Student Login | RMKCET Event Hub</title>
      <div className={styles.intro}>
        <h1>Student Login</h1>
        <p>Register for events, see your registrations and collect certificates.</p>
        <p>Use your official @rmkcet.ac.in email address. New here? Create an account first; Catalyst then emails you a link to set your password.</p>
      </div>
      <div className={styles.panel}>
        <Tabs label="Student account" tabs={[{ id: 'sign-in', label: 'Sign in' }, { id: 'sign-up', label: 'Create account' }]} value={view} onChange={setView} />
        {/* Both stay mounted so the sign-in frame and typed details survive switching. */}
        <div hidden={view !== 'sign-in'}>
          <SignInPanel loginPath="/student/login" home="/student" portalName="the student portal" />
        </div>
        <div hidden={view !== 'sign-up'}><SignUpForm onSignIn={() => setView('sign-in')} /></div>
      </div>
    </div>
  )
}

function SignUpForm({ onSignIn }: { onSignIn: () => void }) {
  const [sentTo, setSentTo] = useState<string | null>(null)
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<Person>({
    resolver: zodResolver(schema),
    mode: 'onTouched',
    defaultValues: { firstName: '', lastName: '', email: '' },
  })

  async function createAccount(person: Person) {
    try {
      await signUpStudent(person)
      setSentTo(person.email)
    } catch {
      setError('root', { message: 'The account was not created. If you already have one, sign in or reset your password there. Otherwise wait a moment and try again.' })
    }
  }

  if (sentTo) {
    return (
      <div className={styles.signedIn} role="status">
        <h2>Check your email</h2>
        <p>{usingMocks ? 'Sample data mode: no email was sent. The hosted site sends a verification link to' : 'A verification link was sent to'} <strong>{sentTo}</strong>. Open it to set your password, then sign in here.</p>
        <Button onClick={onSignIn}>Go to sign in</Button>
      </div>
    )
  }
  return (
    <form className={styles.form} onSubmit={handleSubmit(createAccount)} noValidate>
      <Field label="First name" required error={errors.firstName?.message}><Input autoComplete="given-name" {...register('firstName')} /></Field>
      <Field label="Last name" required error={errors.lastName?.message}><Input autoComplete="family-name" {...register('lastName')} /></Field>
      <Field label="College email" required hint="Ends with @rmkcet.ac.in" error={errors.email?.message}>
        <Input type="email" autoComplete="email" autoCapitalize="none" spellCheck={false} {...register('email')} />
      </Field>
      {errors.root && <p className={styles.formError} role="alert">{errors.root.message}</p>}
      <Button type="submit" loading={isSubmitting}>Create account</Button>
      <p className={styles.small}>See the draft <Link to="/privacy">privacy</Link> and <Link to="/terms">terms</Link> pages.</p>
    </form>
  )
}
