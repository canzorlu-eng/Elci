import { useState, type ReactNode } from 'react'

export interface TipState {
  x: number
  y: number
  content: ReactNode
}

/** One tooltip per chart; content is rendered as React text, never as HTML. */
export function useTip() {
  const [tip, setTip] = useState<TipState | null>(null)
  return { tip, show: setTip, hide: () => setTip(null) }
}
