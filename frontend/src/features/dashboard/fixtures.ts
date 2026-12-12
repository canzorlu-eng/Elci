import type { Dashboard } from './dashboardApi'

const rate = (value: number, n: number) => ({ value, ci: [Math.max(0, value - 0.05), Math.min(1, value + 0.03)] as [number, number], n })
const latency = (p50: number, p95: number, n: number) => ({ n, p50, p95 })

export const DASHBOARD: Dashboard = {
  generated_at: '2026-12-12T13:30:00+00:00',
  requests: {
    by_status: { DRAFT: 2, CITIZEN_CONFIRMED: 1, APPROVED: 3, REJECTED: 0 },
    approved_by_department: [{ name: 'Kayıp Eşya Bürosu', count: 3 }],
    staff_edited: rate(1 / 3, 3),
  },
  recognition: { confident: 12, ambiguous: 3, rejected: 1 },
  topics: [
    { name: 'kayip_esya', count: 4 },
    { name: 'su_tesisat', count: 2 },
  ],
  latency: [
    { stage: 'mediapipe_ms', summary: latency(110, 160, 16) },
    { stage: 'slr_ms', summary: latency(4, 7, 16) },
    { stage: 'orchestrator_ms', summary: latency(80, 120, 6) },
    { stage: 'rag_ms', summary: latency(66, 95, 6) },
    { stage: 'llm_ms', summary: null },
  ],
  snapshots: [
    {
      model_name: 'slr_poet_autsl_vocab49',
      created_at: '2026-12-12T13:28:34+00:00',
      metrics: {
        kind: 'slr',
        eval_set: 'AUTSL official test signers',
        signers: ['signer14', 'signer27'],
        classes: 3,
        top1: rate(0.959, 807),
        top5: rate(0.998, 807),
        macro_f1: { value: 0.957, ci: [0.941, 0.97] },
        tiers: { confident: 757, ambiguous: 30, rejected: 20 },
        confident_precision: rate(0.985, 757),
        oov: { clips: 600, tiers: { confident: 23, ambiguous: 8, rejected: 569 }, false_accept: rate(0.038, 600) },
        per_class: [
          { label: 'DAKIKA', recall: 0.57, n: 14 },
          { label: 'SAAT', recall: 0.76, n: 17 },
          { label: 'CUZDAN', recall: 0.94, n: 17 },
        ],
        confusion: {
          labels: ['CUZDAN', 'DAKIKA', 'SAAT'],
          matrix: [
            [16, 0, 1],
            [0, 8, 6],
            [0, 4, 13],
          ],
        },
        coverage: [
          { threshold: 0, coverage: 1, accuracy: 0.959 },
          { threshold: 0.5, coverage: 0.986, accuracy: 0.969 },
          { threshold: 0.9, coverage: 0.908, accuracy: 0.995 },
          { threshold: 1, coverage: 0, accuracy: null },
        ],
        operating_point: { threshold: 0.25, coverage: 0.975, accuracy: 0.966 },
        slr_ms: latency(3, 3, 1407),
      },
    },
    {
      model_name: 'rag_hybrid_rerank',
      created_at: '2026-12-12T13:28:47+00:00',
      metrics: {
        kind: 'rag',
        eval_set: '30 Claude-written queries',
        settings: [{ name: 'full pipeline', recall_at_3: rate(1, 30), mrr_at_3: 0.967, rag_ms: latency(72, 96, 30) }],
      },
    },
  ],
}
