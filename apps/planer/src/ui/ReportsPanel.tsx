import { useMemo, useState } from 'react'
import { useEditor } from '../store/editor'
import { buildReport, CATEGORY_LABELS } from '../reports/summary'
import { WERKORA } from '../werkora/WerkoraGate'
import { SendToEstimate } from '../werkora/SendToEstimate'

const ACC = { calibrated: '', declared: '≈', none: '?' } as const
const nf = (n: number | null) => (n === null ? '—' : n.toLocaleString('pl-PL', { minimumFractionDigits: 2, maximumFractionDigits: 2 }))

export function ReportsPanel() {
  const project = useEditor((s) => s.project)
  const currentPage = useEditor((s) => s.currentPage)
  const [scope, setScope] = useState<'project' | 'page'>('project')
  const sc = { page: scope === 'page' ? currentPage : null }
  const r = useMemo(() => buildReport(project, sc), [project, scope, currentPage])
  const [sending, setSending] = useState(false)
  return (
    <div className="reports" data-testid="reports-panel">
      <div className="pad row-inline">
        <select value={scope} onChange={(e) => setScope(e.target.value as 'project' | 'page')} data-testid="report-scope">
          <option value="project">Cały projekt</option>
          <option value="page">Bieżąca strona</option>
        </select>
        <button onClick={async () => (await import('../io/exportActions')).exportReportCsv(sc)} data-testid="btn-report-csv">CSV</button>
        <button onClick={async () => (await import('../io/exportActions')).exportReportAsPdf(sc)} data-testid="btn-report-pdf">PDF</button>
        {WERKORA && r.materials.length > 0 && (
          <button onClick={() => setSending(true)} title="Dodaj materiały jako pozycje zlecenia w Wycenach" data-testid="btn-send-estimate-open">Do Wycen</button>
        )}
      </div>
      {sending && <SendToEstimate planName={project.name} planId={project.id} materials={r.materials} onClose={() => setSending(false)} />}
      <div className="pad-x muted">Punktów: <b data-testid="report-total">{r.totalPoints}</b></div>
      {r.warnings.map((w, i) => <p key={i} className="pad-x warn small">{w}</p>)}
      <h4>Kategorie</h4>
      <table className="rtable" data-testid="report-categories">
        <thead><tr><th>Kategoria</th><th>Punkty</th><th>Moduły</th></tr></thead>
        <tbody>{r.categories.map((c) => <tr key={c.category}><td>{c.label}</td><td>{c.points}</td><td>{c.modules}</td></tr>)}</tbody>
      </table>
      <h4>Typy</h4>
      <table className="rtable" data-testid="report-types">
        <thead><tr><th>Typ</th><th>Szt.</th></tr></thead>
        <tbody>{r.types.map((t) => <tr key={t.symbolId} title={CATEGORY_LABELS[t.category]}><td>{t.name}</td><td>{t.count}</td></tr>)}</tbody>
      </table>
      {r.rooms.length ? (
        <>
          <h4>Pomieszczenia</h4>
          <table className="rtable" data-testid="report-rooms">
            <thead><tr><th>Pomieszczenie</th><th title="Powierzchnia z obrysu">m²</th><th>G</th><th>Ł</th><th>L</th><th>Razem</th></tr></thead>
            <tbody>{r.rooms.map((x) => <tr key={x.room}><td>{x.room}</td><td>{x.areaM2 === null ? '' : `${x.areaAccuracy === 'declared' ? '≈' : ''}${nf(x.areaM2)}`}</td><td>{x.counts.outlet ?? 0}</td><td>{x.counts.switch ?? 0}</td><td>{x.counts.light ?? 0}</td><td>{x.total}</td></tr>)}</tbody>
          </table>
        </>
      ) : null}
      {r.circuits.length ? (
        <>
          <h4>Obwody</h4>
          <table className="rtable" data-testid="report-circuits">
            <thead><tr><th>Obwód</th><th>Przewód</th><th>Pkt</th><th title="Rzut + piony + zapasy, bez naddatku">m</th></tr></thead>
            <tbody>{r.circuits.map((c) => <tr key={c.id} title={[c.name, c.protection, c.board && `do ${c.board}`].filter(Boolean).join(' · ')}><td>{c.label}</td><td>{c.cables.join(', ') || c.cable}</td><td>{c.points}</td><td>{ACC[c.accuracy]}{nf(c.routeLengthM)}</td></tr>)}</tbody>
          </table>
        </>
      ) : null}
      {r.cables.length ? (
        <>
          <h4>Przewody</h4>
          <table className="rtable" data-testid="report-cables">
            <thead><tr><th>Przewód</th><th>Trasy</th><th title="W tym piony do punktów">Piony</th><th>Razem [m]</th></tr></thead>
            <tbody>{r.cables.map((c) => <tr key={c.cable}><td>{c.cable}</td><td>{c.routes}</td><td>{nf(c.verticalM)}</td><td>{ACC[c.accuracy]}{nf(c.totalM)}</td></tr>)}</tbody>
          </table>
          <p className="pad-x muted small">Razem = rzut + piony + zapasy. ≈ – długość szacunkowa (skala z opisu), ? – brak skali na stronie.</p>
        </>
      ) : null}
      {r.materials.length ? (
        <>
          <h4>Materiały i robocizna</h4>
          <table className="rtable" data-testid="report-materials">
            <thead><tr><th>Materiał</th><th>Ilość</th></tr></thead>
            <tbody>{r.materials.map((m, i) => <tr key={i} title={m.note} className={m.group === 'robocizna' ? 'muted' : undefined}><td>{m.name}</td><td>{m.qty === null ? '?' : `${m.qty} ${m.unit}`}</td></tr>)}</tbody>
          </table>
          <p className="pad-x muted small">Przewody z naddatkiem {project.settings.cableWastePercent}% (zaokrąglone w górę do pełnego metra) – zmień w ustawieniach projektu (panel Właściwości, nic nie zaznaczone).</p>
        </>
      ) : null}
    </div>
  )
}
