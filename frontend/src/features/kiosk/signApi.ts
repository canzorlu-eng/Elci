import { z } from 'zod'

// Contract: docs/API_SPEC.md §2 (POST /api/v1/sign/recognize). Gloss ids are ASCII (Roadmap D16).
const RECOGNIZE_URL = '/api/v1/sign/recognize'

/** One landmark as [x, y] or [x, y, z]; an empty array means the part was not detected. */
export type Point = number[]

export interface LandmarkFrame {
  pose: Point[]
  face: Point[]
  left_hand: Point[]
  right_hand: Point[]
}

export interface RecognizeRequest {
  session_id: string
  kiosk_point: string
  mediapipe_ms: number
  frames: LandmarkFrame[]
}

const glossSchema = z.string().regex(/^[A-Z_]+$/)

const signSchema = z.object({
  gloss: glossSchema,
  label_tr: z.string().min(1),
  confidence: z.number().min(0).max(1),
  icon: z.string().min(1),
})

const candidateSchema = signSchema.extend({ rank: z.number().int().min(1).max(3) })
const latencySchema = z.object({ slr_ms: z.number().nonnegative() })
const fallbackSchema = z.enum(['retry_sign', 'text_input', 'remote_interpreter'])

export const recognizeResponseSchema = z.discriminatedUnion('decision', [
  z.object({
    decision: z.literal('confident'),
    selected: signSchema,
    candidates: z.array(candidateSchema).length(0),
    latency_ms: latencySchema,
  }),
  z.object({
    decision: z.literal('ambiguous'),
    selected: z.null(),
    candidates: z.array(candidateSchema).length(3),
    latency_ms: latencySchema,
  }),
  z.object({
    decision: z.literal('rejected'),
    selected: z.null(),
    candidates: z.array(candidateSchema).length(0),
    fallback_options: z.array(fallbackSchema).min(1),
    message_tr: z.string().min(1),
    latency_ms: latencySchema,
  }),
])

const errorEnvelopeSchema = z.object({ message: z.string().min(1) })

export type RecognizeResponse = z.infer<typeof recognizeResponseSchema>
export type Candidate = z.infer<typeof candidateSchema>
export type FallbackOption = z.infer<typeof fallbackSchema>

export class SignApiError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'SignApiError'
  }
}

export async function recognizeSign(
  request: RecognizeRequest,
  signal?: AbortSignal,
): Promise<RecognizeResponse> {
  let response: Response
  try {
    response = await fetch(RECOGNIZE_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(request),
      signal,
    })
  } catch {
    throw new SignApiError('Sunucuya ulaşılamadı. Lütfen görevliye haber verin.')
  }

  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    const envelope = errorEnvelopeSchema.safeParse(body)
    throw new SignApiError(envelope.success ? envelope.data.message : 'Beklenmeyen bir hata oluştu.')
  }

  const parsed = recognizeResponseSchema.safeParse(body)
  if (!parsed.success) {
    throw new SignApiError('Sunucudan geçersiz yanıt alındı.')
  }
  return parsed.data
}
