import { Pictogram } from '../pictograms/Pictogram'

export interface TrayItem {
  gloss: string
  label_tr: string
  icon: string
}

type Props = {
  items: TrayItem[]
  onRemoveLast: () => void
}

/** Confirmed signs collected one Push-to-Sign capture at a time (Roadmap D2). */
export function GlossTray({ items, onRemoveLast }: Props) {
  return (
    <div className="flex flex-wrap items-center gap-4">
      <ol aria-label="Seçilen işaretler" className="flex min-h-16 flex-wrap gap-3">
        {items.map((item, index) => (
          // Index is part of the key: the same sign may legitimately appear twice.
          <li
            key={`${index}-${item.gloss}`}
            className="flex items-center gap-3 rounded-lg bg-ink px-5 py-3 text-kiosk-sm font-bold text-paper"
          >
            <Pictogram name={item.icon} className="size-8" />
            {item.label_tr}
          </li>
        ))}
      </ol>
      <button
        type="button"
        onClick={onRemoveLast}
        disabled={items.length === 0}
        className="min-h-16 rounded-lg border-4 border-ink px-6 text-kiosk-sm font-semibold disabled:opacity-40"
      >
        Son işareti sil
      </button>
    </div>
  )
}
