import { FALLBACK_PICTOGRAM, PICTOGRAMS } from './pictogramMap'

type Props = {
  name: string
  /** Turkish label; omit when the pictogram sits next to visible text (decorative). */
  label?: string
  className?: string
}

export function Pictogram({ name, label, className = 'size-16' }: Props) {
  const Icon = PICTOGRAMS[name] ?? FALLBACK_PICTOGRAM
  const svg = <Icon aria-hidden="true" focusable="false" strokeWidth={2.25} className={className} />

  if (label === undefined) {
    return svg
  }
  return (
    <span role="img" aria-label={label} className="inline-flex">
      {svg}
    </span>
  )
}
