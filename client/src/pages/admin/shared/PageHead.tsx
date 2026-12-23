import type { ReactNode } from 'react'
import styles from './shared.module.scss'

export function PageHead({ title, body, action }: { title: string; body?: ReactNode; action?: ReactNode }) {
  return (
    <header className={styles.pageHead}>
      <div>
        <h1>{title}</h1>
        {body && <p>{body}</p>}
      </div>
      {action && <div className={styles.actions}>{action}</div>}
    </header>
  )
}
