import type { StaffReply } from './replyApi'

// Shared test data for the reply tests.
export const REQUEST = `req_${'a'.repeat(32)}`

export const REPLY: StaffReply = {
  reply_id: `rep_${'1'.repeat(32)}`,
  request_id: REQUEST,
  created_at: '2026-12-12T12:00:00+00:00',
  source: 'speech',
  transcript: "Bölgenizde arıza var, akşam 6'ya kadar düzelecek.",
  sentences: ['Bölgenizde arıza var.', "Akşam 6'ya kadar düzelecek."],
  pictograms: ['fault', 'clock'],
  simplified_by: 'rules',
}
