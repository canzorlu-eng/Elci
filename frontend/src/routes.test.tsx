import { render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { describe, expect, it } from 'vitest'

import { routes } from './routes'

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<RouterProvider router={router} />)
}

// Exact strings on purpose: a case-insensitive regex like /işaret/i does NOT
// match "İşaret", because Turkish dotted İ (U+0130) does not case-fold to "i".
const STAGE_HEADING = 'Beyaz Masa · İşaret Dili Masası'

describe('app routes', () => {
  it('redirects the root path to the stage screen', async () => {
    renderAt('/')

    expect(await screen.findByRole('heading', { level: 1, name: STAGE_HEADING })).toBeInTheDocument()
  })

  it.each([
    ['/staff', 'Görevli Ekranı'],
    ['/dashboard', 'Kurumsal Panel'],
    ['/sahne', STAGE_HEADING],
  ])('renders %s', async (path, heading) => {
    renderAt(path)

    expect(await screen.findByRole('heading', { level: 1, name: heading })).toBeInTheDocument()
  })

  it('sends unknown paths to the stage screen', async () => {
    renderAt('/kiosk')

    expect(await screen.findByRole('heading', { level: 1, name: STAGE_HEADING })).toBeInTheDocument()
  })

  it('sets the document language to Turkish for screen readers', () => {
    expect(document.documentElement.lang).toBe('tr')
  })
})
