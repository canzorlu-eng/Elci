import { z } from 'zod'

import { call, post } from '../requests/requestApi'

// Contract: docs/API_SPEC.md §5 (staff replies, D21).
const staffReplySchema = z.object({
  reply_id: z.string().regex(/^rep_[0-9a-f]{32}$/),
  request_id: z.string(),
  created_at: z.string(),
  source: z.enum(['speech', 'text']),
  transcript: z.string(),
  sentences: z.array(z.string()).min(1),
  pictograms: z.array(z.string()),
  simplified_by: z.enum(['rules', 'llm']),
})

const replyResponseSchema = z.object({ reply: staffReplySchema })
const replyListSchema = z.object({ items: z.array(staffReplySchema) })

export type StaffReply = z.infer<typeof staffReplySchema>

/** Staff speech → offline STT → simplified reply for the kiosk that sent `requestId`. */
export async function sendSpeech(requestId: string, audio: Blob): Promise<StaffReply> {
  const form = new FormData()
  form.append('request_id', requestId)
  form.append('audio', audio, 'reply.webm')
  const response = await call('/speech/transcribe', replyResponseSchema, { method: 'POST', body: form })
  return response.reply
}

/** Typed staff reply: the same simplifier, no microphone needed. */
export async function sendText(requestId: string, text: string): Promise<StaffReply> {
  const response = await call('/speech/replies', replyResponseSchema, post({ request_id: requestId, text }))
  return response.reply
}

export async function listReplies(requestId: string, signal?: AbortSignal): Promise<StaffReply[]> {
  const query = new URLSearchParams({ request_id: requestId })
  const list = await call(`/speech/replies?${query.toString()}`, replyListSchema, { signal })
  return list.items
}
