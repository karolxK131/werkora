import { getEditorStore, useEditor } from '../store/editor'
import { updateElement } from '../commands/elements'
import { ensureCircuit } from '../commands/project'
import type { LegendElement, LineElement, LineKind, RouteMethod, TextElement } from '../model/types'
import { ROUTE_METHODS } from '../model/circuits'
import { NumField, Row, TextField } from './fields'
import { polylineLength } from '../geometry/measure'
import { formatLength, pageScale } from './units'
import { CableList } from './CircuitsPanel'
import { routeSelectionAlongWalls, wallsPending } from '../tools/wallRouting'

const st = () => getEditorStore().getState()
const KINDS: { id: LineKind; label: string }[] = [
  { id: 'route', label: 'Trasa przewodu' },
  { id: 'connection', label: 'Połączenie (logiczne)' },
  { id: 'auxiliary', label: 'Linia pomocnicza' },
]

export function LinePropsSection({ el }: { el: LineElement }) {
  const project = useEditor((s) => s.project)
  const up = (label: string, patch: Partial<LineElement>, merge?: string) => st().exec(label, (d) => updateElement<LineElement>(d, el.id, patch), merge)
  const circuit = project.circuits.find((c) => c.id === el.circuitId)
  const from = el.fromElementId ? project.elements[el.fromElementId] : undefined
  const to = el.toElementId ? project.elements[el.toElementId] : undefined
  const scale = pageScale(project, el.page)
  const len = polylineLength(el.points)
  const projectRouteHeight = project.settings.routeHeightCm
  return (
    <div className="props" data-testid="props-line">
      <div className="prop-head">{KINDS.find((k) => k.id === el.kind)?.label}</div>
      <Row label="Rodzaj">
        <select value={el.kind} data-testid="prop-line-kind" onChange={(e) => up('Rodzaj linii', { kind: e.target.value as LineKind, layerId: e.target.value === 'auxiliary' ? 'L-pomocnicze' : 'L-trasy' })}>
          {KINDS.map((k) => <option key={k.id} value={k.id}>{k.label}</option>)}
        </select>
      </Row>
      <Row label="Długość" hint="Liczona z geometrii i kalibracji strony">
        <span data-testid="prop-line-length">{formatLength(len, scale)}</span>
      </Row>
      {el.kind !== 'auxiliary' ? (
        <>
          <Row label="Od / do">
            <span className="muted">{from?.type === 'symbol' ? (from.number ?? '•') : '—'} → {to?.type === 'symbol' ? (to.number ?? '•') : '—'}</span>
          </Row>
          <Row label="Obwód">
            <TextField value={circuit?.label} list="dl-circuits-l" placeholder="np. O1" testId="prop-line-circuit" onCommit={(v) => st().exec('Obwód linii', (d) => {
              const l = d.elements[el.id]
              if (l?.type === 'line') l.circuitId = ensureCircuit(d, v)
            })} />
          </Row>
          <Row label="Przewód">
            <TextField value={el.cableType} list="dl-cables" placeholder={circuit?.cableType ? `${circuit.cableType} (z obwodu)` : 'np. YDYp 3×2,5'} testId="prop-line-cable" onCommit={(v) => up('Typ przewodu', { cableType: v || undefined })} />
          </Row>
          <Row label="Wys. trasy" hint="Wysokość prowadzenia tej trasy; puste = ustawienie projektu. Piony do punktów na końcach liczone są z różnicy wysokości.">
            <NumField value={el.routeHeightCm} step={10} min={0} suffix="cm" placeholder={`${projectRouteHeight} (projekt)`} testId="prop-line-height" onCommit={(v) => up('Wysokość trasy', { routeHeightCm: v })} />
          </Row>
          <div className="pad-x">
            <button onClick={() => {
              const r = routeSelectionAlongWalls(st().selection)
              st().setStatus(r.done ? `Poprowadzono po ścianach: ${r.done}` : wallsPending(el.page) ? 'Ściany strony są jeszcze wykrywane – spróbuj za chwilę.' : 'Nie znaleziono drogi po ścianach między końcami trasy.')
            }} title="Prowadzi trasę od jej początku do końca po licach ścian (strefa instalacyjna wzdłuż ścian)" data-testid="prop-line-wallroute">Poprowadź po ścianach</button>
          </div>
          <Row label="Ułożenie" hint="Sposób ułożenia tej trasy: z niego liczone są bruzdy, peszel i korytka">
            <select value={el.method ?? ''} data-testid="prop-line-method" onChange={(e) => up('Ułożenie trasy', { method: (e.target.value || undefined) as RouteMethod | undefined })}>
              <option value="">{`${ROUTE_METHODS.find((m) => m.id === (project.settings.routeMethod ?? 'plaster'))!.label} (projekt)`}</option>
              {ROUTE_METHODS.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
            </select>
          </Row>
          <Row label="Zapas" hint="Dodatkowy zapas tej trasy, ponad zapas na końcach z ustawień projektu">
            <NumField value={el.reserveMm !== undefined ? el.reserveMm / 1000 : undefined} step={0.5} min={0} suffix="m" testId="prop-line-reserve" onCommit={(v) => up('Zapas przewodu', { reserveMm: v === undefined ? undefined : v * 1000 })} />
          </Row>
        </>
      ) : null}
      <Row label="Opis">
        <TextField value={el.label} testId="prop-line-label" onCommit={(v) => up('Opis linii', { label: v || undefined })} />
      </Row>
      <div className="prop-sep">Styl</div>
      <Row label="Kolor" hint={el.kind !== 'auxiliary' && circuit ? 'Linia przypisana do obwodu ma kolor obwodu' : undefined}>
        <input type="color" value={el.style.color} data-testid="prop-line-color" onChange={(e) => up('Kolor linii', { style: { ...el.style, color: e.target.value } }, `color:${el.id}`)} />
      </Row>
      <Row label="Grubość">
        <NumField value={el.style.width} step={0.1} min={0.1} max={10} suffix="pt" testId="prop-line-width" onCommit={(v) => v !== undefined && up('Grubość linii', { style: { ...el.style, width: v } })} />
      </Row>
      <Row label="Typ linii">
        <select value={el.style.dash} data-testid="prop-line-dash" onChange={(e) => up('Typ linii', { style: { ...el.style, dash: e.target.value as LineElement['style']['dash'] } })}>
          <option value="solid">ciągła</option>
          <option value="dashed">kreskowa</option>
          <option value="dotted">kropkowa</option>
          <option value="dashdot">kreska-kropka</option>
        </select>
      </Row>
      <datalist id="dl-circuits-l">{project.circuits.map((c) => <option key={c.id} value={c.label} />)}</datalist>
      <CableList />
    </div>
  )
}

export function TextPropsSection({ el }: { el: TextElement }) {
  const up = (label: string, patch: Partial<TextElement>, merge?: string) => st().exec(label, (d) => updateElement<TextElement>(d, el.id, patch), merge)
  return (
    <div className="props" data-testid="props-text">
      <div className="prop-head">Opis</div>
      <Row label="Treść"><TextField multiline value={el.text} testId="prop-text" onCommit={(v) => up('Treść opisu', { text: v || ' ' })} /></Row>
      <Row label="Rozmiar"><NumField value={el.size} step={1} min={2} max={72} suffix="pt" onCommit={(v) => v && up('Rozmiar tekstu', { size: v })} /></Row>
      <Row label="Obrót"><NumField value={el.rotation} step={15} suffix="°" onCommit={(v) => v !== undefined && up('Obrót tekstu', { rotation: v })} /></Row>
      <Row label="Kolor"><input type="color" value={el.color} onChange={(e) => up('Kolor tekstu', { color: e.target.value }, `color:${el.id}`)} /></Row>
    </div>
  )
}

export function LegendPropsSection({ el }: { el: LegendElement }) {
  const up = (label: string, patch: Partial<LegendElement>) => st().exec(label, (d) => updateElement<LegendElement>(d, el.id, patch))
  return (
    <div className="props" data-testid="props-legend">
      <div className="prop-head">Legenda</div>
      <Row label="Tytuł"><TextField value={el.title} onCommit={(v) => up('Tytuł legendy', { title: v })} /></Row>
      <Row label="Zakres">
        <select value={el.scope} data-testid="prop-legend-scope" onChange={(e) => up('Zakres legendy', { scope: e.target.value as LegendElement['scope'] })}>
          <option value="page">elementy z tej strony</option>
          <option value="project">cały projekt</option>
        </select>
      </Row>
      <Row label="Skala"><NumField value={el.scale} step={0.1} min={0.3} max={5} onCommit={(v) => v && up('Skala legendy', { scale: v })} /></Row>
    </div>
  )
}
