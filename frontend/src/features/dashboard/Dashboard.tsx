import { useEffect, useState } from 'react'

import type { CategoryInfo } from '../requests/requestApi'
import type { Dashboard as DashboardData } from './dashboardApi'
import { ClassifierPanel, RagPanel, SlrPanel } from './EvalPanels'
import { LivePanel } from './LivePanel'

export interface DashboardApi {
  getDashboard: (signal?: AbortSignal) => Promise<DashboardData>
  listCategories: (signal?: AbortSignal) => Promise<CategoryInfo[]>
}

interface Props {
  api: DashboardApi
  pollMs: number
}

const KIND_ORDER = { slr: 0, classifier: 1, rag: 2 } as const // the order of the pipeline

function errorText(error: unknown): string {
  return error instanceof Error ? error.message : 'Panel verileri alınamadı.'
}

/** Live counts poll; a failed refresh keeps the last numbers on screen and says so. */
export function Dashboard({ api, pollMs }: Props) {
  const [data, setData] = useState<DashboardData | null>(null)
  const [categories, setCategories] = useState<CategoryInfo[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    const refresh = async () => {
      try {
        const next = await api.getDashboard(controller.signal)
        setData(next)
        setError(null)
      } catch (failure: unknown) {
        if (!controller.signal.aborted) setError(errorText(failure))
      }
    }
    // Polling the server is what this effect is for; refresh only sets state after awaiting it.
    // oxlint-disable-next-line react/set-state-in-effect
    void refresh()
    api.listCategories(controller.signal).then(setCategories, () => undefined) // labels only
    const timer = window.setInterval(() => void refresh(), pollMs)
    return () => {
      controller.abort()
      window.clearInterval(timer)
    }
  }, [api, pollMs])

  const categoryLabel = (key: string) => categories.find((c) => c.category === key)?.department ?? key

  if (!data) {
    return <p className="px-8 py-8 text-ink/70">{error ?? 'Panel yükleniyor…'}</p>
  }
  return (
    <div className="space-y-8 px-8 py-8">
      {error && (
        <p role="alert" className="rounded-lg bg-rejected px-4 py-3 font-semibold text-paper">
          {error} Son alınan değerler gösteriliyor.
        </p>
      )}
      <LivePanel data={data} categoryLabel={categoryLabel} />
      <h2 className="text-sm font-bold uppercase tracking-widest">Model değerlendirmeleri (çevrimdışı)</h2>
      {data.snapshots.length === 0 && (
        <p className="text-ink/70">Henüz değerlendirme yok. Sunucuda <code>make eval</code> çalıştırın.</p>
      )}
      {[...data.snapshots]
        .sort((a, b) => KIND_ORDER[a.metrics.kind] - KIND_ORDER[b.metrics.kind])
        .map(({ model_name, created_at, metrics }) => {
        if (metrics.kind === 'slr') return <SlrPanel key={model_name} snap={metrics} createdAt={created_at} />
        if (metrics.kind === 'classifier') return <ClassifierPanel key={model_name} snap={metrics} createdAt={created_at} />
        return <RagPanel key={model_name} snap={metrics} createdAt={created_at} />
      })}
    </div>
  )
}
