import { getEditorStore, useEditor } from '../store/editor'
import { deleteElements, setScale } from '../commands/elements'
import { renameRoom } from '../commands/rooms'
import { polygonArea, polylineLength } from '../geometry/measure'
import type { ProjectSettings, RoomElement, RouteMethod } from '../model/types'
import { ROUTE_METHODS } from '../model/circuits'
import { NumField, Row, TextField } from './fields'
import { formatArea, formatLength, pageScale } from './units'
import { roomColor } from './roomStyle'

const st = () => getEditorStore().getState()

export function RoomPropsSection({ el }: { el: RoomElement }) {
  const project = useEditor((s) => s.project)
  const room = project.rooms.find((r) => r.id === el.roomId)
  const sc = pageScale(project, el.page)
  const points = Object.values(project.elements).filter((e) => e.type === 'symbol' && e.props.roomId === el.roomId).length
  const outlines = Object.values(project.elements).filter((e) => e.type === 'room' && e.roomId === el.roomId).length
  return (
    <div className="props" data-testid="props-room">
      <div className="prop-head"><span className="swatch" style={{ background: roomColor(el.roomId) }} /> Pomieszczenie</div>
      <Row label="Nazwa">
        <TextField value={room?.name} testId="prop-room-name" onCommit={(v) => {
          let ok = true
          st().exec('Nazwa pomieszczenia', (d) => { ok = renameRoom(d, el.roomId, v) })
          if (!ok) st().setStatus(v.trim() ? `Pomieszczenie „${v.trim()}” już istnieje – wybierz inną nazwę.` : 'Nazwa pomieszczenia nie może być pusta.')
        }} />
      </Row>
      <Row label="Wysokość" hint="Wysokość pomieszczenia (informacyjnie)">
        <NumField value={room?.heightCm} step={5} min={0} suffix="cm" testId="prop-room-height" onCommit={(v) => st().exec('Wysokość pomieszczenia', (d) => {
          const r = d.rooms.find((x) => x.id === el.roomId)
          if (!r) return
          if (v === undefined) delete r.heightCm
          else r.heightCm = v
        })} />
      </Row>
      <Row label="Powierzchnia"><span data-testid="prop-room-area">{formatArea(polygonArea(el.points), sc)}</span></Row>
      <Row label="Obwód"><span>{formatLength(polylineLength([...el.points, el.points[0]!]), sc)}</span></Row>
      <Row label="Punkty" hint="Symbole przypisane do tego pomieszczenia (automatycznie z obrysu lub ręcznie)"><span data-testid="prop-room-points">{points}</span></Row>
      {outlines > 1 ? <p className="pad-x muted small">Pomieszczenie ma {outlines} obrysy (np. kształt L albo kopie na innych stronach) – powierzchnia w zestawieniu jest ich sumą.</p> : null}
      <div className="pad row-inline">
        <button onClick={() => st().exec('Usuń obrys pomieszczenia', (d) => deleteElements(d, [el.id]))} data-testid="btn-room-delete">Usuń obrys</button>
      </div>
    </div>
  )
}

/** Ustawienia projektu – widoczne, gdy nic nie jest zaznaczone. */
export function ProjectSettingsSection() {
  const settings = useEditor((s) => s.project.settings)
  const up = (label: string, patch: Partial<ProjectSettings>) => st().exec(label, (d) => {
    for (const [k, v] of Object.entries(patch) as [keyof ProjectSettings, unknown][]) if (d.settings[k] !== v) (d.settings as Record<string, unknown>)[k] = v
  })
  const applyScaleToAll = () => {
    const s = st()
    const ids = Object.values(s.project.elements).filter((e) => e.type === 'symbol' && e.scale !== settings.symbolScale).map((e) => e.id)
    if (!ids.length) return s.setStatus('Wszystkie symbole mają już tę skalę.')
    s.exec(`Skala ${ids.length} symboli`, (d) => setScale(d, ids, settings.symbolScale))
    s.setStatus(`Zmieniono skalę ${ids.length} symboli na ${settings.symbolScale}.`)
  }
  return (
    <div data-testid="project-settings">
      <div className="prop-sep">Projekt – przewody</div>
      <Row label="Wys. tras" hint="Domyślna wysokość prowadzenia tras: pion do punktu = |wysokość trasy − wysokość montażu|. Np. 250 cm pod stropem, 0 w posadzce. Trasa może mieć własną wartość.">
        <NumField value={settings.routeHeightCm} step={10} min={0} suffix="cm" testId="set-route-height" onCommit={(v) => v !== undefined && up('Wysokość tras', { routeHeightCm: v })} />
      </Row>
      <Row label="Zapas w puszce" hint="Zapas przewodu na każdym końcu trasy podłączonym do punktu (podłączenie osprzętu); przy rozdzielnicy – osobny zapas poniżej">
        <NumField value={settings.endReserveCm} step={5} min={0} suffix="cm" testId="set-end-reserve" onCommit={(v) => v !== undefined && up('Zapas na końcach tras', { endReserveCm: v })} />
      </Row>
      <Row label="Zapas przy RG" hint="Zapas przewodu na końcu trasy przy rozdzielnicy (podłączenie aparatów); na pozostałych końcach – zapas na końcu">
        <NumField value={settings.boardReserveCm ?? settings.endReserveCm} step={10} min={0} suffix="cm" testId="set-board-reserve" onCommit={(v) => v !== undefined && up('Zapas przy rozdzielnicy', { boardReserveCm: v })} />
      </Row>
      <Row label="Ułożenie" hint="Domyślny sposób ułożenia tras – z niego liczone są bruzdy, peszel i korytka; trasa może mieć własny">
        <select value={settings.routeMethod ?? 'plaster'} data-testid="set-route-method" onChange={(e) => up('Sposób ułożenia tras', { routeMethod: e.target.value as RouteMethod })}>
          {ROUTE_METHODS.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
        </select>
      </Row>
      <Row label="Naddatek" hint="Naddatek przy zamawianiu przewodów w zestawieniu materiałów">
        <NumField value={settings.cableWastePercent} step={1} min={0} max={100} suffix="%" testId="set-waste" onCommit={(v) => v !== undefined && up('Naddatek przewodów', { cableWastePercent: v })} />
      </Row>
      <div className="prop-sep">Projekt – symbole</div>
      <Row label="Skala symboli" hint="Skala nowo wstawianych symboli (1 = ok. 4–5 mm na wydruku). Mniejsza wartość pomaga na gęstych rzutach w małej skali.">
        <NumField value={settings.symbolScale} step={0.1} min={0.1} max={10} testId="set-symbol-scale" onCommit={(v) => v !== undefined && up('Skala symboli', { symbolScale: Math.min(10, Math.max(0.1, v)) })} />
      </Row>
      <div className="pad row-inline">
        <button onClick={applyScaleToAll} data-testid="btn-apply-scale">Zastosuj do wszystkich symboli</button>
      </div>
    </div>
  )
}
