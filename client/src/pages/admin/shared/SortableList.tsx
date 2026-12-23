import { useRef, useState, type ReactNode } from 'react'
import { IconButton } from '../../../components/ui'
import { Icon } from './Icon'
import { move } from './reorder'
import styles from './shared.module.scss'

type Props<T> = {
  items: T[]
  itemKey: (item: T) => string
  itemLabel: (item: T) => string
  onReorder: (items: T[]) => void
  children: (item: T, index: number) => ReactNode
  disabled?: boolean
  label: string
}

/** Reorder by dragging the handle, or with the Move up and Move down buttons. */
export function SortableList<T>({ items, itemKey, itemLabel, onReorder, children, disabled, label }: Props<T>) {
  const [dragging, setDragging] = useState<number | null>(null)
  const [over, setOver] = useState<number | null>(null)
  const [message, setMessage] = useState('')
  const rows = useRef<(HTMLLIElement | null)[]>([])

  function reorder(from: number, to: number) {
    const next = move(items, from, to)
    if (next === items) return
    onReorder(next)
    setMessage(`${itemLabel(items[from])} moved to position ${to + 1} of ${items.length}.`)
  }

  function endDrag() {
    setDragging(null)
    setOver(null)
  }

  return (
    <>
      <ol className={styles.sortable} aria-label={label}>
        {items.map((item, index) => (
          <li
            key={itemKey(item)}
            ref={(node) => { rows.current[index] = node }}
            className={styles.sortableRow}
            data-dragging={dragging === index || undefined}
            data-over={(over === index && dragging !== null && dragging !== index) || undefined}
            onDragOver={(event) => {
              if (dragging === null) return
              event.preventDefault()
              setOver(index)
            }}
            onDrop={(event) => {
              if (dragging === null) return
              event.preventDefault()
              reorder(dragging, index)
              endDrag()
            }}
          >
            <div className={styles.sortableTools}>
              <span
                className={styles.handle}
                draggable={!disabled}
                aria-hidden="true"
                title="Drag to reorder"
                onDragStart={(event) => {
                  event.dataTransfer.effectAllowed = 'move'
                  event.dataTransfer.setData('text/plain', itemKey(item))
                  const row = rows.current[index]
                  if (row) event.dataTransfer.setDragImage(row, 16, 16)
                  setDragging(index)
                }}
                onDragEnd={endDrag}
              >
                <Icon name="grip" />
              </span>
              <IconButton label={`Move ${itemLabel(item)} up`} disabled={disabled || index === 0} onClick={() => reorder(index, index - 1)}>
                <Icon name="up" />
              </IconButton>
              <IconButton label={`Move ${itemLabel(item)} down`} disabled={disabled || index === items.length - 1} onClick={() => reorder(index, index + 1)}>
                <Icon name="down" />
              </IconButton>
            </div>
            <div className={styles.sortableBody}>{children(item, index)}</div>
          </li>
        ))}
      </ol>
      <p className="visually-hidden" role="status">{message}</p>
    </>
  )
}
