import { SahneShell } from '../sahne/SahneShell'
import { listCategories } from '../requests/requestApi'
import { Dashboard } from './Dashboard'
import { getDashboard } from './dashboardApi'

const API = { getDashboard, listCategories }
const POLL_MS = 5000 // live counts; the evaluation snapshots change only when `make eval` runs

/** Institutional dashboard (Roadmap Step 5.2, FR-010): anonymous counts, timings, evaluations. */
export function DashboardPage() {
  return (
    <SahneShell title="Kurumsal Panel">
      <Dashboard api={API} pollMs={POLL_MS} />
    </SahneShell>
  )
}
