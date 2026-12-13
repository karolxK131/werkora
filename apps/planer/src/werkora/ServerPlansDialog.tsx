import { useEffect, useState } from 'react'
import { getEditorStore } from '../store/editor'
import { saveProject } from '../io/projectFile'
import { askChoice } from '../ui/ChoiceDialog'
import { listPlans, readSync, type PlanMeta } from './serverPlans'
import { openFromServer } from './planSync'

/** Werkora (faza 5): plany firmy na serwerze – lista i otwieranie. */
export function ServerPlansDialog({ onClose }: { onClose: () => void }) {
  const [plans, setPlans] = useState<PlanMeta[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const pending = Object.values(readSync()).filter((e) => e.pending)
  useEffect(() => {
    listPlans().then(setPlans, (e: Error) => setError(navigator.onLine ? e.message : 'Brak internetu – lista planów firmy wymaga połączenia'))
  }, [])
  const open = async (p: PlanMeta) => {
    if (getEditorStore().getState().dirty) {
      const c = await askChoice({ title: 'Otwórz plan', text: 'Bieżący projekt ma niezapisane zmiany.', options: [{ id: 'discard', label: 'Odrzuć zmiany' }, { id: 'save', label: 'Zapisz i otwórz', primary: true }] })
      if (!c) return
      if (c === 'save' && !(await saveProject())) return
    }
    setBusy(p.uid)
    try {
      await openFromServer(p.uid)
      onClose()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(null)
    }
  }
  return (
    <div className="dialog-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="dialog dialog-center dialog-wide" role="dialog" aria-label="Plany firmy" data-testid="server-plans-dialog">
        <div className="dialog-title">Plany firmy</div>
        <p className="muted small">Plany zapisane na serwerze Werkora są widoczne z każdego urządzenia w firmie. Bez internetu pracujesz dalej – zapis wyśle się sam po powrocie sieci.</p>
        {pending.length > 0 && <p className="warn small">Czeka na wysłanie: {pending.map((e) => e.name).join(', ')}</p>}
        {plans === null && !error && <p className="muted">Wczytywanie…</p>}
        {error && <p className="warn small" role="alert">{error}</p>}
        {plans && (
          <table className="rtable">
            <tbody>
              {plans.length === 0 && <tr><td className="muted">Brak planów na serwerze – zapisz projekt (Zapisz), żeby się tu pojawił.</td></tr>}
              {plans.map((p) => (
                <tr key={p.uid} data-testid="server-plan-row">
                  <td>{p.name}</td>
                  <td className="muted">{new Date(p.updated_at).toLocaleString('pl-PL')}{p.updated_by ? ` · ${p.updated_by}` : ''}</td>
                  <td><button disabled={busy !== null} onClick={() => void open(p)}>{busy === p.uid ? 'Otwieranie…' : 'Otwórz'}</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <div className="dialog-actions"><button onClick={onClose}>Zamknij</button></div>
      </div>
    </div>
  )
}
