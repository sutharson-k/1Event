import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect } from 'react'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { Button, ErrorState, Field, Input, Select, Skeleton, useToast } from '../../components/ui'
import { api } from '../../services/api'
import { useQuery } from '../../services/useQuery'
import type { Department, List, Profile } from '../../types/api'
import { LeaveDialog } from './LeaveDialog'
import { errorText, fieldErrors, useUnsavedChanges } from './lib'
import styles from './student.module.scss'

const schema = z.object({
  fullName: z.string().trim().min(2, 'Enter your full name.').max(150, 'Use 150 characters or fewer.'),
  registerNumber: z.string().trim().regex(/^[A-Za-z0-9][A-Za-z0-9/-]{3,39}$/, 'Enter 4 to 40 letters or numbers. Dashes and slashes are fine.'),
  departmentId: z.string().min(1, 'Choose your department.'),
  studyYear: z.string().min(1, 'Choose your year.'),
  section: z.string().trim().regex(/^[A-Za-z0-9 -]{1,10}$/, 'Enter your section, such as A. Use 10 characters or fewer.'),
  mobile: z.string().trim().refine((value) => /^(\+?[0-9][0-9 -]{6,18})?$/.test(value), 'Enter a phone number, or leave this empty.'),
})
type Values = z.infer<typeof schema>

const toValues = (profile: Profile | null): Values => ({
  fullName: profile?.fullName ?? '',
  registerNumber: profile?.registerNumber ?? '',
  departmentId: profile?.departmentId ?? '',
  studyYear: profile?.studyYear ? String(profile.studyYear) : '',
  section: profile?.section ?? '',
  mobile: profile?.mobile ?? '',
})

export function ProfileForm({ profile, saveLabel, onSaved }: { profile: Profile | null; saveLabel: string; onSaved: (profile: Profile) => void }) {
  const toast = useToast()
  const departments = useQuery('departments', () => api.get<List<Department>>('/departments', { pageSize: 100 }))
  const { register, handleSubmit, reset, setValue, setError, formState: { errors, isSubmitting, isDirty } } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: toValues(profile),
    mode: 'onBlur',
    reValidateMode: 'onChange',
  })
  const blocker = useUnsavedChanges(isDirty && !isSubmitting)

  // The saved department can only be selected once its option exists.
  useEffect(() => {
    if (departments.data && profile?.departmentId) setValue('departmentId', profile.departmentId)
  }, [departments.data, profile?.departmentId, setValue])

  async function save(values: Values) {
    try {
      const saved = await api.put<Profile>('/me/profile', { ...values, studyYear: Number(values.studyYear), mobile: values.mobile || null })
      reset(toValues(saved))
      toast('Profile saved.', 'success')
      onSaved(saved)
    } catch (error) {
      const fields = Object.entries(fieldErrors(error)).filter(([name]) => name in schema.shape)
      for (const [name, message] of fields) setError(name as keyof Values, { message })
      if (fields.length === 0) toast(errorText(error), 'error')
    }
  }

  if (departments.error) return <ErrorState error={departments.error} onRetry={departments.reload} />
  if (!departments.data) return <Skeleton height={320} />
  return (
    <form className={styles.formStack} onSubmit={handleSubmit(save)} noValidate>
      <Field label="Full name" error={errors.fullName?.message} required>
        <Input autoComplete="name" {...register('fullName')} />
      </Field>
      <div className={styles.formRow}>
        <Field label="Register number" error={errors.registerNumber?.message} required>
          <Input autoComplete="off" {...register('registerNumber')} />
        </Field>
        <Field label="Department" error={errors.departmentId?.message} required>
          <Select {...register('departmentId')}>
            <option value="">Choose a department</option>
            {departments.data.items.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </Select>
        </Field>
      </div>
      <div className={styles.formRow}>
        <Field label="Year of study" error={errors.studyYear?.message} required>
          <Select {...register('studyYear')}>
            <option value="">Choose a year</option>
            {[1, 2, 3, 4, 5].map((year) => <option key={year} value={year}>Year {year}</option>)}
          </Select>
        </Field>
        <Field label="Section" error={errors.section?.message} required>
          <Input autoComplete="off" {...register('section')} />
        </Field>
      </div>
      <Field label="Mobile number" hint="Optional. Only used by event staff to reach you." error={errors.mobile?.message}>
        <Input type="tel" autoComplete="tel" {...register('mobile')} />
      </Field>
      <div><Button type="submit" loading={isSubmitting}>{saveLabel}</Button></div>
      <LeaveDialog blocker={blocker} what="your profile" />
    </form>
  )
}
