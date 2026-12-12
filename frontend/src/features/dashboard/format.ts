import type { Estimate, Rate } from './dashboardApi'

const PERCENT = new Intl.NumberFormat('tr-TR', { style: 'percent', maximumFractionDigits: 1 })
const WHOLE = new Intl.NumberFormat('tr-TR', { maximumFractionDigits: 0 })

export function pct(value: number): string {
  return PERCENT.format(value)
}

export function count(value: number): string {
  return WHOLE.format(value)
}

export function ms(value: number): string {
  return `${WHOLE.format(value)} ms`
}

/** "95% CI" in Turkish: the interval a rate or estimate was reported with. */
export function interval({ ci }: Rate | Estimate): string {
  return `%95 GA ${pct(ci[0])} – ${pct(ci[1])}`
}
