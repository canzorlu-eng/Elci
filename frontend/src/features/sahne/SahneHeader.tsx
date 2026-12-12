import { useEffect, useState, type ReactNode } from 'react'
import { Hand, Plane, ShieldCheck, Wifi } from 'lucide-react'

/** Follows the browser's connection state, so the badge flips when Wi-Fi goes off on stage. */
function useOnline(): boolean {
  const [isOnline, setIsOnline] = useState(() => navigator.onLine)
  useEffect(() => {
    const update = () => setIsOnline(navigator.onLine)
    window.addEventListener('online', update)
    window.addEventListener('offline', update)
    return () => {
      window.removeEventListener('online', update)
      window.removeEventListener('offline', update)
    }
  }, [])
  return isOnline
}

export const BADGE = 'flex h-[2.4em] items-center gap-[0.5em] rounded-full bg-white/10 px-[1em] text-white/85'

type Props = {
  /** Shown after the logo, e.g. "Beyaz Masa · Görevli Ekranı". */
  title: string
  /** Extra badges after the offline and privacy ones. */
  children?: ReactNode
}

/** The stage's top bar, shared by the citizen stage, the staff desk and the dashboard. */
export function SahneHeader({ title, children }: Props) {
  const isOnline = useOnline()
  return (
    <header className="flex h-[4.5em] shrink-0 items-center justify-between gap-[1em] border-b border-white/10 px-[1.75em]">
      <div className="flex min-w-0 items-center gap-[1em]">
        <span className="flex size-[2.75em] shrink-0 items-center justify-center rounded-full bg-sari" aria-hidden="true">
          <Hand className="size-[1.6em] text-gece" strokeWidth={2.25} />
        </span>
        <p className="text-[1.9em] leading-none font-bold tracking-tight">Elçi</p>
        <span className="h-[1.75em] w-px bg-white/20" aria-hidden="true" />
        <h1 className="truncate text-[1.1em] font-normal text-white/80">{title}</h1>
      </div>
      <div className="flex shrink-0 items-center gap-[0.6em] text-[1.05em]">
        {isOnline ? (
          <p className={BADGE}>
            <Wifi aria-hidden="true" className="size-[1.2em]" />
            Elçi internete ihtiyaç duymaz
          </p>
        ) : (
          <p role="status" className="elci-in flex h-[2.4em] items-center gap-[0.5em] rounded-full border-2 border-sari bg-sari/15 px-[1em] font-bold text-sari">
            <Plane aria-hidden="true" className="size-[1.2em]" />
            İnternet yok · her şey bu cihazda
          </p>
        )}
        <p className={BADGE}>
          <ShieldCheck aria-hidden="true" className="size-[1.2em]" />
          Video kaydedilmez
        </p>
        {children}
      </div>
    </header>
  )
}
