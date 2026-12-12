import type { ReactNode } from 'react'

import { SahneHeader } from './SahneHeader'

/** One unit drives the whole stage: laptop, projector and tablet keep the same proportions. */
export const STAGE_FONT = 'clamp(11px, min(1.75vh, 1.15vw), 22px)'

/** Stage frame for the staff desk and the dashboard: navy bar on top, one light panel below. */
export function SahneShell({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="sahne flex min-h-dvh flex-col bg-gece font-elci text-white" style={{ fontSize: STAGE_FONT }}>
      <SahneHeader title={title} />
      <div className="sahne-acik mx-[1.5em] mt-[1.25em] mb-[1.5em] flex-1 rounded-[1.4em] bg-kagit text-murekkep">
        {children}
      </div>
    </main>
  )
}
