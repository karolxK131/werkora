/** Napisy w symbolach czytelne po obrocie: obrót o 180° w miejscu, gdy symbol jest obrócony „do góry nogami”. */

/** środek wysokości napisu względem linii bazowej (część rozmiaru czcionki) */
export const TEXT_MID = 0.35

export function textUpsideDown(rotation: number): boolean {
  const r = ((rotation % 360) + 360) % 360
  return r > 90 + 1e-6 && r < 270 - 1e-6
}

/** Po obrocie napisu o 180° wyrównanie do początku i końca zamienia się miejscami (napis zajmuje to samo miejsce). */
export function flipAnchor(a: 'start' | 'middle' | 'end' | undefined): 'start' | 'middle' | 'end' {
  return a === 'start' ? 'end' : a === 'end' ? 'start' : 'middle'
}
