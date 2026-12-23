import { useCallback, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { ToastContext } from './useToast'
import type { ToastTone } from './useToast'
import styles from './toast.module.scss'

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<{ id: number; message: string; tone: ToastTone }[]>([])
  const nextId = useRef(0)
  const region = useRef<HTMLDivElement>(null)
  // Re-opening the popover keeps messages above any open dialog.
  useEffect(() => {
    region.current?.hidePopover()
    if (items.length > 0) region.current?.showPopover()
  }, [items])
  const show = useCallback((message: string, tone: ToastTone = 'info') => {
    const id = nextId.current++
    setItems((current) => [...current.slice(-2), { id, message, tone }])
    setTimeout(() => setItems((current) => current.filter((item) => item.id !== id)), tone === 'error' ? 9000 : 5000)
  }, [])
  return (
    <ToastContext value={show}>
      {children}
      <div ref={region} popover="manual" className={styles.region} role="status" aria-live="polite">
        {items.map((item) => (
          <p key={item.id} className={styles.toast} data-tone={item.tone}>{item.message}</p>
        ))}
      </div>
    </ToastContext>
  )
}
