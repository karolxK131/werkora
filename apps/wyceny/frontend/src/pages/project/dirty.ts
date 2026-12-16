// Rejestr niezapisanych formularzy edytora wyceny (Dane projektu, Oferta, Narzuty) – ostrzeżenie przed utratą zmian.
const dirty = new Set<string>()

function beforeUnload(e: BeforeUnloadEvent) {
  e.preventDefault()
  e.returnValue = ''
}

export function markDirty(key: string, on: boolean) {
  const had = dirty.size > 0
  if (on) dirty.add(key)
  else dirty.delete(key)
  if (!had && dirty.size > 0) window.addEventListener('beforeunload', beforeUnload)
  if (had && dirty.size === 0) window.removeEventListener('beforeunload', beforeUnload)
}

export const anyDirty = () => dirty.size > 0

/** Pyta o zgodę na porzucenie niezapisanych zmian; true = można przejść dalej. */
export function confirmDiscard(): boolean {
  if (!anyDirty()) return true
  return window.confirm('Masz niezapisane zmiany w tej zakładce. Przejść dalej i je odrzucić?')
}
