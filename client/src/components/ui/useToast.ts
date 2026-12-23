import { createContext, use } from 'react'

export type ToastTone = 'info' | 'success' | 'error'
export type ShowToast = (message: string, tone?: ToastTone) => void

export const ToastContext = createContext<ShowToast>(() => {})
export const useToast = (): ShowToast => use(ToastContext)
