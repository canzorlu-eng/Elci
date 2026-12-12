import type { Dashboard } from './dashboardApi'
import { count, interval, pct } from './format'
import { LatencyTable } from './LatencyTable'
import { RankedBars } from './RankedBars'
import { Panel, StatTile } from './StatTile'
import { TierBar } from './TierBar'

const STATUS_LABELS: Record<string, string> = {
  DRAFT: 'Vatandaş onayında',
  CITIZEN_CONFIRMED: 'Görevli onayında',
  APPROVED: 'Kaydedildi',
  REJECTED: 'Vazgeçildi',
}
const STATUS_ORDER = Object.keys(STATUS_LABELS)

interface Props {
  data: Dashboard
  categoryLabel: (category: string) => string
}

/** What the kiosk and desk have done on this device, from anonymous SQLite telemetry. */
export function LivePanel({ data, categoryLabel }: Props) {
  const { requests, recognition } = data
  const drafted = Object.values(requests.by_status).reduce((sum, n) => sum + n, 0)
  const signs = recognition.confident + recognition.ambiguous + recognition.rejected
  return (
    <Panel title="Bu cihazda canlı kullanım" note="Kimlik, adres, görüntü ya da metin saklanmaz; yalnızca sayılar ve süreler.">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile label="Okunan işaret" value={count(signs)} />
        <StatTile label="Oluşturulan talep" value={count(drafted)} />
        <StatTile label="Kaydedilen talep" value={count(requests.by_status.APPROVED ?? 0)} />
        <StatTile
          label="Görevlinin düzelttiği"
          value={requests.staff_edited.n ? pct(requests.staff_edited.value) : '—'}
          detail={requests.staff_edited.n ? interval(requests.staff_edited) : 'Henüz kayıt yok'}
        />
      </div>
      <div className="grid gap-6 xl:grid-cols-2">
        <div>
          <h4 className="mb-2 text-sm font-semibold">İşaret kararları</h4>
          <TierBar tiers={recognition} caption="Kioskta işaret kararları" />
        </div>
        <div>
          <h4 className="mb-2 text-sm font-semibold">Talep durumları</h4>
          <RankedBars
            items={STATUS_ORDER.map((status) => ({ name: status, count: requests.by_status[status] ?? 0 }))}
            label={(status) => STATUS_LABELS[status] ?? status}
            caption="Durumlara göre talepler"
            keepOrder
            empty="Henüz talep yok."
          />
        </div>
        <div>
          <h4 className="mb-2 text-sm font-semibold">Konulara göre talepler</h4>
          <RankedBars items={data.topics} label={categoryLabel} caption="Konulara göre talepler" empty="Henüz talep yok." />
        </div>
        <div>
          <h4 className="mb-2 text-sm font-semibold">Aşama süreleri</h4>
          <LatencyTable latency={data.latency} />
        </div>
      </div>
    </Panel>
  )
}
