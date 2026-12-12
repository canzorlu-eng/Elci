import { LETTERS } from './fingerspell'
import { LetterTile } from './LetterTile'

/** `/sahne?alfabe`: every letter tile, to check the illustrations in `public/tid-harf/`. */
export function AlphabetSheet() {
  return (
    <main className="sahne min-h-dvh bg-murekkep p-[2em] font-elci text-white">
      <h1 className="text-[2em] font-bold">
        TİD parmak alfabesi <span className="text-sari">· Elçi</span>
      </h1>
      <p className="mt-[0.3em] text-white/70">
        Görseller <code>public/tid-harf/&lt;dosya&gt;.png</code> · görseli olmayan harf sade kart olarak görünür · kaynak: Ankara BB / EGO Türk İşaret Dili Alfabesi
      </p>
      <ol className="mt-[1.5em] grid grid-cols-[repeat(auto-fill,minmax(13em,1fr))] gap-[1em]">
        {LETTERS.map((letter) => (
          <li key={letter.char} className="flex flex-col gap-[0.5em] rounded-[1.1em] bg-gece-2 p-[0.6em]">
            <LetterTile letter={letter} className="aspect-square w-full" />
            <p className="text-[0.85em] leading-snug text-white/80">
              <strong className="text-sari">{letter.char}</strong> · {letter.file}.png — {letter.hint}
            </p>
          </li>
        ))}
      </ol>
    </main>
  )
}
