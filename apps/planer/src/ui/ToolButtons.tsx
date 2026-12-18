import { getEditorStore, useEditor } from '../store/editor'
import { useTransient } from '../store/transient'
import { Icon } from './icons'
import { TOOLBAR_TOOLS, TOOL_INFO, toolTitle } from './toolInfo'

/** Grupy narzędzi (ikony) + przełączniki przyciągania. */
export function ToolButtons() {
  const tool = useEditor((s) => s.tool)
  const snap = useTransient((s) => s.snap)
  const setSnap = (p: Partial<typeof snap>) => useTransient.getState().set({ snap: { ...snap, ...p } })
  const groups: (typeof TOOLBAR_TOOLS)[] = [[]]
  for (const id of TOOLBAR_TOOLS) {
    if (id === null) groups.push([])
    else groups[groups.length - 1]!.push(id)
  }
  return (
    <>
      {groups.map((g, i) => (
        <div className="tb-group" key={i}>
          {g.map((id) => (
            <button
              key={id}
              className="tool-btn"
              aria-pressed={tool === id}
              aria-label={TOOL_INFO[id!].name}
              title={toolTitle(id!)}
              onClick={() => getEditorStore().getState().setTool(id!)}
              data-testid={`tool-${id}`}
            >
              <Icon name={TOOL_INFO[id!].icon} />
            </button>
          ))}
        </div>
      ))}
      <div className="tb-group" role="group" aria-label="Przyciąganie">
        <span className="tb-caption">Przyciąganie</span>
        <button className="toggle" aria-pressed={snap.grid} onClick={() => setSnap({ grid: !snap.grid })} title="Przyciąganie do siatki (Alt podczas przeciągania wyłącza)" data-testid="snap-grid">Siatka</button>
        <select value={snap.gridMm} onChange={(e) => setSnap({ gridMm: Number(e.target.value) })} title="Krok siatki (mm na wydruku)" aria-label="Krok siatki" data-testid="snap-grid-step">
          {[0.5, 1, 2.5, 5, 10].map((v) => <option key={v} value={v}>{v} mm</option>)}
        </select>
        <button className="toggle" aria-pressed={snap.points} onClick={() => setSnap({ points: !snap.points })} title="Przyciąganie do punktów elementów" data-testid="snap-points">Punkty</button>
        <button className="toggle" aria-pressed={snap.walls} onClick={() => setSnap({ walls: !snap.walls })} title="Symbole ścienne (gniazda, łączniki, kinkiety…) przyklejają się do ścian i obracają zgodnie z nimi – ściany z rysunku PDF, obrysów pomieszczeń i linii pomocniczych. Alt wyłącza chwilowo." data-testid="snap-walls">Ściany</button>
        <button className="toggle" aria-pressed={snap.wallRoute} onClick={() => setSnap({ wallRoute: !snap.wallRoute })} title="Trasa narysowana dwoma kliknięciami (od punktu do punktu) sama prowadzi się po ścianach, w strefie instalacyjnej. Kliknięcie punktów pośrednich = własna droga." data-testid="snap-wall-route">Trasy</button>
      </div>
    </>
  )
}
