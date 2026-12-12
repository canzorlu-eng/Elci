import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { ServiceRequest } from '../requests/requestApi'
import { CATEGORIES, WAITING } from './fixtures'
import { StaffReview } from './StaffReview'

function setup(request: ServiceRequest = WAITING) {
  const onApprove = vi.fn()
  render(<StaffReview request={request} categories={CATEGORIES} isSaving={false} onApprove={onApprove} />)
  return { onApprove, user: userEvent.setup() }
}

const SAVE = { name: 'Talebi Kaydet' }

describe('StaffReview', () => {
  it('cannot save before the citizen has confirmed', () => {
    setup({ ...WAITING, status: 'DRAFT', citizen_confirmed: false })

    expect(screen.getByRole('button', SAVE)).toBeDisabled()
    expect(screen.getByText('Vatandaş onayı bekleniyor.')).toBeInTheDocument()
  })

  it('approves the suggestion as is with an empty edit', async () => {
    const { onApprove, user } = setup()

    await user.click(screen.getByRole('button', SAVE))

    expect(onApprove).toHaveBeenCalledWith({})
  })

  it('sends only the fields staff changed', async () => {
    const { onApprove, user } = setup()

    await user.selectOptions(screen.getByLabelText('Aciliyet'), 'high')
    await user.type(screen.getByLabelText('Konum'), '  Kadıköy İskelesi ')
    await user.click(screen.getByRole('button', SAVE))

    expect(onApprove).toHaveBeenCalledWith({ urgency: 'high', location: 'Kadıköy İskelesi' })
  })

  it('moves the department with a new category and shows that category’s rules', async () => {
    const { onApprove, user } = setup()

    await user.selectOptions(screen.getByLabelText('Kategori'), 'su_tesisat')

    expect(screen.getByLabelText('Birim')).toHaveValue('İSKİ')
    expect(screen.getByText('Planlı kesinti olup olmadığı kontrol edilir.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', SAVE))
    expect(onApprove).toHaveBeenCalledWith({ category: 'su_tesisat', department: 'İSKİ' })
  })

  it('shows the signed glosses, the retrieved procedure and the core rules', () => {
    setup()

    expect(screen.getByRole('heading', { name: 'Dün cüzdan ve kimlik kayboldu.' })).toBeInTheDocument()
    expect(screen.getByText('CUZDAN · KIMLIK · YOK · DUN')).toBeInTheDocument()
    expect(screen.getByText('Kayıp Cüzdan ve Kimlik Bildirimi')).toBeInTheDocument()
    expect(screen.getByText('Kimlik kaybı için Nüfus Müdürlüğü yönlendirmesi yapılır.')).toBeInTheDocument()
    expect(screen.getByText('Gerekli bilgi: kaybolma yeri, kaybolma zamanı')).toBeInTheDocument()
  })
})
