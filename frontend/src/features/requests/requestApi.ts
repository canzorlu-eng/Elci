import { z } from 'zod'

// Contract: docs/API_SPEC.md §3–4 (request lifecycle) and GET /api/v1/catalog/categories.
const API = '/api/v1'

const urgencySchema = z.enum(['low', 'medium', 'high', 'critical'])
const statusSchema = z.enum(['DRAFT', 'CITIZEN_CONFIRMED', 'APPROVED', 'REJECTED'])
const requestIdSchema = z.string().regex(/^req_[0-9a-f]{32}$/)

const ragHitSchema = z.object({
  parent_id: z.string(),
  title: z.string(),
  department: z.string(),
  category: z.string(),
  sla: z.string(),
  text: z.string(),
  score: z.number(),
})

const draftSchema = z.object({
  request_id: requestIdSchema,
  status: z.literal('DRAFT'),
  citizen_confirmation: z.object({
    question_tr: z.string().min(1),
    pictograms: z.array(z.string()),
    // Other readings of the same signs, offered when the server was not sure (KOPRU + PARA).
    alternatives: z.array(z.object({ intent: z.string(), sentence_tr: z.string().min(1) })).optional(),
  }),
})

const serviceRequestSchema = z.object({
  id: requestIdSchema,
  created_at: z.string(),
  status: statusSchema,
  source_glosses: z.array(z.string()).min(1),
  turkish_summary: z.string().min(1),
  intent: z.string(),
  category: z.string(),
  department: z.string(),
  urgency: urgencySchema,
  location: z.string().nullable(),
  duration: z.string().nullable(),
  rag_references: z.array(ragHitSchema).nullable(),
  citizen_confirmed: z.boolean(),
  staff_approved: z.boolean(),
  staff_edited: z.boolean(),
})

const categorySchema = z.object({
  category: z.string(),
  department: z.string(),
  default_urgency: urgencySchema,
  notes: z.array(z.string()),
  mandatory_fields: z.array(z.string()),
})

const errorEnvelopeSchema = z.object({ message: z.string().min(1) })

export type Urgency = z.infer<typeof urgencySchema>
export type RequestStatus = z.infer<typeof statusSchema>
export type Draft = z.infer<typeof draftSchema>
export type ServiceRequest = z.infer<typeof serviceRequestSchema>
export type RagHit = z.infer<typeof ragHitSchema>
export type CategoryInfo = z.infer<typeof categorySchema>

/** Staff corrections at approval; a field left out keeps the suggestion. */
export interface StaffEdits {
  category?: string
  department?: string
  urgency?: Urgency
  location?: string
}

export class RequestApiError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'RequestApiError'
  }
}

/** fetch + envelope errors + zod check; a string body is sent as JSON, FormData as multipart. */
export async function call<T>(path: string, schema: z.ZodType<T>, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API}${path}`, {
      ...init,
      headers: typeof init?.body === 'string' ? { 'Content-Type': 'application/json' } : undefined,
    })
  } catch {
    throw new RequestApiError('Sunucuya ulaşılamadı. Lütfen görevliye haber verin.')
  }
  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    const envelope = errorEnvelopeSchema.safeParse(body)
    throw new RequestApiError(envelope.success ? envelope.data.message : 'Beklenmeyen bir hata oluştu.')
  }
  const parsed = schema.safeParse(body)
  if (!parsed.success) {
    throw new RequestApiError('Sunucudan geçersiz yanıt alındı.')
  }
  return parsed.data
}

export function post(body: unknown, signal?: AbortSignal): RequestInit {
  return { method: 'POST', body: JSON.stringify(body), signal }
}

/**
 * `use_llm`: polish the sentence with the local LLM if the server has it on (Step 4.5).
 * `intent`: the reading the citizen picked among the offered alternatives.
 */
export function createDraft(sessionId: string, glosses: string[], intent?: string, signal?: AbortSignal): Promise<Draft> {
  const body = { session_id: sessionId, glosses, use_llm: true, ...(intent ? { intent } : {}) }
  return call('/requests/draft', draftSchema, post(body, signal))
}

export function answerDraft(requestId: string, confirmed: boolean): Promise<ServiceRequest> {
  return call(`/requests/${requestId}/citizen-confirm`, serviceRequestSchema, post({ confirmed }))
}

export async function listRequests(status: RequestStatus, signal?: AbortSignal): Promise<ServiceRequest[]> {
  const list = await call(
    `/requests?status=${status}`,
    z.object({ items: z.array(serviceRequestSchema) }),
    { signal },
  )
  return list.items
}

export function approveRequest(requestId: string, edits: StaffEdits): Promise<ServiceRequest> {
  return call(`/requests/${requestId}/staff-approve`, serviceRequestSchema, post(edits))
}

export async function listCategories(signal?: AbortSignal): Promise<CategoryInfo[]> {
  const list = await call('/catalog/categories', z.object({ items: z.array(categorySchema) }), { signal })
  return list.items
}
