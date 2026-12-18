import { useEffect, useState } from 'react'
import type { MaterialRow } from '../reports/summary'
import { type EstimateJob, type ImportResult, type PlanLink, filterJobs, isLocked, listJobs, listPlanLinks, replaceWarning, sendMaterials } from './estimates'
import { entryFor, readSync, updateEntry } from './serverPlans'

/** Okno „Wyślij materiały do Wycen” (tylko w Werkorze). */
export function SendToEstimate({ planName, planId, materials, onClose }: { planName: string; planId: string; materials: MaterialRow[]; onClose: () => void }) {
  // identyfikator planu (taki sam jak uid planu zapisanego na serwerze firmy) – pamięta go, z którego planu jest sekcja
  const [entry] = useState(() => entryFor(planId, planName, readSync()))
  const planUid = entry.uid
  // robocizna za punkty (pozycje „Wykonanie punktu…”) – można wysłać same materiały
  const [labor, setLabor] = useState(true)
  const lines = labor ? materials : materials.filter((m) => m.group !== 'robocizna')
  const hasLabor = materials.some((m) => m.group === 'robocizna')
  const [links, setLinks] = useState<PlanLink[]>([])
  const [jobs, setJobs] = useState<EstimateJob[] | null>(null)
  const [jobId, setJobId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [query, setQuery] = useState('')
  const [done, setDone] = useState<ImportResult | null>(null)
  useEffect(() => {
    listJobs().then((js) => {
      setJobs(js)
      // plan już wysłany do zlecenia – to zlecenie jest wybrane od razu (aktywny projekt planu)
      const linked = js.find((j) => j.id === entry.estimateProjectId && !isLocked(j))
      if (linked) setJobId((cur) => cur ?? linked.id)
    }, (e: Error) => setError(navigator.onLine ? e.message : 'Brak internetu – wysyłka do Wycen wymaga połączenia'))
    listPlanLinks(planUid).then(setLinks)
  }, [planUid, entry.estimateProjectId])
  const link = links.find((l) => l.project_id === jobId) ?? null  // ten plan jest już w wybranym zleceniu
  const send = async () => {
    if (jobId === null) return
    setBusy(true)
    setError(null)
    try {
      setDone(await sendMaterials(jobId, planName, lines, undefined, undefined, planUid))
      // plan pamięta zlecenie – kolejny zapis na serwerze przekaże powiązanie (plan ↔ zlecenie)
      updateEntry(planId, { name: planName, uid: planUid, estimateProjectId: jobId })
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="dialog-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="dialog dialog-center" role="dialog" aria-label="Wyślij materiały do Wycen" data-testid="send-estimate-dialog">
        <div className="dialog-title">Wyślij materiały do Wycen</div>
        {done ? (
          <>
            <p>{done.replaced ? `Zastąpiono sekcję „${done.section_name ?? `Projektowanie: ${planName}`}” (poprzednio ${done.replaced_items} poz.)` : `Dodano sekcję „Projektowanie: ${planName}”`}: {done.matched} z cenami z biblioteki, {done.manual} do wycenienia ręcznie
              {done.skipped ? `, ${done.skipped} pominięte (brak skali)` : ''}.</p>
            <div className="dialog-actions">
              <button onClick={onClose}>Zamknij</button>
              <a className="button primary" href={`/projekty/${done.project_id}`} data-testid="open-estimate">Otwórz wycenę</a>
            </div>
          </>
        ) : (
          <>
            <p className="small">Pozycji: {lines.length}. Materiał o tej samej nazwie co w bibliotece Wycen dostanie cenę, pozostałe trafią jako pozycje ręczne. Ponowne wysłanie tego planu do tego samego zlecenia zastąpi jego sekcję.</p>
            {hasLabor && (
              <label className="row-inline small"><input type="checkbox" checked={labor} onChange={(e) => setLabor(e.target.checked)} data-testid="estimate-labor" /> Dodaj robociznę za punkty i podłączenie obwodów</label>
            )}
            {jobs === null && !error && <p className="muted">Wczytywanie zleceń…</p>}
            {jobs && (
              <>
                <input type="search" value={query} placeholder="Szukaj zlecenia (numer, nazwa, klient)…" aria-label="Szukaj zlecenia"
                  onChange={(e) => setQuery(e.target.value)} data-testid="estimate-job-search" />
                <select value={jobId ?? ''} onChange={(e) => setJobId(e.target.value ? Number(e.target.value) : null)} data-testid="estimate-job">
                  <option value="">Wybierz zlecenie…</option>
                  {filterJobs(jobs, query).map((j) => (
                    <option key={j.id} value={j.id} disabled={isLocked(j)}>
                      {[j.number, j.name, j.client_name].filter(Boolean).join(' · ')}{isLocked(j) ? ' – zablokowane (użyj „Wróć do wyceny” w Wycenach)' : ''}{links.some((l) => l.project_id === j.id) ? ' – ten plan jest już w zleceniu' : ''}
                    </option>
                  ))}
                </select>
                {query && filterJobs(jobs, query).length === 0 && <p className="muted small">Brak zleceń pasujących do „{query}”.</p>}
              </>
            )}
            {link && (
              <p className="warn small" role="alert" data-testid="replace-warning">
                {replaceWarning(link, [jobs?.find((j) => j.id === link.project_id)?.number, jobs?.find((j) => j.id === link.project_id)?.name].filter(Boolean).join(' '))}
              </p>
            )}
            {jobs?.length === 0 && <p className="muted small">Brak otwartych zleceń – załóż zlecenie w Wycenach.</p>}
            {error && <p className="warn small" role="alert">{error}</p>}
            <div className="dialog-actions">
              <button onClick={onClose}>Anuluj</button>
              <button className="primary" disabled={jobId === null || busy} onClick={send} data-testid="btn-send-estimate">{busy ? 'Wysyłanie…' : link ? 'Zastąp sekcję' : 'Wyślij'}</button>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
