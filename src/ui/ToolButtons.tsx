import { getEditorStore, useEditor, type ToolId } from '../store/editor'
import { useTransient } from '../store/transient'

const TOOLS: { id: ToolId; label: string; title: string }[] = [
  { id: 'select', label: '⬉', title: 'Zaznaczanie (V)' },
  { id: 'pan', label: '✋', title: 'Rączka – przesuwanie widoku (H, lub spacja / środkowy przycisk)' },
]

export function ToolButtons({ more = [] }: { more?: { id: ToolId; label: string; title: string }[] }) {
  const tool = useEditor((s) => s.tool)
  const snap = useTransient((s) => s.snap)
  const setSnap = (p: Partial<typeof snap>) => useTransient.getState().set({ snap: { ...snap, ...p } })
  return (
    <>
      <div className="tb-group">
        {[...TOOLS, ...more].map((t) => (
          <button key={t.id} aria-pressed={tool === t.id} title={t.title} onClick={() => getEditorStore().getState().setTool(t.id)} data-testid={`tool-${t.id}`}>
            {t.label}
          </button>
        ))}
      </div>
      <div className="tb-group">
        <button aria-pressed={snap.grid} onClick={() => setSnap({ grid: !snap.grid })} title="Przyciąganie do siatki (Alt podczas przeciągania wyłącza)" data-testid="snap-grid">Siatka</button>
        <select value={snap.gridMm} onChange={(e) => setSnap({ gridMm: Number(e.target.value) })} title="Krok siatki (mm na wydruku)" data-testid="snap-grid-step">
          {[0.5, 1, 2.5, 5, 10].map((v) => <option key={v} value={v}>{v} mm</option>)}
        </select>
        <button aria-pressed={snap.points} onClick={() => setSnap({ points: !snap.points })} title="Przyciąganie do punktów elementów" data-testid="snap-points">Punkty</button>
      </div>
    </>
  )
}
