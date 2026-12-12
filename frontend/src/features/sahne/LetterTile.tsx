import { useState } from 'react'

import type { Letter } from './fingerspell'

const missing = new Set<string>() // images already found absent, so tiles do not flicker

/** A letter's illustration from `public/tid-harf/`, or the letter itself on a navy tile. */
export function LetterTile({ letter, className = '' }: { letter: Letter; className?: string }) {
  const src = `/tid-harf/${letter.file}.png`
  const [failed, setFailed] = useState(() => missing.has(src))
  return (
    <div className={`overflow-hidden rounded-[0.9em] bg-gece ${className}`}>
      {failed ? (
        <svg viewBox="0 0 100 100" className="size-full" role="img" aria-label={`${letter.char} harfi`}>
          <text x="50" y="54" textAnchor="middle" dominantBaseline="middle" fontSize="62" fontWeight="700" fill="#F5D90A" fontFamily="Atkinson, system-ui, sans-serif">
            {letter.char}
          </text>
        </svg>
      ) : (
        <img
          src={src}
          alt={`${letter.char} harfi: ${letter.hint}`}
          className="size-full object-contain"
          onError={() => {
            missing.add(src)
            setFailed(true)
          }}
        />
      )}
    </div>
  )
}
