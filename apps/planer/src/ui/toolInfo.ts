import type { ToolId } from '../store/editor'
import type { IconName } from './icons'

export interface ToolInfo {
  name: string
  key: string
  icon: IconName
  /** krótka podpowiedź „co teraz zrobić” – pokazywana w pasku stanu */
  hint: string
}

/** Opis narzędzi w jednym miejscu: przyciski paska, podpowiedzi i pasek stanu. */
export const TOOL_INFO: Record<ToolId, ToolInfo> = {
  select: { name: 'Zaznaczanie', key: 'V', icon: 'select', hint: 'Kliknij element lub przeciągnij ramkę. Shift – dodaj do zaznaczenia.' },
  pan: { name: 'Rączka', key: 'H', icon: 'pan', hint: 'Przeciągnij, aby przesunąć widok. Spacja lub środkowy przycisk działa w każdym narzędziu.' },
  place: { name: 'Wstawianie symbolu', key: '', icon: 'select', hint: 'Kliknij na planie, aby wstawić symbol. Esc kończy wstawianie.' },
  line: { name: 'Linia pomocnicza', key: 'L', icon: 'line', hint: 'Klikaj kolejne punkty. Enter lub dwuklik kończy, Shift – kąt co 15°.' },
  route: { name: 'Trasa przewodu', key: 'T', icon: 'route', hint: 'Prowadź od punktu do punktu – przyciąga do symboli. Enter lub dwuklik kończy.' },
  connection: { name: 'Połączenie punktów', key: 'C', icon: 'connection', hint: 'Kliknij dwa symbole, które chcesz połączyć.' },
  text: { name: 'Opis tekstowy', key: 'O', icon: 'text', hint: 'Kliknij na planie, aby wstawić opis.' },
  measure: { name: 'Pomiar odległości', key: 'M', icon: 'measure', hint: 'Klikaj kolejne punkty. Enter lub dwuklik kończy pomiar.' },
  area: { name: 'Pomiar powierzchni', key: 'P', icon: 'area', hint: 'Klikaj narożniki obszaru. Enter lub dwuklik zamyka obrys.' },
  room: { name: 'Obrys pomieszczenia', key: 'U', icon: 'room', hint: 'Klikaj narożniki pomieszczenia – punkty w obrysie przypiszą się same. Enter lub dwuklik zamyka.' },
  calibrate: { name: 'Kalibracja skali', key: 'K', icon: 'calibrate', hint: 'Wskaż odcinek o znanej długości (np. wymiar na rzucie).' },
}

/** Kolejność przycisków na pasku narzędzi; puste miejsce = separator grupy. */
export const TOOLBAR_TOOLS: (ToolId | null)[] = ['select', 'pan', null, 'line', 'route', 'connection', 'text', null, 'measure', 'area', 'room', 'calibrate']

export function toolTitle(id: ToolId): string {
  const t = TOOL_INFO[id]
  return `${t.name}${t.key ? ` (${t.key})` : ''} – ${t.hint}`
}
