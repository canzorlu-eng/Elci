import type { Dashboard, Stage } from './dashboardApi'
import { count, ms } from './format'

const STAGE_LABELS: Record<Stage, string> = {
  mediapipe_ms: 'Tarayıcıda iskelet çıkarımı (MediaPipe)',
  slr_ms: 'İşaret tanıma (PoET)',
  orchestrator_ms: 'Talep taslağı (toplam)',
  rag_ms: 'Prosedür arama (RAG)',
  llm_ms: 'Yerel dil modeli (isteğe bağlı)',
}

/** Stage timings measured on this device; the PRD budget is 1.5 s without the LLM. */
export function LatencyTable({ latency }: { latency: Dashboard['latency'] }) {
  return (
    <table className="w-full border-collapse text-left text-sm tabular-nums">
      <caption className="sr-only">Aşama süreleri</caption>
      <thead>
        <tr className="text-ink/70">
          <th className="py-2 font-semibold">Aşama</th>
          <th className="py-2 text-right font-semibold">p50</th>
          <th className="py-2 text-right font-semibold">p95</th>
          <th className="py-2 text-right font-semibold">Ölçüm</th>
        </tr>
      </thead>
      <tbody>
        {latency.map(({ stage, summary }) => (
          <tr key={stage} className="border-t border-ink/10">
            <th className="py-2 font-normal">{STAGE_LABELS[stage]}</th>
            <td className="py-2 text-right">{summary ? ms(summary.p50) : '—'}</td>
            <td className="py-2 text-right">{summary ? ms(summary.p95) : '—'}</td>
            <td className="py-2 text-right">{summary ? count(summary.n) : 'henüz yok'}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
