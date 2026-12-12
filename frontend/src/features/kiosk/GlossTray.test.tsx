import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { GlossTray } from './GlossTray'

const ITEMS = [
  { gloss: 'CUZDAN', label_tr: 'Cüzdan', icon: 'wallet' },
  { gloss: 'KIMLIK', label_tr: 'Kimlik', icon: 'id_card' },
]

describe('GlossTray', () => {
  it('lists confirmed signs in signing order', () => {
    render(<GlossTray items={ITEMS} onRemoveLast={vi.fn()} />)

    const list = screen.getByRole('list', { name: 'Seçilen işaretler' })
    const labels = within(list).getAllByRole('listitem').map((item) => item.textContent)
    expect(labels).toEqual(['Cüzdan', 'Kimlik'])
  })

  it('removes the last sign on request', async () => {
    const user = userEvent.setup()
    const onRemoveLast = vi.fn()
    render(<GlossTray items={ITEMS} onRemoveLast={onRemoveLast} />)

    await user.click(screen.getByRole('button', { name: 'Son işareti sil' }))

    expect(onRemoveLast).toHaveBeenCalledOnce()
  })

  it('disables removal when the tray is empty', () => {
    render(<GlossTray items={[]} onRemoveLast={vi.fn()} />)

    expect(screen.getByRole('button', { name: 'Son işareti sil' })).toBeDisabled()
  })
})
