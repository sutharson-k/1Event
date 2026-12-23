import { Link } from 'react-router'
import { SignInPanel } from './SignInPanel'
import styles from './auth.module.scss'

export function AdminLogin() {
  return (
    <div className={styles.admin} data-theme="dark">
      <title>College Admin Login | RMKCET Event Hub</title>
      <div className={styles.adminPanel}>
        <h1>College Admin Login</h1>
        <p>For staff who publish events, record attendance or manage departments. The college gives staff access; there is no sign-up here.</p>
        <SignInPanel loginPath="/admin/login" home="/admin" portalName="the admin portal" />
        <p className={styles.small}>Are you a student? <Link to="/student/login">Go to Student Login</Link></p>
      </div>
    </div>
  )
}
