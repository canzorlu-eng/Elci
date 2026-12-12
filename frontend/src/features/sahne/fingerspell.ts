/**
 * The TİD fingerspelling alphabet (parmak alfabesi): 29 letters, each shown as an illustration
 * from `public/tid-harf/<file>.png` when one is there, else as a plain letter tile.
 *
 * Handshapes follow the Türk İşaret Dili Alfabesi chart of Ankara Büyükşehir Belediyesi / EGO's
 * "İşaret Dili Öğreniyorum" project (isaretdili.ego.gov.tr) and Karaca & Bayır (2018, MEB 2015):
 * C, I, L, O, P, U, V are one-handed, the rest two-handed. `hint` describes the handshape: the
 * image's alt text and the brief for drawing it.
 */
export type Letter = { char: string; file: string; hint: string }

const ROWS: [string, string, string][] = [
  ['A', 'A', 'Bir el yukarıdan işaret ve orta parmağını aşağı uzatır; öbür elin işaret parmağı yandan bu iki parmağın arasından geçer.'],
  ['B', 'B', 'İki elin baş ve işaret parmağı uç uca birleşir; biri yukarıdan, öbürü aşağıdan gelir, uçlar ortada değer.'],
  ['C', 'C', 'Tek el; işaret ve baş parmak yana bakan bir “C” yapar, öbür parmaklar kapalı.'],
  ['Ç', 'C2', 'Bir el “C” yapar; öbür elin bir araya gelmiş parmak uçları alttan C’nin baş parmağına değer.'],
  ['D', 'D', 'Bir elin işaret parmağı dik; öbür el “C” yapıp işaret ve baş parmak uçlarıyla bu parmağa yandan değer.'],
  ['E', 'E', 'Bir elin işaret, orta ve yüzük parmağı yana uzanır; öbür elin dik işaret parmağı bu parmakların önünden geçer.'],
  ['F', 'F', 'Bir el yukarıdan işaret parmağını aşağı, baş parmağını yana açar; öbür elin işaret parmağı yandan bu parmağın ortasına değer.'],
  ['G', 'G', 'İki el yumruk, üst üste; üstteki yumruğun baş parmağı üstte.'],
  ['Ğ', 'G2', 'G gibi iki yumruk, üst üste; eller yukarı doğru kalkar.'],
  ['H', 'H', 'Bir el yukarıdan iki parmağını aşağı uzatır; öbür elin işaret parmağı yandan parmak uçlarına değer.'],
  ['I', 'I', 'Tek el; işaret parmağı yukarıda, öbür parmaklar kapalı.'],
  ['İ', 'I2', 'Bir elin işaret parmağı yukarıda; öbür el ucunun üstünde parmak şıklatıp nokta koyar.'],
  ['J', 'J', 'Bir elin işaret parmağı yukarıda; öbür elin baş ve işaret parmağı bu parmağın ucunu tutup kanca çizer.'],
  ['K', 'K', 'Bir elin işaret ve orta parmağı dik; öbür elin iki parmağı yandan bunlara çapraz değer.'],
  ['L', 'L', 'Tek el; işaret parmağı yukarı, baş parmak yana: “L”.'],
  ['M', 'M', 'İki el yukarıdan; ikisi de işaret ve orta parmağını aşağı uzatır (dört parmak).'],
  ['N', 'N', 'İki el yukarıdan; biri iki, öbürü bir parmağını aşağı uzatır (üç parmak).'],
  ['O', 'O', 'Tek el; baş ve işaret parmağı halka yapar, öbür üç parmak açık.'],
  ['Ö', 'O2', 'İki el yan yana, baş ve işaret parmağıyla şıklatır (iki nokta).'],
  ['P', 'P', 'Tek el yukarıdan; işaret parmağı aşağı, orta parmak bükük.'],
  ['R', 'R', 'Bir el yukarıdan düz, parmaklar aşağı; öbür elin işaret parmağı alttan parmak uçlarına değer.'],
  ['S', 'S', 'İki el “C” yapar; biri üstte sağa, öbürü altta sola açık, birlikte “S”.'],
  ['Ş', 'S2', 'S gibi iki “C”; parmak şıklatma eklenir.'],
  ['T', 'T', 'Bir elin işaret parmağı dik; öbür elin işaret parmağı yatay olarak üstüne konur: “T”.'],
  ['U', 'U', 'Tek el; baş ve işaret parmağı yukarı açık bir “U”, öbürleri kapalı.'],
  ['Ü', 'U2', 'Bir el “U” yapar; öbür el üstünde parmak şıklatıp iki nokta koyar.'],
  ['V', 'V', 'Tek el; işaret ve orta parmak “V”.'],
  ['Y', 'Y', 'Bir el “V” yapar; öbür elin dik işaret parmağı önünden geçerek “Y”nin gövdesini yapar.'],
  ['Z', 'Z', 'İki elin işaret parmağı yatay, biri üstte biri altta, çaprazlanarak “Z” çizer.'],
]

export const LETTERS: Letter[] = ROWS.map(([char, file, hint]) => ({ char, file, hint }))
const BY_CHAR = new Map(LETTERS.map((letter) => [letter.char, letter]))

/** Letters outside the Turkish alphabet are spelled with the nearest Turkish one. */
const FOREIGN: Record<string, string> = { Q: 'K', W: 'V', X: 'K' }

export function letterFor(char: string): Letter | null {
  const upper = char.toLocaleUpperCase('tr-TR')
  return BY_CHAR.get(upper) ?? BY_CHAR.get(FOREIGN[upper] ?? '') ?? null
}
