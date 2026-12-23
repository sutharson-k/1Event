import { useId } from 'react'
import { Table } from '../../../components/ui'
import styles from './shared.module.scss'

export type Bar = { key: string; label: string; value: number; detail?: string }

/** Horizontal bars from one baseline, each with its value at the end, plus the same numbers as a table. */
export function BarChart({ title, note, valueLabel, detailLabel, bars, empty }: { title: string; note?: string; valueLabel: string; detailLabel?: string; bars: Bar[]; empty: string }) {
  const id = useId()
  const most = Math.max(1, ...bars.map((bar) => bar.value))
  return (
    <section className={styles.chart} aria-labelledby={id}>
      <div>
        <h2 id={id}>{title}</h2>
        {note && <p className={styles.muted}>{note}</p>}
      </div>
      {bars.length === 0 ? <p className={styles.muted}>{empty}</p> : (
        <>
          <ul className={styles.bars}>
            {bars.map((bar) => (
              <li key={bar.key} tabIndex={bar.detail ? 0 : undefined} aria-label={`${bar.label}: ${bar.value} ${valueLabel.toLowerCase()}${bar.detail ? `, ${bar.detail}` : ''}`}>
                <span className={styles.barLabel}>{bar.label}</span>
                <span className={styles.barTrack}>
                  <span className={styles.bar} style={{ width: `calc((100% - 56px) * ${bar.value / most})` }} />
                  <span className={styles.barValue}>{bar.value.toLocaleString('en-IN')}</span>
                </span>
                {bar.detail && <span className={styles.tip} aria-hidden="true"><strong>{bar.value.toLocaleString('en-IN')}</strong> {valueLabel.toLowerCase()}<br />{bar.detail}</span>}
              </li>
            ))}
          </ul>
          <details className={styles.asTable}>
            <summary>View as table</summary>
            <Table
              caption={title}
              rows={bars}
              rowKey={(bar) => bar.key}
              empty=""
              columns={[
                { key: 'label', header: 'Name', render: (bar) => bar.label },
                { key: 'value', header: valueLabel, align: 'right', render: (bar) => bar.value.toLocaleString('en-IN') },
                ...(detailLabel ? [{ key: 'detail', header: detailLabel, align: 'right' as const, render: (bar: Bar) => bar.detail ?? '-' }] : []),
              ]}
            />
          </details>
        </>
      )}
    </section>
  )
}
