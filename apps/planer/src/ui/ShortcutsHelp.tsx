import { create } from 'zustand'
import { allShortcuts } from './shortcuts'

export const useHelp = create<{ open: boolean; set(o: boolean): void }>((set) => ({ open: false, set: (open) => set({ open }) }))

const MOUSE = [
  ['Kółko myszy', 'Powiększanie do kursora'],
  ['Shift + kółko', 'Przewijanie w poziomie'],
  ['Środkowy przycisk / Spacja + przeciąganie', 'Przesuwanie widoku'],
  ['Przeciąganie od lewej do prawej', 'Zaznaczenie elementów w całości w ramce'],
  ['Przeciąganie od prawej do lewej', 'Zaznaczenie elementów przecinanych przez ramkę'],
  ['Shift + klik', 'Dodaj / usuń z zaznaczenia'],
  ['Alt podczas przeciągania', 'Bez przyciągania do siatki'],
  ['Shift podczas przesuwania / rysowania', 'Ruch tylko w poziomie/pionie, kąt co 15°'],
  ['Prawy przycisk', 'Menu kontekstowe (w trakcie rysowania – zakończ linię)'],
]

export function ShortcutsHelp() {
  const { open, set } = useHelp()
  if (!open) return null
  return (
    <div className="dialog-backdrop" onMouseDown={(e) => e.target === e.currentTarget && set(false)}>
      <div className="dialog dialog-center dialog-wide" role="dialog" aria-label="Skróty klawiaturowe" data-testid="shortcuts-help">
        <div className="dialog-title">Skróty klawiaturowe i obsługa myszy</div>
        <table className="rtable help">
          <tbody>
            {[['Ctrl+O', 'Otwórz PDF lub projekt'], ['Ctrl+S / Ctrl+Shift+S', 'Zapisz / Zapisz jako'], ['Ctrl+Shift+E', 'Eksport PDF'], ['Esc', 'Przerwij / wyjdź z narzędzia / odznacz'], ...allShortcuts().filter((s) => s.label).map((s) => [s.keys, s.label])].map(([k, l]) => (
              <tr key={k}><td><kbd>{k}</kbd></td><td>{l}</td></tr>
            ))}
            {MOUSE.map(([k, l]) => <tr key={k}><td>{k}</td><td>{l}</td></tr>)}
          </tbody>
        </table>
        <div className="dialog-actions"><button onClick={() => set(false)}>Zamknij</button></div>
      </div>
    </div>
  )
}
