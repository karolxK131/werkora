import { useState } from 'react'
import { getSymbol } from '../symbols/library'
import { getEditorStore, useEditor } from '../store/editor'
import { setNumber, setPosition, setRotation, setScale, updateSymbolProps } from '../commands/elements'
import { ensureCircuit, ensureRoom } from '../commands/project'
import type { Element, SymbolElement } from '../model/types'
import { NumField, Row, TextField } from './fields'
import { renumberAll, snapSelectionToWallsAction } from '../tools/actions'
import { isWallSymbol } from '../tools/walls'
import { PageScaleSection } from './CalibrationDialog'
import { insertLegend } from '../tools/text'
import { polygonArea, polylineLength } from '../geometry/measure'
import { formatArea, formatLength, pageScale } from './units'
import { LegendPropsSection, LinePropsSection, TextPropsSection } from './LineProps'
import { ProjectSettingsSection, RoomPropsSection } from './RoomProps'
import { setSymbolRoom } from '../commands/rooms'

const st = () => getEditorStore().getState()

function CommonSymbolFields({ els }: { els: SymbolElement[] }) {
  const project = useEditor((s) => s.project)
  const ids = els.map((e) => e.id)
  const same = <T,>(f: (e: SymbolElement) => T): T | undefined => (els.every((e) => f(e) === f(els[0]!)) ? f(els[0]!) : undefined)
  const roomName = project.rooms.find((r) => r.id === same((e) => e.props.roomId))?.name
  const circuitLabel = project.circuits.find((c) => c.id === same((e) => e.props.circuitId))?.label
  const many = els.length > 1
  const wall = els.some((e) => isWallSymbol(e.symbolId))
  return (
    <>
      {wall ? (
        <Row label="Ściana" hint="Przesuwa gniazda i łączniki na najbliższe lico ściany (do ok. 40 px na ekranie) i obraca je do pomieszczenia. Ctrl+Z cofa.">
          <button type="button" data-testid="prop-snap-walls" onClick={() => void snapSelectionToWallsAction()}>
            {many ? 'Przyklej zaznaczone do ścian' : 'Przyklej do ściany'}
          </button>
        </Row>
      ) : null}
      <Row label="Obrót">
        <NumField value={same((e) => e.rotation)} step={15} suffix="°" testId="prop-rotation" placeholder={many ? 'różne' : ''} onCommit={(v) => v !== undefined && st().exec('Obrót', (d) => setRotation(d, ids, v))} />
      </Row>
      <Row label="Skala">
        <NumField value={same((e) => e.scale)} step={0.1} min={0.1} max={10} testId="prop-scale" placeholder={many ? 'różne' : ''} onCommit={(v) => v !== undefined && st().exec('Skala', (d) => setScale(d, ids, v))} />
      </Row>
      <div className="prop-sep">Parametry</div>
      <Row label="Wys. montażu">
        <NumField value={same((e) => e.props.mountingHeightCm)} step={5} min={0} suffix="cm" testId="prop-height" placeholder={many ? 'różne' : ''} onCommit={(v) => st().exec('Wysokość montażu', (d) => updateSymbolProps(d, ids, { mountingHeightCm: v }))} />
      </Row>
      <Row label="Liczba modułów">
        <NumField value={same((e) => e.props.modules)} step={1} min={0} testId="prop-modules" placeholder={many ? 'różne' : ''} onCommit={(v) => st().exec('Liczba modułów', (d) => updateSymbolProps(d, ids, { modules: v }))} />
      </Row>
      <Row label="Zasilanie">
        <TextField value={same((e) => e.props.supply)} list="dl-supply" testId="prop-supply" placeholder={many ? 'różne' : ''} onCommit={(v) => st().exec('Zasilanie', (d) => updateSymbolProps(d, ids, { supply: v || undefined }))} />
      </Row>
      <Row label="Obwód" hint="Wpisz oznaczenie, np. O3 – nowy obwód zostanie utworzony">
        <TextField value={circuitLabel} list="dl-circuits" testId="prop-circuit" placeholder={many ? 'różne' : 'np. O1'} onCommit={(v) => st().exec('Obwód', (d) => updateSymbolProps(d, ids, { circuitId: ensureCircuit(d, v) }))} />
      </Row>
      <Row label="Pomieszczenie" hint="Przypisywane automatycznie z obrysów pomieszczeń. Wpisana nazwa ustawia pomieszczenie ręcznie; wyczyszczenie pola wraca do przypisania automatycznego.">
        <TextField value={roomName} list="dl-rooms" testId="prop-room" placeholder={many ? 'różne' : 'np. Kuchnia'} onCommit={(v) => st().exec('Pomieszczenie', (d) => setSymbolRoom(d, ids, v, ensureRoom))} />
      </Row>
      {roomName ? <div className="pad-x muted small" data-testid="prop-room-mode">{same((e) => !!e.props.roomManual) === false ? 'z obrysu (automatycznie)' : same((e) => !!e.props.roomManual) ? 'wybrane ręcznie' : ''}</div> : null}
      <Row label="Uwagi">
        <TextField multiline value={same((e) => e.props.notes)} testId="prop-notes" onCommit={(v) => st().exec('Uwagi', (d) => updateSymbolProps(d, ids, { notes: v || undefined }))} />
      </Row>
      <datalist id="dl-supply">
        {['230 V', '230 V IP44', '400 V', '400 V 16 A', '400 V 32 A', '24 V DC', '12 V DC'].map((v) => <option key={v} value={v} />)}
      </datalist>
      <datalist id="dl-circuits">{project.circuits.map((c) => <option key={c.id} value={c.label}>{c.name}</option>)}</datalist>
      <datalist id="dl-rooms">{project.rooms.map((r) => <option key={r.id} value={r.name} />)}</datalist>
    </>
  )
}

function CustomParams({ el }: { el: SymbolElement }) {
  const [key, setKey] = useState('')
  const entries = Object.entries(el.props.custom)
  const set = (k: string, v: string | undefined) =>
    st().exec('Parametr dodatkowy', (d) => {
      const e = d.elements[el.id]
      if (e?.type !== 'symbol') return
      if (v === undefined) delete e.props.custom[k]
      else e.props.custom[k] = v
    })
  return (
    <>
      <div className="prop-sep">Dodatkowe informacje</div>
      {entries.map(([k, v]) => (
        <Row key={k} label={k}>
          <span className="row-inline">
            <TextField value={String(v)} onCommit={(nv) => set(k, nv)} testId={`custom-${k}`} />
            <button className="icon" title="Usuń parametr" onClick={() => set(k, undefined)}>×</button>
          </span>
        </Row>
      ))}
      <div className="row-inline pad-x">
        <input placeholder="Nazwa parametru, np. Producent" value={key} onChange={(e) => setKey(e.target.value)} data-testid="custom-new-key"
          onKeyDown={(e) => { if (e.key === 'Enter' && key.trim()) { set(key.trim(), ''); setKey('') } }} />
        <button disabled={!key.trim() || key.trim() in el.props.custom} onClick={() => { set(key.trim(), ''); setKey('') }} data-testid="custom-add">Dodaj</button>
      </div>
    </>
  )
}

function SymbolProps({ el }: { el: SymbolElement }) {
  const def = getSymbol(el.symbolId)
  return (
    <div className="props" data-testid="props-symbol">
      <div className="prop-head">{def?.name ?? el.symbolId}</div>
      <Row label="Numer" hint="Pusty = numer automatyczny">
        <span className="row-inline">
          <TextField value={el.number} testId="prop-number" onCommit={(v) => st().exec('Numer punktu', (d) => setNumber(d, el.id, v))} />
          {el.numberManual ? <button className="icon" title="Przywróć numer automatyczny" data-testid="prop-number-auto" onClick={() => st().exec('Numer automatyczny', (d) => setNumber(d, el.id, ''))}>A</button> : <span className="badge" title="Numer nadany automatycznie">auto</span>}
        </span>
      </Row>
      <Row label="X">
        <NumField value={el.x} step={1} suffix="pt" testId="prop-x" onCommit={(v) => v !== undefined && st().exec('Pozycja X', (d) => setPosition(d, el.id, { x: v, y: el.y }))} />
      </Row>
      <Row label="Y">
        <NumField value={el.y} step={1} suffix="pt" testId="prop-y" onCommit={(v) => v !== undefined && st().exec('Pozycja Y', (d) => setPosition(d, el.id, { x: el.x, y: v }))} />
      </Row>
      <CommonSymbolFields els={[el]} />
      <CustomParams el={el} />
    </div>
  )
}

export function PropertiesPanel() {
  const selection = useEditor((s) => s.selection)
  const elements = useEditor((s) => s.project.elements)
  const els = selection.map((id) => elements[id]).filter((e): e is Element => !!e)
  if (els.length === 0)
    return (
      <div className="props">
        <p className="muted pad">Zaznacz element, aby edytować jego właściwości.</p>
        <div className="pad row-inline">
          <button onClick={renumberAll} data-testid="btn-renumber" title="Nadaj numery automatyczne wszystkim punktom bez numeru ręcznego (wg położenia na planie)">Przenumeruj punkty</button>
          <button onClick={insertLegend} data-testid="btn-legend" title="Wstaw legendę użytych symboli na bieżącej stronie">Wstaw legendę</button>
        </div>
        <PageScaleSection />
        <ProjectSettingsSection />
      </div>
    )
  if (els.length === 1) {
    const el = els[0]!
    if (el.type === 'symbol') return <SymbolProps el={el} />
    if (el.type === 'line') return <LinePropsSection el={el} />
    if (el.type === 'text') return <TextPropsSection el={el} />
    if (el.type === 'legend') return <LegendPropsSection el={el} />
    if (el.type === 'room') return <RoomPropsSection el={el} />
    return <MeasureProps el={el} />
  }
  const syms = els.filter((e): e is SymbolElement => e.type === 'symbol')
  return (
    <div className="props" data-testid="props-multi">
      <div className="prop-head">Zaznaczono {els.length} el.{syms.length !== els.length ? ` (symbole: ${syms.length})` : ''}</div>
      {syms.length ? <CommonSymbolFields els={syms} /> : null}
    </div>
  )
}

function MeasureProps({ el }: { el: import('../model/types').MeasureElement }) {
  const project = useEditor((s) => s.project)
  const sc = pageScale(project, el.page)
  return (
    <div className="props" data-testid="props-measure">
      <div className="prop-head">{el.kind === 'area' ? 'Pomiar powierzchni' : 'Pomiar odległości'}</div>
      <Row label={el.kind === 'area' ? 'Pole' : 'Długość'}>
        <span data-testid="measure-value">{el.kind === 'area' ? formatArea(polygonArea(el.points), sc) : formatLength(polylineLength(el.points), sc)}</span>
      </Row>
      {el.kind === 'area' ? <Row label="Obwód"><span>{formatLength(polylineLength([...el.points, el.points[0]!]), sc)}</span></Row> : null}
      <Row label="Dokładność"><span className={`accuracy acc-${sc.accuracy}`}>{sc.accuracy === 'calibrated' ? 'dokładny' : sc.accuracy === 'declared' ? 'szacunkowy' : 'brak skali'}</span></Row>
    </div>
  )
}
