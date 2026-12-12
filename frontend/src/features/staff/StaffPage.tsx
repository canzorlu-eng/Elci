import { SahneShell } from '../sahne/SahneShell'
import { sendSpeech, sendText } from '../replies/replyApi'
import { approveRequest, listCategories, listRequests } from '../requests/requestApi'
import { startMicRecording } from './recorder'
import { StaffDesk } from './StaffDesk'

const STAFF_API = { listRequests, approveRequest, listCategories }
const REPLIES = { startRecording: startMicRecording, sendSpeech, sendText }
const POLL_MS = 2000 // D11: the citizen stage polls at the same pace

/** Staff desk: review citizen-confirmed requests, save them, answer the citizen (Steps 3.9, 4.4). */
export function StaffPage() {
  return (
    <SahneShell title="Görevli Ekranı">
      <StaffDesk api={STAFF_API} replies={REPLIES} pollMs={POLL_MS} />
    </SahneShell>
  )
}
