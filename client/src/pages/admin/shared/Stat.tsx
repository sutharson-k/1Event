import styles from './shared.module.scss'

export function Stat({ label, value, note }: { label: string; value: number | string; note?: string }) {
  return (
    <div className={styles.stat}>
      <dt>{label}</dt>
      <dd>{typeof value === 'number' ? value.toLocaleString('en-IN') : value}{note && <span>{note}</span>}</dd>
    </div>
  )
}
