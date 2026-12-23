import { Card, ErrorState, Skeleton } from '../../components/ui'
import { useSession } from '../../auth/session'
import { useQuery } from '../../services/useQuery'
import { ProfileForm } from './ProfileForm'
import { loadProfile } from './profileData'
import styles from './student.module.scss'

export default function Profile() {
  const { email } = useSession()
  const profile = useQuery('me/profile', loadProfile)
  return (
    <div className={styles.narrow}>
      <header className={styles.head}>
        <h1>Your profile</h1>
        <p>Signed in as <strong>{email}</strong>. Event staff see these details when you register.</p>
      </header>
      {profile.error ? <ErrorState error={profile.error} onRetry={profile.reload} />
        : profile.data === undefined ? <Skeleton height={360} />
          : <Card><ProfileForm profile={profile.data} saveLabel="Save profile" onSaved={() => {}} /></Card>}
    </div>
  )
}
