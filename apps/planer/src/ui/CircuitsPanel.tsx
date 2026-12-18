import { useMemo, useState } from 'react'
import { activeCircuit, getEditorStore, useEditor } from '../store/editor'
import { addCircuit, deleteCircuit, updateCircuit } from '../commands/project'
import { CABLE_CATALOG, KIND_PRESETS, PROTECTIONS, kindPreset } from '../model/circuits'
import { buildReport, type CircuitRow } from '../reports/summary'
import type { Circuit, CircuitKind } from '../model/types'
import { NumField, Row, TextField } from './fields'

const st = () => getEditorStore().getState()
const nf = (n: number | null) => (n === null ? '—' : n.toLocaleString('pl-PL', { minimumFractionDigits: 1, maximumFractionDigits: 1 }))

/** Podpowiedzi typów przewodów (wspólne dla obwodów i tras). */
export function CableList() {
  return <datalist id="dl-cables">{CABLE_CATALOG.map((c) => <option key={c.name} value={c.name}>{c.group}</option>)}</datalist>
}

/**
 * Obwody projektu: dodawanie z podpowiedzią przewodu i zabezpieczenia, aktywny obwód (do niego trafiają nowe punkty i trasy),
 * liczba punktów, metry przewodu, rozdzielnica, spadek napięcia i ostrzeżenia z zestawienia.
 */
export function CircuitsPanel() {
  const project = useEditor((s) => s.project)
  const active = useEditor((s) => activeCircuit(s))
  const [kind, setKind] = useState<CircuitKind>('sockets')
  const [open, setOpen] = useState<string | null>(null)
  const report = useMemo(() => buildReport(project), [project])
  const rows = new Map(report.circuits.map((r) => [r.id, r]))
  const waste = project.settings.cableWastePercent
  const add = () => {
    let id = ''
    st().exec('Nowy obwód', (d) => {
      id = addCircuit(d, kind)
    })
    st().setActiveCircuit(id)
    setOpen(id)
  }
  const circuits = [...project.circuits].sort((a, b) => a.label.localeCompare(b.label, 'pl', { numeric: true }))
  return (
    <div className="circuits" data-testid="circuits-panel">
      <div className="pad row-inline">
        <select value={kind} onChange={(e) => setKind(e.target.value as CircuitKind)} aria-label="Rodzaj nowego obwodu" data-testid="circuit-new-kind">
          {KIND_PRESETS.map((k) => <option key={k.kind} value={k.kind}>{k.label}</option>)}
        </select>
        <button className="primary" onClick={add} data-testid="btn-circuit-add">+ Obwód</button>
      </div>
      {circuits.length === 0 ? (
        <p className="pad-x muted small">Dodaj obwód i kliknij go, żeby był aktywny: wstawiane punkty i rysowane trasy trafią do niego razem z jego przewodem.
          Trasa od punktu do punktu to mostek, trasa do symbolu rozdzielnicy to zasilanie.</p>
      ) : (
        <p className="pad-x muted small">Aktywny obwód: <b data-testid="circuit-active-label">{active ? `${active.label} ${active.name}` : 'brak'}</b>. Metry z rzutu, pionów i zapasów; do zamówienia + {waste}% naddatku.</p>
      )}
      <ul className="circuit-list">
        {circuits.map((c) => (
          <CircuitItem key={c.id} c={c} row={rows.get(c.id)} active={active?.id === c.id} open={open === c.id} waste={waste}
            onToggle={() => setOpen(open === c.id ? null : c.id)} />
        ))}
      </ul>
      <CableList />
      <datalist id="dl-protections">{PROTECTIONS.map((p) => <option key={p} value={p} />)}</datalist>
    </div>
  )
}

function CircuitItem({ c, row, active, open, waste, onToggle }: { c: Circuit; row?: CircuitRow; active: boolean; open: boolean; waste: number; onToggle: () => void }) {
  const up = (label: string, patch: Partial<Omit<Circuit, 'id'>>, merge?: string) => st().exec(label, (d) => updateCircuit(d, c.id, patch), merge)
  const toOrder = row?.routeLengthM ? Math.ceil(row.routeLengthM * (1 + waste / 100) - 1e-9) : null
  const preset = kindPreset(c.kind)
  return (
    <li className={`circuit-item${active ? ' active' : ''}`} data-testid={`circuit-${c.label}`}>
      <div className="circuit-head">
        <button className="circuit-pick" aria-pressed={active} title={active ? 'Aktywny – kliknij, aby wyłączyć' : 'Ustaw jako aktywny: nowe punkty i trasy trafią do tego obwodu'}
          onClick={() => st().setActiveCircuit(active ? null : c.id)} data-testid={`circuit-activate-${c.label}`}>
          <span className="circuit-swatch" style={{ background: c.color }} />
          <b>{c.label}</b> <span className="circuit-name">{c.name}</span>
        </button>
        <button className="icon" onClick={onToggle} aria-expanded={open} title="Edytuj obwód" data-testid={`circuit-edit-${c.label}`}>{open ? '▴' : '▾'}</button>
      </div>
      <div className="circuit-stats small" data-testid={`circuit-stats-${c.label}`}>
        {c.cableType || 'przewód nieokreślony'}{c.protection ? ` · ${c.protection}` : ''} · {row?.points ?? 0} pkt
        {row && row.routeLengthM !== 0 ? <> · <b>{nf(row.routeLengthM)} m</b>{toOrder ? ` (zamówić ${toOrder} m)` : ''}</> : ' · bez tras'}
        {row?.board ? ` · do ${row.board}` : ''}
        {row?.dropPct !== null && row?.dropPct !== undefined ? ` · ΔU ${String(row.dropPct).replace('.', ',')}%` : ''}
      </div>
      {row?.warnings.map((w, i) => <p key={i} className="warn small circuit-warn">{w}</p>)}
      {open && (
        <div className="props circuit-form">
          <Row label="Oznaczenie"><TextField value={c.label} testId="circuit-label" onCommit={(v) => v.trim() && up('Oznaczenie obwodu', { label: v.trim() })} /></Row>
          <Row label="Nazwa"><TextField value={c.name} testId="circuit-name" placeholder="np. Gniazda kuchnia" onCommit={(v) => up('Nazwa obwodu', { name: v })} /></Row>
          <Row label="Rodzaj" hint="Zmiana rodzaju podpowiada przewód i zabezpieczenie, jeśli były puste albo domyślne">
            <select value={c.kind ?? 'other'} data-testid="circuit-kind" onChange={(e) => {
              const k = e.target.value as CircuitKind
              const p = kindPreset(k)
              const old = kindPreset(c.kind)
              up('Rodzaj obwodu', {
                kind: k,
                ...(!c.cableType || c.cableType === old.cable ? { cableType: p.cable } : {}),
                ...(!c.protection || c.protection === old.protection ? { protection: p.protection } : {}),
                ...(!c.name || c.name === old.label ? { name: p.label } : {}),
              })
            }}>
              {KIND_PRESETS.map((k) => <option key={k.kind} value={k.kind}>{k.label}</option>)}
            </select>
          </Row>
          <Row label="Przewód" hint="Trasy obwodu bez własnego typu przewodu liczą się jako ten przewód">
            <TextField value={c.cableType} list="dl-cables" testId="circuit-cable" placeholder="np. YDYp 3×2,5" onCommit={(v) => up('Przewód obwodu', { cableType: v.trim() })} />
          </Row>
          <Row label="Zabezpieczenie"><TextField value={c.protection} list="dl-protections" testId="circuit-protection" placeholder="np. B16" onCommit={(v) => up('Zabezpieczenie obwodu', { protection: v.trim() })} /></Row>
          <Row label="Moc" hint={`Moc obwodu do sprawdzenia spadku napięcia do najdalszego punktu (limit ${preset.dropLimitPct || '—'}%)`}>
            <NumField value={c.powerW} step={100} min={0} suffix="W" testId="circuit-power" onCommit={(v) => up('Moc obwodu', { powerW: v || undefined })} />
          </Row>
          <Row label="Kolor"><input type="color" value={c.color} onChange={(e) => up('Kolor obwodu', { color: e.target.value }, `ccolor:${c.id}`)} /></Row>
          {row?.farthestM !== null && row?.farthestM !== undefined ? <p className="pad-x muted small">Najdalszy punkt: {nf(row.farthestM)} m od rozdzielnicy (rzut i piony).</p> : null}
          <div className="pad row-inline">
            <button onClick={() => {
              if (st().activeCircuitId === c.id) st().setActiveCircuit(null)
              st().exec(`Usuń obwód ${c.label}`, (d) => deleteCircuit(d, c.id))
            }} data-testid="circuit-delete">Usuń obwód</button>
          </div>
        </div>
      )}
    </li>
  )
}

/** Wybór aktywnego obwodu nad planem (obok ulubionych). */
export function ActiveCircuitPicker() {
  const circuits = useEditor((s) => s.project.circuits)
  const active = useEditor((s) => activeCircuit(s))
  if (!circuits.length) return null
  return (
    <label className="active-circuit" title="Aktywny obwód: wstawiane punkty i rysowane trasy trafią do niego">
      <span className="fav-caption">Obwód</span>
      {active ? <span className="circuit-swatch" style={{ background: active.color }} /> : null}
      <select value={active?.id ?? ''} onChange={(e) => st().setActiveCircuit(e.target.value || null)} data-testid="active-circuit">
        <option value="">— brak —</option>
        {[...circuits].sort((a, b) => a.label.localeCompare(b.label, 'pl', { numeric: true })).map((c) => <option key={c.id} value={c.id}>{c.label} {c.name}</option>)}
      </select>
    </label>
  )
}
