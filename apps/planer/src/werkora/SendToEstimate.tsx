import { useEffect, useState } from 'react'
import type { MaterialRow } from '../reports/summary'
import { type EstimateJob, type ImportResult, filterJobs, isLocked, listJobs, sendMaterials } from './estimates'

/** Okno „Wyślij materiały do Wycen” (tylko w Werkorze). */
export function SendToEstimate({ planName, materials, onClose }: { planName: string; materials: MaterialRow[]; onClose: () => void }) {
  const [jobs, setJobs] = useState<EstimateJob[] | null>(null)
  const [jobId, setJobId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [query, setQuery] = useState('')
  const [done, setDone] = useState<ImportResult | null>(null)
  useEffect(() => {
    listJobs().then(setJobs, (e: Error) => setError(navigator.onLine ? e.message : 'Brak internetu – wysyłka do Wycen wymaga połączenia'))
  }, [])
  const send = async () => {
    if (jobId === null) return
    setBusy(true)
    setError(null)
    try {
      setDone(await sendMaterials(jobId, planName, materials))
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
            <p>Dodano sekcję „Projektowanie: {planName}”: {done.matched} z cenami z biblioteki, {done.manual} do wycenienia ręcznie
              {done.skipped ? `, ${done.skipped} pominięte (brak skali)` : ''}.</p>
            <div className="dialog-actions">
              <button onClick={onClose}>Zamknij</button>
              <a className="button primary" href={`/projekty/${done.project_id}`} data-testid="open-estimate">Otwórz wycenę</a>
            </div>
          </>
        ) : (
          <>
            <p className="small">Pozycji: {materials.length}. Materiał o tej samej nazwie co w bibliotece Wycen dostanie cenę, pozostałe trafią jako pozycje ręczne.</p>
            {jobs === null && !error && <p className="muted">Wczytywanie zleceń…</p>}
            {jobs && (
              <>
                <input type="search" value={query} placeholder="Szukaj zlecenia (numer, nazwa, klient)…" aria-label="Szukaj zlecenia"
                  onChange={(e) => setQuery(e.target.value)} data-testid="estimate-job-search" />
                <select value={jobId ?? ''} onChange={(e) => setJobId(e.target.value ? Number(e.target.value) : null)} data-testid="estimate-job">
                  <option value="">Wybierz zlecenie…</option>
                  {filterJobs(jobs, query).map((j) => (
                    <option key={j.id} value={j.id} disabled={isLocked(j)}>
                      {[j.number, j.name, j.client_name].filter(Boolean).join(' · ')}{isLocked(j) ? ' – zablokowane (użyj „Wróć do wyceny” w Wycenach)' : ''}
                    </option>
                  ))}
                </select>
                {query && filterJobs(jobs, query).length === 0 && <p className="muted small">Brak zleceń pasujących do „{query}”.</p>}
              </>
            )}
            {jobs?.length === 0 && <p className="muted small">Brak otwartych zleceń – załóż zlecenie w Wycenach.</p>}
            {error && <p className="warn small" role="alert">{error}</p>}
            <div className="dialog-actions">
              <button onClick={onClose}>Anuluj</button>
              <button className="primary" disabled={jobId === null || busy} onClick={send} data-testid="btn-send-estimate">{busy ? 'Wysyłanie…' : 'Wyślij'}</button>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
