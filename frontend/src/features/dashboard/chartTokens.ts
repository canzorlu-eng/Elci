// Chart roles (dataviz reference palette, light mode only like the rest of the app).
// Status fills validated on the paper surface: CVD ΔE 8.9, normal-vision ΔE 26.4.
export const STATUS = {
  confident: { fill: '#0aac23', ink: '#ffffff' },
  ambiguous: { fill: '#fbb315', ink: '#0b0b0b' },
  rejected: { fill: '#dc3c3d', ink: '#ffffff' },
} as const

export const SERIES = '#0b4f8a' // one-series marks use the app's wayfinding blue
export const GRID = '#e7e7e7'
export const AXIS = '#c2c2c2'
export const INK_2 = '#666666'

// Sequential blue ramp (steps 100 → 700) for magnitude, light → dark.
export const BLUE_RAMP = ['#cce3fd', '#9dc8f7', '#6aabf1', '#338ced', '#2370cd', '#1757ac', '#0e3d7e']

export function rampColor(share: number): string {
  const step = Math.min(BLUE_RAMP.length - 1, Math.floor(share * BLUE_RAMP.length))
  return BLUE_RAMP[step]
}
