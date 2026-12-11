/**
 * Rodzaj ostatnio użytego wskaźnika (mysz, pióro, palec). Palcem trudniej trafić w mały cel,
 * więc tolerancje trafienia, przyciągania i uchwytów są wtedy większe.
 */
export type PointerKind = 'mouse' | 'pen' | 'touch'

let kind: PointerKind = 'mouse'

export function setPointerKind(k: string): void {
  kind = k === 'touch' ? 'touch' : k === 'pen' ? 'pen' : 'mouse'
}

export function pointerKind(): PointerKind {
  return kind
}

/** Mnożnik tolerancji w px ekranu dla bieżącego wskaźnika. */
export function slop(): number {
  return kind === 'touch' ? 2.5 : kind === 'pen' ? 1.5 : 1
}
