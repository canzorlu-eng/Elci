import { listCategories } from '../requests/requestApi'
import { Dashboard } from './Dashboard'
import { getDashboard } from './dashboardApi'

const API = { getDashboard, listCategories }
const POLL_MS = 5000 // live counts; the evaluation snapshots change only when `make eval` runs

/** Institutional dashboard (Roadmap Step 5.2, FR-010): anonymous counts, timings, evaluations. */
export function DashboardPage() {
  return (
    <main className="min-h-dvh bg-paper text-ink">
      <header className="flex items-baseline justify-between border-b-4 border-ink px-8 py-6">
        <h1 className="text-3xl font-black">Kurumsal Panel</h1>
        <p className="text-sm font-semibold uppercase tracking-widest text-ink/60">Elçi · İBB</p>
      </header>
      <Dashboard api={API} pollMs={POLL_MS} />
    </main>
  )
}
