import '@testing-library/jest-dom/vitest'

import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach } from 'vitest'

// Vitest globals are off, so RTL can't auto-register its unmount; do it here.
afterEach(() => {
  cleanup()
})

// React reports real bugs (duplicate keys, updates outside act) only through console.error,
// which a passing test would otherwise hide. Any such call fails the test.
const originalError = console.error
let reported: unknown[][] = []

beforeEach(() => {
  reported = []
  console.error = (...args: unknown[]) => {
    reported = [...reported, args]
    originalError(...args)
  }
})

afterEach(() => {
  console.error = originalError
  if (reported.length > 0) {
    throw new Error(`console.error was called: ${reported.map((args) => String(args[0])).join(' | ')}`)
  }
})

// Mirror index.html so components are tested in the same language context.
document.documentElement.lang = 'tr'
