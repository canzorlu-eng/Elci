import { z } from 'zod'

import { call } from '../requests/requestApi'

// Mirrors backend/schemas/metrics.py: counts, rates and timings only — nothing personal.
const share = z.number().min(0).max(1)
const interval = z.tuple([share, share])

const rateSchema = z.object({ value: share, ci: interval, n: z.number().int().min(0) })
const estimateSchema = z.object({ value: share, ci: interval })
const latencySchema = z.object({ n: z.number().int(), p50: z.number(), p95: z.number() })
const tierSchema = z.object({ confident: z.number().int(), ambiguous: z.number().int(), rejected: z.number().int() })
const confusionSchema = z.object({ labels: z.array(z.string()), matrix: z.array(z.array(z.number().int())) })
const coveragePointSchema = z.object({ threshold: share, coverage: share, accuracy: share.nullable() })

const slrSchema = z.object({
  kind: z.literal('slr'),
  eval_set: z.string(),
  signers: z.array(z.string()),
  classes: z.number().int(),
  top1: rateSchema,
  top5: rateSchema,
  macro_f1: estimateSchema,
  tiers: tierSchema,
  confident_precision: rateSchema,
  oov: z.object({ clips: z.number().int(), tiers: tierSchema, false_accept: rateSchema }),
  per_class: z.array(z.object({ label: z.string(), recall: share, n: z.number().int() })),
  confusion: confusionSchema,
  coverage: z.array(coveragePointSchema),
  operating_point: coveragePointSchema,
  slr_ms: latencySchema,
})

const classifierEvalSchema = z.object({
  dataset: z.string(),
  accuracy: rateSchema,
  macro_f1: estimateSchema,
  confusion: confusionSchema,
})

const classifierSchema = z.object({
  kind: z.literal('classifier'),
  category: classifierEvalSchema,
  routing_accuracy: rateSchema,
  complaint: classifierEvalSchema,
})

const ragSchema = z.object({
  kind: z.literal('rag'),
  eval_set: z.string(),
  settings: z.array(
    z.object({ name: z.string(), recall_at_3: rateSchema, mrr_at_3: share, rag_ms: latencySchema }),
  ),
})

const namedCountSchema = z.object({ name: z.string(), count: z.number().int().min(0) })
export const STAGES = ['mediapipe_ms', 'slr_ms', 'orchestrator_ms', 'rag_ms', 'llm_ms'] as const

const dashboardSchema = z.object({
  generated_at: z.string(),
  requests: z.object({
    by_status: z.record(z.string(), z.number().int()),
    approved_by_department: z.array(namedCountSchema),
    staff_edited: rateSchema,
  }),
  recognition: tierSchema,
  topics: z.array(namedCountSchema),
  latency: z.array(z.object({ stage: z.enum(STAGES), summary: latencySchema.nullable() })),
  snapshots: z.array(
    z.object({
      model_name: z.string(),
      created_at: z.string(),
      metrics: z.discriminatedUnion('kind', [slrSchema, classifierSchema, ragSchema]),
    }),
  ),
})

export type Rate = z.infer<typeof rateSchema>
export type Estimate = z.infer<typeof estimateSchema>
export type Tiers = z.infer<typeof tierSchema>
export type Confusion = z.infer<typeof confusionSchema>
export type CoveragePoint = z.infer<typeof coveragePointSchema>
export type NamedCount = z.infer<typeof namedCountSchema>
export type SlrSnapshot = z.infer<typeof slrSchema>
export type ClassifierSnapshot = z.infer<typeof classifierSchema>
export type RagSnapshot = z.infer<typeof ragSchema>
export type Dashboard = z.infer<typeof dashboardSchema>
export type Stage = (typeof STAGES)[number]

export function getDashboard(signal?: AbortSignal): Promise<Dashboard> {
  return call('/metrics/dashboard', dashboardSchema, { signal })
}
