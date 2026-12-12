import { useState } from 'react'

import { captureWarnings } from './captureStats'
import { SESSION_KIND, tally, type DebugEntry } from './debugEntries'

function download(entries: DebugEntry[]) {
  const session = { kind: SESSION_KIND, version: 1, saved_at: new Date().toISOString(), captures: entries }
  const url = URL.createObjectURL(new Blob([JSON.stringify(session)], { type: 'application/json' }))
  const link = document.createElement('a')
  link.href = url
  link.download = `elci_capture_${new Date().toISOString().replace(/[:.]/g, '-')}.json`
  link.click()
  URL.revokeObjectURL(url)
}

const pct = (value: number) => `${Math.round(value * 100)}%`

type Props = {
  entries: DebugEntry[]
  label: string
  onLabelChange: (label: string) => void
  onClear: () => void
}

/**
 * `?debug=1`: the live-path diagnosis for the team, never shown to citizens. Landmarks stay in
 * this tab until someone presses download; no video is kept (KVKK). The file holds face-mesh
 * points too, so keep it on the test laptop.
 */
export function DebugPanel({ entries, label, onLabelChange, onClear }: Props) {
  const [showAll, setShowAll] = useState(false)
  const last = entries.at(-1)
  const score = tally(entries)
  const rows = showAll ? entries : entries.slice(-8)

  return (
    <section aria-label="Teşhis paneli" data-captures={entries.length} className="mx-10 mb-10 space-y-4 rounded-xl border-4 border-dashed border-ink p-6 text-base">
      <h2 className="text-xl font-black">Teşhis (yalnızca test)</h2>
      <label className="flex items-center gap-3">
        <span className="font-semibold">Yapılacak işaret:</span>
        <input
          value={label}
          onChange={(event) => onLabelChange(event.target.value)}
          placeholder="örn. CUZDAN"
          className="rounded border-2 border-ink px-2 py-1"
        />
        <span className="text-sm">Space'e basmadan önce yazın; tablo doğru/yanlış sayar.</span>
      </label>

      {last && (
        <div className="space-y-1">
          <p>
            Son kayıt: {last.stats.frames} kare, {last.stats.durationS} sn, <strong>{last.stats.fps} fps</strong>,
            MediaPipe {last.stats.detectMs} ms/kare · vücut {pct(last.stats.pose)} · yüz {pct(last.stats.face)} ·
            <strong> SAĞ el {pct(last.stats.rightHand)}</strong> · <strong>SOL el {pct(last.stats.leftHand)}</strong> ·
            en uzun el boşluğu {last.stats.longestHandGap} kare
          </p>
          {captureWarnings(last.stats).map((warning) => (
            <p key={warning} role="alert" className="font-semibold text-rejected">
              ⚠ {warning}
            </p>
          ))}
        </div>
      )}

      {score.labelled > 0 && (
        <p className="text-lg">
          Etiketli {score.labelled} kayıt: <strong>Top-1 {pct(score.top1 / score.labelled)}</strong> ({score.top1}),
          Top-3 {pct(score.top3 / score.labelled)} ({score.top3})
        </p>
      )}

      {entries.length > 0 && (
        <table className="w-full text-left text-sm">
          <thead>
            <tr>
              <th>#</th><th>Beklenen</th><th>Karar</th><th>Gösterilen</th><th>fps</th><th>El</th><th>Sağ/Sol</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((entry, index) => {
              const number = entries.length - rows.length + index + 1
              const ok = entry.label !== '' && entry.shown[0] === entry.label
              return (
                <tr key={number} className={ok ? 'text-confident' : entry.label ? 'text-rejected' : ''}>
                  <td>{number}</td>
                  <td>{entry.label || '—'}</td>
                  <td>{entry.decision}</td>
                  <td>{entry.shown.join(', ') || '—'}</td>
                  <td>{entry.stats.fps}</td>
                  <td>{pct(entry.stats.anyHand)}</td>
                  <td>{pct(entry.stats.rightHand)} / {pct(entry.stats.leftHand)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      )}

      <div className="flex gap-3">
        <button type="button" disabled={entries.length === 0} onClick={() => download(entries)} className="rounded bg-ink px-4 py-2 text-paper disabled:opacity-40">
          Kayıtları indir (JSON)
        </button>
        {entries.length > 8 && (
          <button type="button" onClick={() => setShowAll((v) => !v)} className="rounded border-2 border-ink px-4 py-2">
            {showAll ? 'Son 8' : `Tümü (${entries.length})`}
          </button>
        )}
        <button type="button" disabled={entries.length === 0} onClick={onClear} className="rounded border-2 border-ink px-4 py-2 disabled:opacity-40">
          Temizle
        </button>
      </div>
    </section>
  )
}
