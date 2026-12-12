import { approveRequest, listCategories, listRequests } from '../requests/requestApi'
import { StaffDesk } from './StaffDesk'

const STAFF_API = { listRequests, approveRequest, listCategories }
const POLL_MS = 3000 // the kiosk and the desk share one device; a few seconds is plenty

/** Staff desk: review citizen-confirmed requests and save them (Roadmap Step 3.9). */
export function StaffPage() {
  return (
    <main className="min-h-dvh bg-paper text-ink">
      <header className="flex items-baseline justify-between border-b-4 border-ink px-8 py-6">
        <h1 className="text-3xl font-black">Görevli Ekranı</h1>
        <p className="text-sm font-semibold uppercase tracking-widest text-ink/60">Elçi · Beyaz Masa</p>
      </header>
      <StaffDesk api={STAFF_API} pollMs={POLL_MS} />
    </main>
  )
}
