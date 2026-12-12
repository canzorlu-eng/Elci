import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { REPLY, REQUEST } from '../replies/fixtures'
import type { StaffReply } from '../replies/replyApi'
import { RequestApiError } from '../requests/requestApi'
import { ReplyPanel } from './ReplyPanel'

function setup(listReplies: (id: string) => Promise<StaffReply[]>) {
  const onClose = vi.fn()
  render(<ReplyPanel requestId={REQUEST} listReplies={listReplies} pollMs={60_000} onClose={onClose} />)
  return { onClose, user: userEvent.setup() }
}

describe('ReplyPanel', () => {
  it('waits for staff in plain words until a reply arrives', async () => {
    const listReplies = vi.fn(async () => [])
    setup(listReplies)

    expect(await screen.findByText('Görevlinin yanıtı burada görünecek.')).toBeInTheDocument()
    expect(listReplies).toHaveBeenCalledWith(REQUEST, expect.anything())
  })

  it('shows the newest reply as short sentences', async () => {
    const older = { ...REPLY, reply_id: `rep_${'0'.repeat(32)}`, sentences: ['Lütfen bekleyin.'] }
    setup(async () => [older, REPLY])

    expect(await screen.findByText('Bölgenizde arıza var.')).toBeInTheDocument()
    expect(screen.getByText("Akşam 6'ya kadar düzelecek.")).toBeInTheDocument()
    expect(screen.queryByText('Lütfen bekleyin.')).not.toBeInTheDocument()
  })

  it('says it is reconnecting when polling fails, instead of going blank', async () => {
    setup(async () => {
      throw new RequestApiError('Sunucuya ulaşılamadı.')
    })

    expect(await screen.findByRole('status')).toHaveTextContent('Bağlantı bekleniyor')
  })

  it('can be closed so the next citizen never sees it', async () => {
    const { onClose, user } = setup(async () => [REPLY])

    await user.click(await screen.findByRole('button', { name: 'Kapat' }))

    expect(onClose).toHaveBeenCalledOnce()
  })
})
