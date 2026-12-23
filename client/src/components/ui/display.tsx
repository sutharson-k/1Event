import { useEffect, useId, useRef } from 'react'
import type { ComponentProps, KeyboardEvent, ReactNode } from 'react'
import type { ApiError } from '../../services/api'
import { Button, IconButton } from './controls'
import { CloseIcon } from './icons'
import styles from './display.module.scss'

type Tone = 'neutral' | 'info' | 'success' | 'warning' | 'danger'
const TONES: Record<string, Tone> = {
  open: 'success', published: 'success', approved: 'success', confirmed: 'success', present: 'success', active: 'success', ongoing: 'success',
  upcoming: 'info', not_yet_open: 'info',
  full: 'warning', pending: 'warning', pending_approval: 'warning',
  cancelled: 'danger', rejected: 'danger', absent: 'danger', failed: 'danger',
}
const LABELS: Record<string, string> = {
  open: 'Registration open',
  full: 'Seats full',
  closed: 'Registration closed',
  not_yet_open: 'Opens soon',
  ongoing: 'Happening now',
}

export function StatusBadge({ status }: { status: string }) {
  const words = status.replaceAll('_', ' ')
  return (
    <span className={styles.badge} data-tone={TONES[status] ?? 'neutral'}>
      {LABELS[status] ?? words.charAt(0).toUpperCase() + words.slice(1)}
    </span>
  )
}

export function Card({ className, ...rest }: ComponentProps<'div'>) {
  return <div {...rest} className={`${styles.card} ${className ?? ''}`} />
}

type DialogProps = { open: boolean; title: string; onClose: () => void; children: ReactNode; footer?: ReactNode }

/** Modal built on <dialog>: the browser contains focus, and handles Escape. */
export function Dialog({ open, title, onClose, children, footer }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  useEffect(() => {
    const dialog = ref.current
    if (!open || !dialog) return
    const opener = document.activeElement
    dialog.showModal()
    return () => {
      dialog.close()
      // The dialog is already out of the page here, so focus is restored by hand.
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus()
    }
  }, [open])
  if (!open) return null
  return (
    <dialog
      ref={ref}
      className={styles.dialog}
      aria-labelledby={titleId}
      onCancel={(event) => {
        if (event.target !== event.currentTarget) return
        event.preventDefault()
        onClose()
      }}
    >
      <header className={styles.dialogHead}>
        <h2 id={titleId}>{title}</h2>
        <IconButton label="Close dialog" onClick={onClose}><CloseIcon /></IconButton>
      </header>
      <div className={styles.dialogBody}>{children}</div>
      {footer && <footer className={styles.dialogFoot}>{footer}</footer>}
    </dialog>
  )
}

type TabsProps = { tabs: { id: string; label: string; count?: number }[]; value: string; onChange: (id: string) => void; label?: string }

export function Tabs({ tabs, value, onChange, label = 'Sections' }: TabsProps) {
  const list = useRef<HTMLDivElement>(null)
  function onKeyDown(event: KeyboardEvent) {
    const index = tabs.findIndex((tab) => tab.id === value)
    const target = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: tabs.length - 1 }[event.key]
    if (target === undefined) return
    event.preventDefault()
    const next = (target + tabs.length) % tabs.length
    onChange(tabs[next].id)
    list.current?.querySelectorAll('button')[next]?.focus()
  }
  return (
    <div ref={list} className={styles.tabs} role="tablist" aria-label={label} onKeyDown={onKeyDown}>
      {tabs.map((tab) => (
        <button key={tab.id} type="button" role="tab" aria-selected={tab.id === value} tabIndex={tab.id === value ? 0 : -1} onClick={() => onChange(tab.id)}>
          {tab.label}
          {tab.count !== undefined && <span className={styles.count}>{tab.count}</span>}
        </button>
      ))}
    </div>
  )
}

export type Column<T> = { key: string; header: ReactNode; render: (row: T) => ReactNode; align?: 'left' | 'center' | 'right' }
type TableProps<T> = { columns: Column<T>[]; rows: T[]; rowKey: (row: T) => string; empty: ReactNode; caption?: string }

/** A table on wide screens; each row becomes a labelled block on phones. */
export function Table<T>({ columns, rows, rowKey, empty, caption }: TableProps<T>) {
  if (rows.length === 0) return <>{typeof empty === 'string' ? <EmptyState title={empty} /> : empty}</>
  return (
    <div className={styles.tableWrap}>
      <table role="table" className={styles.table}>
        {caption && <caption className="visually-hidden">{caption}</caption>}
        <thead role="rowgroup">
          <tr role="row">
            {columns.map((column) => (
              <th key={column.key} role="columnheader" scope="col" data-align={column.align}>{column.header}</th>
            ))}
          </tr>
        </thead>
        <tbody role="rowgroup">
          {rows.map((row) => (
            <tr key={rowKey(row)} role="row">
              {columns.map((column) => (
                <td key={column.key} role="cell" data-align={column.align}>
                  <span className={styles.cellLabel} aria-hidden="true">{column.header}</span>
                  <div>{column.render(row)}</div>
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Skeleton({ width = '100%', height = '1em', className }: { width?: string | number; height?: string | number; className?: string }) {
  return <span className={`${styles.skeleton} ${className ?? ''}`} style={{ width, height }} aria-hidden="true" />
}

export function EmptyState({ title, body, action }: { title: string; body?: ReactNode; action?: ReactNode }) {
  return (
    <div className={styles.state}>
      <h3>{title}</h3>
      {body && <p>{body}</p>}
      {action}
    </div>
  )
}

export function ErrorState({ error, onRetry }: { error: ApiError | Error; onRetry?: () => void }) {
  return (
    <div className={styles.state} role="alert">
      <h3>This did not load</h3>
      <p>{error.message}</p>
      {onRetry && <Button variant="secondary" onClick={onRetry}>Try again</Button>}
    </div>
  )
}

export function Pagination({ page, pageSize, total, onChange }: { page: number; pageSize: number; total: number; onChange: (page: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  if (pages <= 1) return null
  return (
    <nav className={styles.pagination} aria-label="Pages">
      <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => onChange(page - 1)}>Previous</Button>
      <span aria-live="polite">Page {page} of {pages}</span>
      <Button variant="secondary" size="sm" disabled={page >= pages} onClick={() => onChange(page + 1)}>Next</Button>
    </nav>
  )
}
