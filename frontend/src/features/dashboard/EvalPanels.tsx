import { ConfusionHeatmap } from './ConfusionHeatmap'
import { CoverageChart } from './CoverageChart'
import type { ClassifierSnapshot, RagSnapshot, SlrSnapshot } from './dashboardApi'
import { count, interval, ms, pct } from './format'
import { RankedBars } from './RankedBars'
import { Panel, StatTile } from './StatTile'
import { TierBar } from './TierBar'

const WEAKEST = 10

function runNote(createdAt: string): string {
  return `Son değerlendirme: ${new Date(createdAt).toLocaleString('tr-TR')}`
}

export function SlrPanel({ snap, createdAt }: { snap: SlrSnapshot; createdAt: string }) {
  return (
    <Panel
      title="İşaret tanıma — işaretçiden bağımsız test"
      note={`${snap.signers.length} test işaretçisi eğitimde hiç görülmedi. ${runNote(createdAt)}`}
    >
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile label={`Top-1 (${snap.classes} işaret)`} value={pct(snap.top1.value)} detail={`${interval(snap.top1)} · n=${count(snap.top1.n)}`} />
        <StatTile label="Top-5" value={pct(snap.top5.value)} detail={interval(snap.top5)} />
        <StatTile label="Macro-F1" value={pct(snap.macro_f1.value)} detail={`${interval(snap.macro_f1)} (bootstrap)`} />
        <StatTile
          label="Sözlük dışı işarete “emin” yanıt"
          value={pct(snap.oov.false_accept.value)}
          detail={`${interval(snap.oov.false_accept)} · ${count(snap.oov.clips)} klip`}
        />
      </div>
      <div className="grid gap-6 xl:grid-cols-2">
        <div>
          <h4 className="mb-2 text-sm font-semibold">Karar dağılımı (sözlük içi klipler)</h4>
          <TierBar tiers={snap.tiers} caption="Test kliplerinde karar dağılımı" />
          <p className="mt-2 text-sm text-ink/70">
            “Emin” yanıtların doğruluğu {pct(snap.confident_precision.value)} ({interval(snap.confident_precision)}).
          </p>
        </div>
        <div>
          <h4 className="mb-2 text-sm font-semibold">Reddetme ile doğruluk dengesi</h4>
          <CoverageChart points={snap.coverage} operating={snap.operating_point} />
          <p className="mt-2 text-sm text-ink/70">
            Eğri yalnızca ilk tahminin güvenine göre reddeder. Kiosk ayrıca sözlük dışı işaretleri ayıklar; bu
            birkaç doğru klibi de reddettiği için nokta eğrinin biraz altında kalır, karşılığında sözlük dışı
            işarete “emin” yanıt {pct(snap.oov.false_accept.value)} ile sınırlı kalır.
          </p>
        </div>
      </div>
      <div className="grid gap-6 xl:grid-cols-[1fr_auto]">
        <div>
          <h4 className="mb-2 text-sm font-semibold">En düşük duyarlılık ({WEAKEST} işaret)</h4>
          <RankedBars
            items={snap.per_class.slice(0, WEAKEST).map((c) => ({ name: c.label, count: c.recall }))}
            caption="En düşük duyarlılıklı işaretler"
            keepOrder
            format={pct}
            scaleMax={1}
            empty="Sınıf yok."
          />
        </div>
        <div>
          <h4 className="mb-2 text-sm font-semibold">Karışıklık matrisi</h4>
          <ConfusionHeatmap confusion={snap.confusion} />
        </div>
      </div>
    </Panel>
  )
}

export function ClassifierPanel({ snap, createdAt }: { snap: ClassifierSnapshot; createdAt: string }) {
  return (
    <Panel title="Metin sınıflandırma ve yönlendirme" note={runNote(createdAt)}>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile label="Kategori doğruluğu" value={pct(snap.category.accuracy.value)} detail={`${interval(snap.category.accuracy)} · ${snap.category.dataset}`} />
        <StatTile label="Doğru birime yönlendirme" value={pct(snap.routing_accuracy.value)} detail={`${interval(snap.routing_accuracy)} · güven < %50 ise Beyaz Masa`} />
        <StatTile label="Kategori Macro-F1" value={pct(snap.category.macro_f1.value)} detail={interval(snap.category.macro_f1)} />
        <StatTile label="Şikâyet / övgü (Veri Seti #6)" value={pct(snap.complaint.accuracy.value)} detail={`${interval(snap.complaint.accuracy)} · ${snap.complaint.dataset}`} />
      </div>
    </Panel>
  )
}

export function RagPanel({ snap, createdAt }: { snap: RagSnapshot; createdAt: string }) {
  return (
    <Panel title="Prosedür arama (RAG)" note={`${snap.eval_set}. ${runNote(createdAt)}`}>
      <table className="w-full border-collapse text-left text-sm tabular-nums">
        <caption className="sr-only">Arama ayarlarının karşılaştırması</caption>
        <thead>
          <tr className="text-ink/70">
            <th className="py-2 font-semibold">Ayar</th>
            <th className="py-2 text-right font-semibold">Recall@3</th>
            <th className="py-2 text-right font-semibold">MRR@3</th>
            <th className="py-2 text-right font-semibold">p50 / p95</th>
          </tr>
        </thead>
        <tbody>
          {snap.settings.map((s) => (
            <tr key={s.name} className="border-t border-ink/10">
              <th className="py-2 font-normal">{s.name}</th>
              <td className="py-2 text-right">
                {pct(s.recall_at_3.value)} <span className="text-ink/60">({interval(s.recall_at_3)})</span>
              </td>
              <td className="py-2 text-right">{s.mrr_at_3.toFixed(3)}</td>
              <td className="py-2 text-right">
                {ms(s.rag_ms.p50)} / {ms(s.rag_ms.p95)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  )
}
