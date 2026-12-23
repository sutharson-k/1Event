import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import type { FocusEvent, PointerEvent, TouchEvent } from 'react'

const motionQuery = () => window.matchMedia('(prefers-reduced-motion: reduce)')
function useReducedMotion() {
  return useSyncExternalStore((listener) => {
    const query = motionQuery()
    query.addEventListener('change', listener)
    return () => query.removeEventListener('change', listener)
  }, () => motionQuery().matches)
}

function useTabHidden() {
  return useSyncExternalStore((listener) => {
    document.addEventListener('visibilitychange', listener)
    return () => document.removeEventListener('visibilitychange', listener)
  }, () => document.hidden)
}

/** Left and right swipes; mostly-vertical movement is left to page scrolling. */
export function useSwipe(onNext: () => void, onPrevious: () => void) {
  const start = useRef<{ x: number; y: number } | null>(null)
  return {
    onTouchStart: (event: TouchEvent) => {
      start.current = event.touches.length === 1 ? { x: event.touches[0].clientX, y: event.touches[0].clientY } : null
    },
    onTouchEnd: (event: TouchEvent) => {
      if (!start.current) return
      const dx = event.changedTouches[0].clientX - start.current.x
      const dy = event.changedTouches[0].clientY - start.current.y
      start.current = null
      if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy) * 1.5) (dx < 0 ? onNext : onPrevious)()
    },
  }
}

export function useCarousel(count: number, { autoplay, intervalMs }: { autoplay: boolean; intervalMs: number }) {
  const [position, setPosition] = useState(0)
  const [paused, setPaused] = useState(false)
  const [hovered, setHovered] = useState(false)
  const [focused, setFocused] = useState(false)
  const reducedMotion = useReducedMotion()
  const hidden = useTabHidden()

  const index = count > 0 ? position % count : 0
  const canAutoplay = autoplay && count > 1 && !reducedMotion
  const playing = canAutoplay && !paused && !hovered && !focused && !hidden
  const go = (target: number) => setPosition((target + count) % count)
  const next = () => go(index + 1)
  const previous = () => go(index - 1)

  useEffect(() => {
    if (!playing) return
    const timer = setTimeout(() => setPosition((index + 1) % count), Math.max(3000, intervalMs))
    return () => clearTimeout(timer)
  }, [playing, index, count, intervalMs])

  return {
    index, go, next, previous, paused, setPaused, canAutoplay, playing,
    /** Spread on the carousel region. */
    region: {
      onPointerEnter: (event: PointerEvent) => event.pointerType === 'mouse' && setHovered(true),
      onPointerLeave: () => setHovered(false),
      // Keyboard focus pauses; a mouse click on a control should not pause for good.
      onFocus: (event: FocusEvent) => event.target.matches(':focus-visible') && setFocused(true),
      onBlur: (event: FocusEvent) => !event.currentTarget.contains(event.relatedTarget) && setFocused(false),
    },
  }
}
