import { useState } from 'react'
import { useNavigate } from 'react-router'
import { EmptyState, ErrorState, Skeleton, useToast } from '../../components/ui'
import { api } from '../../services/api'
import { useQuery } from '../../services/useQuery'
import type { Department, StaffEvent } from '../../types/api'
import { errorText, getAll } from '../student/lib'
import { useStaff } from './context'
import { EventForm } from './EventForm'
import { PosterPicker } from './PosterPicker'
import { PageHead } from './shared/PageHead'
import styles from './shared/shared.module.scss'
import { uploadImage } from './shared/upload'

export default function CreateEvent() {
  const staff = useStaff()
  const navigate = useNavigate()
  const toast = useToast()
  const [poster, setPoster] = useState<File | null>(null)
  const departments = useQuery('departments/all', () => getAll<Department>('/departments'))

  const targets = departments.data?.filter((item) => staff.role === 'super_admin' || staff.departmentIds.includes(item.id))

  async function finish(event: StaffEvent) {
    let problem: string | null = null
    if (poster) {
      try {
        await uploadImage(event.id, 'poster', poster, () => {})
      } catch (error) {
        problem = errorText(error)
      }
    }
    toast(problem ? `The draft was saved, but the poster was not. ${problem}` : 'Draft saved.', problem ? 'error' : 'success')
    navigate(`/admin/events/${event.id}`, { replace: true, state: { saved: true } })
  }

  return (
    <div className={styles.page}>
      <PageHead title="Create event" body="This saves a draft. Nobody sees it until it is published." />
      {departments.error ? <ErrorState error={departments.error} onRetry={departments.reload} />
        : !departments.data || !targets ? <Skeleton height={480} />
          : targets.length === 0 ? <EmptyState title="No active department to use" body="An event needs an active department that you belong to." />
            : (
              <EventForm
                event={null}
                targets={targets}
                departments={departments.data}
                canFeature={staff.role !== 'coordinator'}
                saveLabel="Save draft"
                onSave={(body) => api.post<StaffEvent>('/admin/events', body)}
                onSaved={finish}
                extraDirty={poster !== null}
              >
                <section className={styles.section} aria-labelledby="poster">
                  <h2 id="poster">Poster</h2>
                  <PosterPicker onChange={setPoster} />
                </section>
              </EventForm>
            )}
    </div>
  )
}
