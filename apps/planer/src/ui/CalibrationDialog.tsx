import { useState } from 'react'
import { calibrationFromPoints, calibrationFromScale, equivalentScale, MAX_SCALE_DENOMINATOR, MIN_SCALE_DENOMINATOR } from '../geometry/measure'
import { getEditorStore, useEditor } from '../store/editor'
import { useTransient } from '../store/transient'
import { NumField } from './fields'
import { ACCURACY_LABEL, pageScale } from './units'

const st = () => getEditorStore().getState()

/** Okno podania długości odcinka kalibracyjnego. */
export function CalibrationDialog() {
  const pending = useTransient((s) => s.calibration)
  const [meters, setMeters] = useState<number | undefined>(undefined)
  const [error, setError] = useState<string | null>(null)
  if (!pending) return null
  const close = () => {
    useTransient.getState().set({ calibration: null })
    setMeters(undefined)
    setError(null)
  }
  const apply = () => {
    if (!meters || meters <= 0) return
    const key = st().currentPage!
    let cal
    try {
      cal = calibrationFromPoints(pending.p1, pending.p2, meters * 1000)
    } catch (e) {
      setError((e as Error).message) // np. absurdalna skala – okno zostaje otwarte
      return
    }
    st().exec('Kalibracja skali', (d) => {
      d.pages[key]!.calibration = cal
    })
    st().setStatus(`Skalibrowano stronę: odpowiada skali ok. 1:${Math.round(equivalentScale(cal.mmPerPt))}`)
    st().setTool('select')
    close()
  }
  return (
    <div className="dialog" role="dialog" aria-label="Kalibracja skali" data-testid="calibration-dialog">
      <div className="dialog-title">Kalibracja skali</div>
      <p className="muted">Podaj rzeczywistą długość wskazanego odcinka (np. wymiar ze rzutu lub podziałki).</p>
      <div className="row-inline">
        <NumField value={meters} step={0.1} min={0} suffix="m" testId="calibration-length" onCommit={(v) => { setMeters(v); setError(null) }} />
      </div>
      {error && <p className="warn small" role="alert" data-testid="calibration-error">{error}</p>}
      <div className="dialog-actions">
        <button onClick={close}>Anuluj</button>
        <button className="primary" disabled={!meters} onClick={apply} data-testid="calibration-apply">Zastosuj</button>
      </div>
    </div>
  )
}

/** Sekcja skali bieżącej strony (w panelu właściwości, gdy nic nie jest zaznaczone). */
export function PageScaleSection() {
  const key = useEditor((s) => s.currentPage)
  const page = useEditor((s) => (s.currentPage ? s.project.pages[s.currentPage] : undefined))
  const project = useEditor((s) => s.project)
  if (!key || !page) return null
  const sc = pageScale(project, key)
  const cal = page.calibration
  return (
    <div className="props" data-testid="page-scale">
      <div className="prop-sep">Skala strony</div>
      <div className="pad-x">
        <span className={`accuracy acc-${sc.accuracy}`} data-testid="scale-accuracy">{ACCURACY_LABEL[sc.accuracy]}</span>
        {cal ? <span className="muted"> · ok. 1:{Math.round(equivalentScale(cal.mmPerPt))}</span> : null}
      </div>
      <div className="pad-x row-inline">
        <button onClick={() => st().setTool('calibrate')} data-testid="btn-calibrate" title="Wskaż dwa punkty odcinka o znanej długości">Kalibruj (2 punkty)</button>
      </div>
      <div className="pad-x row-inline" title="Skala z opisu rysunku. Wynik szacunkowy – PDF mógł zostać przeskalowany przy eksporcie lub druku.">
        <span className="muted">Skala z opisu 1:</span>
        <NumField
          value={cal?.method === 'declared-scale' ? cal.scaleDenominator : undefined}
          step={10}
          testId="declared-scale"
          placeholder="np. 50"
          onCommit={(v) => {
            if (v === undefined) return
            if (!(v >= MIN_SCALE_DENOMINATOR && v <= MAX_SCALE_DENOMINATOR)) {
              st().setStatus(`Skala z opisu musi mieścić się w zakresie 1:${MIN_SCALE_DENOMINATOR} – 1:${MAX_SCALE_DENOMINATOR}.`)
              return
            }
            st().exec('Skala deklarowana', (d) => { d.pages[key]!.calibration = calibrationFromScale(v) })
          }}
        />
      </div>
      {cal ? (
        <div className="pad-x">
          <button onClick={() => st().exec('Usuń kalibrację', (d) => { delete d.pages[key]!.calibration })} data-testid="btn-clear-scale">Usuń skalę</button>
        </div>
      ) : (
        <p className="pad-x muted small">Bez skali pomiary i długości tras są podawane w punktach PDF. Nie każdy PDF ma prawidłową lub jednolitą skalę – sprawdź wynik na znanym wymiarze.</p>
      )}
    </div>
  )
}
