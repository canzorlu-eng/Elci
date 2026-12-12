import type { Urgency } from '../requests/requestApi'

export const URGENCY_LABELS: Record<Urgency, string> = {
  low: 'Düşük',
  medium: 'Orta',
  high: 'Yüksek',
  critical: 'Kritik',
}
