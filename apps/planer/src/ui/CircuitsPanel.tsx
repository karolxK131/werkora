import { useMemo, useState } from 'react'
import { activeCircuit, getEditorStore, useEditor } from '../store/editor'
import { addCircuit, deleteCircuit, updateCircuit } from '../commands/project'
import { CABLE_CATALOG, KIND_PRESETS, PHASES, PROTECTIONS, balancePhases, isThreePhaseCircuit, kindPreset, phaseAsymmetryPct, phaseLoads } from '../model/circuits'
import { buildReport, type CircuitRow } from '../reports/summary'
import type { Circuit, CircuitKind, Phase, ProjectSettings } from '../model/types'
import { autoRcdGroups, boardSettings, buildBoardDiagram, type BoardDiagram } from '../reports/boardDiagram'
import { NumField, Row, TextField } from './fields'
import { useTransient } from '../store/transient'
import { getSymbol } from '../symbols/library'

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
  const [board, setBoard] = useState(false)
  const report = useMemo(() => buildReport(project), [project])
  const rows = new Map(report.circuits.map((r) => [r.id, r]))
  const waste = project.settings.cableWastePercent
  // punkty instalacji bez obwodu (bez rozdzielnic i oznaczeń pomocniczych)
  const unassigned = Object.values(project.elements).filter((e) => e.type === 'symbol' && !e.props.circuitId && !['board', 'other'].includes(getSymbol(e.symbolId)?.countAs ?? 'other')).map((e) => e.id)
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
      {board && <BoardDialog onClose={() => setBoard(false)} />}
      {circuits.length === 0 ? (
        <ol className="pad-x muted small circuit-howto" data-testid="circuit-howto">
          <li>Wybierz rodzaj i dodaj obwód – staje się aktywny.</li>
          <li>Wstawiaj punkty – trafiają do aktywnego obwodu.</li>
          <li>Rysuj trasy (T): od rozdzielnicy do punktu (zasilanie) i od punktu do punktu (mostki). Dwa kliknięcia – trasa sama idzie po ścianach.</li>
          <li>Długości, punkty, aparaty i robocizna liczą się same – „Do Wycen” w Zestawieniu.</li>
        </ol>
      ) : (
        <>
          <div className="circuit-tools">
            <button onClick={() => setBoard(true)} data-testid="btn-board">Schemat rozdzielnicy</button>
            <label className="small" title="Opis przy każdej trasie: obwód, przewód i długość – na planie i w PDF">
              <input type="checkbox" checked={project.settings.routeLabels !== false} data-testid="toggle-route-labels"
                onChange={(e) => st().exec('Opisy tras', (d) => { d.settings.routeLabels = e.target.checked })} /> Opisy tras
            </label>
          </div>
          <Totals count={project.circuits.length} circuits={report.circuits} unassigned={unassigned} waste={waste} />
          <p className="pad-x muted small">Aktywny: <b data-testid="circuit-active-label">{active ? `${active.label} ${active.name}` : 'brak'}</b> · klawisze , i . zmieniają obwód, najechanie na obwód podświetla go na planie.</p>
        </>
      )}
      {circuits.length ? <PhaseSummary circuits={circuits} /> : null}
      <ul className="circuit-list">
        {circuits.map((c) => (
          <CircuitItem key={c.id} c={c} row={rows.get(c.id)} active={active?.id === c.id} open={open === c.id} waste={waste}
            onToggle={() => setOpen(open === c.id ? null : c.id)} />
        ))}
      </ul>
      <CableList />
      <datalist id="dl-rcd">{[...new Set(['RCD1', 'RCD2', 'RCD3', ...project.circuits.map((c) => c.rcd).filter(Boolean)])].map((r) => <option key={r} value={r} />)}</datalist>
      <datalist id="dl-protections">{PROTECTIONS.map((p) => <option key={p} value={p} />)}</datalist>
    </div>
  )
}

function CircuitItem({ c, row, active, open, waste, onToggle }: { c: Circuit; row?: CircuitRow; active: boolean; open: boolean; waste: number; onToggle: () => void }) {
  const up = (label: string, patch: Partial<Omit<Circuit, 'id'>>, merge?: string) => st().exec(label, (d) => updateCircuit(d, c.id, patch), merge)
  const toOrder = row?.routeLengthM ? Math.ceil(row.routeLengthM * (1 + waste / 100) - 1e-9) : null
  const preset = kindPreset(c.kind)
  return (
    <li className={`circuit-item${active ? ' active' : ''}`} data-testid={`circuit-${c.label}`}
      onMouseEnter={() => useTransient.getState().set({ hoverCircuit: c.id })} onMouseLeave={() => useTransient.getState().set({ hoverCircuit: null })}>
      <div className="circuit-head">
        <button className="circuit-pick" aria-pressed={active} title={active ? 'Aktywny – kliknij, aby wyłączyć' : 'Ustaw jako aktywny: nowe punkty i trasy trafią do tego obwodu'}
          onClick={() => st().setActiveCircuit(active ? null : c.id)} data-testid={`circuit-activate-${c.label}`}>
          <span className="circuit-swatch" style={{ background: c.color }} />
          <b>{c.label}</b> <span className="circuit-name">{c.name}</span>
        </button>
        {row?.warnings.length ? <span className="circuit-badge" title={row.warnings.join('\n')} data-testid={`circuit-warn-count-${c.label}`}>{row.warnings.length}</span> : null}
        <button className="icon" onClick={() => selectCircuit(c.id)} title="Zaznacz punkty i trasy obwodu na planie" aria-label={`Zaznacz obwód ${c.label}`} data-testid={`circuit-select-${c.label}`}>⌖</button>
        <button className="icon" onClick={onToggle} aria-expanded={open} title="Edytuj obwód" data-testid={`circuit-edit-${c.label}`}>{open ? '▴' : '▾'}</button>
      </div>
      <div className="circuit-stats small" data-testid={`circuit-stats-${c.label}`}>
        {c.kind !== 'lowvoltage' ? <span className="phase-tag" data-testid={`circuit-phase-${c.label}`}>{isThreePhaseCircuit(c) ? 'L1L2L3' : (c.phase ?? '—')}</span> : null}
        {c.cableType || 'przewód nieokreślony'}{c.protection ? ` · ${c.protection}` : ''}{c.rcd ? ` · ${c.rcd}` : ''} · {row?.points ?? 0} pkt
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
          {c.kind !== 'lowvoltage' && !isThreePhaseCircuit(c) ? (
            <Row label="Faza" hint="Faza obwodu 1-fazowego; „Rozłóż na fazy” ustawia wszystkie obwody tak, żeby obciążenie faz było równe">
              <select value={c.phase ?? ''} data-testid="circuit-phase" onChange={(e) => up('Faza obwodu', { phase: (e.target.value || undefined) as Phase | undefined })}>
                <option value="">— brak —</option>
                {PHASES.map((p) => <option key={p} value={p}>{p}</option>)}
              </select>
            </Row>
          ) : null}
          {c.kind !== 'lowvoltage' ? (
            <Row label="Różnicówka" hint="Grupa wyłącznika różnicowoprądowego na schemacie rozdzielnicy, np. RCD1; puste = obwód bez różnicówki">
              <TextField value={c.rcd} list="dl-rcd" testId="circuit-rcd" placeholder="np. RCD1" onCommit={(v) => up('Różnicówka obwodu', { rcd: v.trim().toUpperCase() })} />
            </Row>
          ) : null}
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

/** Przełącznik „Trasy po ścianach” i wybór aktywnego obwodu nad planem (obok ulubionych). */
export function ActiveCircuitPicker() {
  const circuits = useEditor((s) => s.project.circuits)
  const active = useEditor((s) => activeCircuit(s))
  const wallRoute = useTransient((s) => s.snap.wallRoute)
  const focus = useTransient((s) => s.circuitFocus)
  const toggle = (
    <button className="toggle wall-route-toggle" aria-pressed={wallRoute} onClick={() => useTransient.getState().set({ snap: { ...useTransient.getState().snap, wallRoute: !wallRoute } })}
      title="Trasa narysowana dwoma kliknięciami (od punktu do punktu) sama prowadzi się po ścianach, w strefie instalacyjnej. Kliknięcie punktów pośrednich = własna droga." data-testid="snap-wall-route">Trasy po ścianach</button>
  )
  if (!circuits.length) return toggle
  return (
    <>
    {toggle}
    <label className="active-circuit" title="Aktywny obwód: wstawiane punkty i rysowane trasy trafią do niego">
      <span className="fav-caption">Obwód</span>
      {active ? <span className="circuit-swatch" style={{ background: active.color }} /> : null}
      <select value={active?.id ?? ''} onChange={(e) => st().setActiveCircuit(e.target.value || null)} data-testid="active-circuit">
        <option value="">— brak —</option>
        {[...circuits].sort((a, b) => a.label.localeCompare(b.label, 'pl', { numeric: true })).map((c) => <option key={c.id} value={c.id}>{c.label} {c.name}</option>)}
      </select>
    </label>
    <button className="toggle" aria-pressed={focus} onClick={() => useTransient.getState().set({ circuitFocus: !focus })} title="Wyróżnij aktywny obwód – pozostałe punkty i trasy przygaszone" data-testid="toggle-circuit-focus">Wyróżnij</button>
    </>
  )
}

/** Obciążenie faz L1/L2/L3 z mocy obwodów i przycisk wyrównania. */
function PhaseSummary({ circuits }: { circuits: Circuit[] }) {
  const l = phaseLoads(circuits)
  const max = Math.max(l.L1, l.L2, l.L3, 1)
  const asym = phaseAsymmetryPct(l)
  const balance = () => {
    const plan = balancePhases(circuits)
    st().exec('Rozłóż obwody na fazy', (d) => {
      for (const c of d.circuits) if (plan[c.id]) c.phase = plan[c.id]
    })
  }
  const kw = (w: number) => (w / 1000).toLocaleString('pl-PL', { maximumFractionDigits: 1 })
  return (
    <div className="phase-summary" data-testid="phase-summary">
      {PHASES.map((p) => (
        <div key={p} className="phase-row">
          <span className="phase-name">{p}</span>
          <span className="phase-bar"><span style={{ width: `${(l[p] / max) * 100}%` }} /></span>
          <span className="phase-kw" data-testid={`phase-${p}`}>{kw(l[p])} kW</span>
        </div>
      ))}
      <div className="row-inline small">
        <span className={asym > 20 ? 'warn' : 'muted'} data-testid="phase-asym">Asymetria {asym}%{l.unassigned ? ` · ${kw(l.unassigned)} kW bez fazy` : ''}</span>
        <button style={{ marginLeft: 'auto' }} onClick={balance} title="Przypisz obwody 1-fazowe do faz tak, żeby obciążenie było jak najrówniejsze" data-testid="btn-balance-phases">Rozłóż na fazy</button>
      </div>
      {l.assumed ? <p className="muted small" style={{ margin: 0 }}>Część obwodów bez mocy – przyjęto moc zakładaną (oświetlenie 0,3 kW, gniazda 1,5 kW, urządzenie 2 kW, siła 6 kW). Wpisz moc w obwodzie, żeby bilans był dokładny.</p> : null}
    </div>
  )
}

/** Rysunek schematu (te same prymitywy co w PDF). */
export function BoardSvg({ d }: { d: BoardDiagram }) {
  return (
    <svg viewBox={`0 0 ${d.width} ${d.height}`} width={d.width} height={d.height} className="board-svg" data-testid="board-svg" role="img" aria-label="Schemat rozdzielnicy">
      {d.prims.map((p, i) =>
        p.k === 'line' ? <line key={i} x1={p.x1} y1={p.y1} x2={p.x2} y2={p.y2} strokeWidth={p.w ?? 1} stroke="currentColor" strokeDasharray={p.dash ? '3 2' : undefined} />
        : p.k === 'rect' ? <rect key={i} x={p.x} y={p.y} width={p.w} height={p.h} fill={p.fill ? 'currentColor' : 'none'} stroke="currentColor" />
        : <text key={i} x={p.x} y={p.y} fontSize={p.size} textAnchor={p.anchor ?? 'middle'} fontWeight={p.bold ? 700 : 400} fill="currentColor">{p.t}</text>)}
    </svg>
  )
}

/** Okno „Schemat rozdzielnicy”: podgląd, aparaty główne, automatyczne grupy różnicówek, PDF. */
export function BoardDialog({ onClose }: { onClose: () => void }) {
  const project = useEditor((s) => s.project)
  const d = useMemo(() => buildBoardDiagram(project), [project])
  const bs = boardSettings(project.settings)
  const set = (label: string, patch: Partial<Pick<ProjectSettings, 'boardMainSwitch' | 'boardSpd' | 'boardRcdType'>>) =>
    st().exec(label, (dr) => Object.assign(dr.settings, patch))
  const autoRcd = () => {
    const plan = autoRcdGroups(project.circuits)
    st().exec('Przypisz różnicówki', (dr) => {
      for (const c of dr.circuits) {
        if (!(c.id in plan)) continue
        const r = plan[c.id]
        if (r) c.rcd = r
        else delete c.rcd
      }
    })
  }
  return (
    <div className="dialog-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="dialog dialog-center board-dialog" role="dialog" aria-label="Schemat rozdzielnicy" data-testid="board-dialog">
        <div className="dialog-title">Schemat rozdzielnicy</div>
        <div className="board-settings">
          <label>Rozłącznik główny <TextField value={bs.mainSwitch} testId="board-main" placeholder="brak" onCommit={(v) => set('Rozłącznik główny', { boardMainSwitch: v.trim() })} /></label>
          <label>Ogranicznik przepięć <TextField value={bs.spd} testId="board-spd" placeholder="brak" onCommit={(v) => set('Ogranicznik przepięć', { boardSpd: v.trim() })} /></label>
          <label>Różnicówka <TextField value={bs.rcdType} testId="board-rcd-type" placeholder="np. 4P 40A 30mA typ A" onCommit={(v) => set('Typ różnicówki', { boardRcdType: v.trim() })} /></label>
        </div>
        <div className="board-view"><BoardSvg d={d} /></div>
        <p className="muted small">Obwody grupujesz pod różnicówkami polem „Różnicówka” w obwodzie (np. RCD1). „Przypisz różnicówki” daje gniazda i urządzenia po 5 obwodów na różnicówkę, oświetlenie bez różnicówki. Aparaty i obudowa trafiają do zestawienia i do Wycen; schemat jest też w PDF zestawienia.</p>
        <div className="dialog-actions">
          <button onClick={autoRcd} data-testid="btn-auto-rcd">Przypisz różnicówki</button>
          <button onClick={async () => (await import('../io/exportActions')).exportBoardPdf()} data-testid="btn-board-pdf">Pobierz PDF</button>
          <button className="primary" onClick={onClose}>Zamknij</button>
        </div>
      </div>
    </div>
  )
}

/** Zaznacza elementy obwodu: przechodzi na stronę, na której ma ich najwięcej. */
export function selectCircuit(id: string) {
  const s = st()
  const els = Object.values(s.project.elements).filter((e) => (e.type === 'symbol' && e.props.circuitId === id) || (e.type === 'line' && e.circuitId === id))
  if (!els.length) return s.setStatus('Obwód nie ma jeszcze punktów ani tras.')
  const byPage = new Map<string, number>()
  for (const e of els) byPage.set(e.page, (byPage.get(e.page) ?? 0) + 1)
  const page = s.currentPage && byPage.has(s.currentPage) ? s.currentPage : [...byPage].sort((a, b) => b[1] - a[1])[0]![0]
  if (page !== s.currentPage) s.goToPage(page)
  st().select(els.filter((e) => e.page === page).map((e) => e.id))
}

/** Podsumowanie obwodów: liczba, punkty, przewód, punkty bez obwodu. */
function Totals({ count, circuits, unassigned, waste }: { count: number; circuits: CircuitRow[]; unassigned: string[]; waste: number }) {
  const pts = circuits.reduce((n, c) => n + c.points, 0)
  const m = circuits.some((c) => c.routeLengthM === null) ? null : circuits.reduce((n, c) => n + (c.routeLengthM ?? 0), 0)
  return (
    <div className="circuit-totals" data-testid="circuit-totals">
      <div><b data-testid="circuit-count">{count}</b><span>obwodów</span></div>
      <div><b>{pts}</b><span>punktów</span></div>
      <div title={`Rzut + piony + zapasy; do zamówienia + ${waste}% naddatku`}><b>{m === null ? '?' : nf(m)}</b><span>m przewodu</span></div>
      <div className={unassigned.length ? 'warn' : ''}>
        <b data-testid="unassigned-count">{unassigned.length}</b><span>bez obwodu</span>
        {unassigned.length ? <button className="link-btn" onClick={() => {
          const s = st()
          const here = unassigned.filter((id) => s.project.elements[id]?.page === s.currentPage)
          s.select(here.length ? here : unassigned)
        }} data-testid="select-unassigned">zaznacz</button> : null}
      </div>
    </div>
  )
}
