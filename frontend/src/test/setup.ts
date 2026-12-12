import '@testing-library/jest-dom/vitest'

import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// Vitest globals are off, so RTL can't auto-register its unmount; do it here.
afterEach(() => {
  cleanup()
})

// Mirror index.html so components are tested in the same language context.
document.documentElement.lang = 'tr'
