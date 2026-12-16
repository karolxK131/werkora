import { useEffect, useState } from 'react'
import { getEditorStore, useEditor } from '../store/editor'
import { newProject, openProjectBytes, saveProject } from '../io/projectFile'
import { clearAutosave, readAutosave, type AutosaveRecord } from '../io/autosave'
import { askChoice } from './ChoiceDialog'
import { WERKORA } from '../werkora/WerkoraGate'
import { ServerPlansDialog } from '../werkora/ServerPlansDialog'

export function FileMenu({ onOpen }: { onOpen: () => void }) {
  const [exportOpen, setExportOpen] = useState(false)
  const [versionsOpen, setVersionsOpen] = useState(false)
  const [serverOpen, setServerOpen] = useState(false)
  const hasPages = useEditor((s) => s.project.pageOrder.length > 0)

  useEffect(() => {
    const kd = (e: KeyboardEvent) => {
      const ctrl = e.ctrlKey || e.metaKey
      if (ctrl && e.code === 'KeyS') {
        e.preventDefault()
        void saveProject(e.shiftKey)
      } else if (ctrl && e.shiftKey && e.code === 'KeyE') {
        e.preventDefault()
        setExportOpen(true)
      }
    }
    const bu = (e: BeforeUnloadEvent) => {
      if (getEditorStore().getState().dirty) e.preventDefault()
    }
    window.addEventListener('keydown', kd)
    window.addEventListener('beforeunload', bu)
    return () => {
      window.removeEventListener('keydown', kd)
      window.removeEventListener('beforeunload', bu)
    }
  }, [])

  const onNew = async () => {
    if (getEditorStore().getState().dirty) {
      const c = await askChoice({ title: 'Nowy projekt', text: 'Bieżący projekt ma niezapisane zmiany.', options: [{ id: 'discard', label: 'Odrzuć zmiany' }, { id: 'save', label: 'Zapisz i utwórz nowy', primary: true }] })
      if (!c) return
      if (c === 'save' && !(await saveProject())) return
    }
    newProject()
  }

  return (
    <div className="tb-group">
      <button onClick={onNew} title="Nowy projekt" data-testid="btn-new">Nowy</button>
      <button onClick={onOpen} title="Otwórz PDF, zdjęcie (JPG, PNG) lub projekt .planer (Ctrl+O)" data-testid="btn-open">Otwórz</button>
      {WERKORA && <button onClick={() => setServerOpen(true)} title="Plany firmy zapisane na serwerze Werkora" data-testid="btn-server-plans">Plany firmy</button>}
      <button disabled={!hasPages} onClick={() => void saveProject()} title={WERKORA ? 'Zapisz na serwerze firmy (Ctrl+S; Ctrl+Shift+S – zapisz jako plik)' : 'Zapisz projekt (Ctrl+S, Ctrl+Shift+S – zapisz jako)'} data-testid="btn-save">Zapisz</button>
      <button disabled={!hasPages} onClick={() => setVersionsOpen(true)} title="Wersje projektu" data-testid="btn-versions">Wersje</button>
      <button className="primary" disabled={!hasPages} onClick={() => setExportOpen(true)} title="Eksportuj gotowy PDF (Ctrl+Shift+E)" data-testid="btn-export">Eksport PDF</button>
      {exportOpen ? <ExportDialog onClose={() => setExportOpen(false)} /> : null}
      {versionsOpen ? <VersionsDialog onClose={() => setVersionsOpen(false)} /> : null}
      {serverOpen ? <ServerPlansDialog onClose={() => setServerOpen(false)} /> : null}
    </div>
  )
}

function ExportDialog({ onClose }: { onClose: () => void }) {
  const [includeReport, setIncludeReport] = useState(true)
  const [embedProject, setEmbedProject] = useState(true)
  const [busy, setBusy] = useState(false)
  return (
    <div className="dialog-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="dialog dialog-center" role="dialog" aria-label="Eksport PDF" data-testid="export-dialog">
        <div className="dialog-title">Eksport gotowego PDF</div>
        <p className="muted small">Oryginalne rzuty pozostają nienaruszone – symbole, trasy, opisy i legenda są dodawane jako grafika wektorowa nad planem. Ukryte warstwy nie są eksportowane.</p>
        <label className="check"><input type="checkbox" checked={includeReport} onChange={(e) => setIncludeReport(e.target.checked)} data-testid="export-report" /> Dołącz zestawienie na końcu</label>
        <label className="check"><input type="checkbox" checked={embedProject} onChange={(e) => setEmbedProject(e.target.checked)} data-testid="export-embed" /> Osadź dane projektu (PDF można ponownie otworzyć do edycji)</label>
        <div className="dialog-actions">
          <button onClick={onClose}>Anuluj</button>
          <button className="primary" disabled={busy} data-testid="export-go" onClick={async () => {
            setBusy(true)
            const { exportPdf } = await import('../io/exportActions')
            await exportPdf({ includeReport, embedProject })
            setBusy(false)
            onClose()
          }}>{busy ? 'Eksport…' : 'Eksportuj'}</button>
        </div>
      </div>
    </div>
  )
}

function VersionsDialog({ onClose }: { onClose: () => void }) {
  const versions = useEditor((s) => s.project.versions)
  const [name, setName] = useState('')
  const st = getEditorStore().getState
  return (
    <div className="dialog-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="dialog dialog-center dialog-wide" role="dialog" aria-label="Wersje projektu" data-testid="versions-dialog">
        <div className="dialog-title">Wersje projektu</div>
        <p className="muted small">Wersja to zapamiętany stan projektu (np. „uzgodnione z klientem”). Wersje są zapisywane w pliku projektu. Przywrócenie można cofnąć (Ctrl+Z).</p>
        <div className="row-inline">
          <input placeholder={`Wersja ${versions.length + 1}`} value={name} onChange={(e) => setName(e.target.value)} data-testid="version-name" />
          <button className="primary" data-testid="version-save" onClick={() => {
            st().saveVersion(name.trim() || `Wersja ${versions.length + 1}`)
            setName('')
          }}>Zapisz wersję</button>
        </div>
        <table className="rtable">
          <tbody>
            {versions.length === 0 ? <tr><td className="muted">Brak zapisanych wersji.</td></tr> : null}
            {[...versions].reverse().map((v) => (
              <tr key={v.id} data-testid="version-row">
                <td>{v.name}</td>
                <td className="muted">{new Date(v.createdAt).toLocaleString('pl-PL')}</td>
                <td className="row-inline">
                  <button onClick={() => { st().restoreVersion(v.id); onClose() }} data-testid="version-restore">Przywróć</button>
                  <button className="icon" title="Usuń wersję" onClick={() => st().deleteVersion(v.id)}>×</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="dialog-actions"><button onClick={onClose}>Zamknij</button></div>
      </div>
    </div>
  )
}

/** Propozycja odzyskania autozapisu po ponownym uruchomieniu. */
export function AutosaveBanner() {
  const [rec, setRec] = useState<AutosaveRecord | null>(null)
  useEffect(() => {
    void readAutosave().then((r) => {
      if (r && getEditorStore().getState().project.sources.length === 0) setRec(r)
    })
  }, [])
  if (!rec) return null
  return (
    <div className="banner" data-testid="autosave-banner">
      Znaleziono automatycznie zapisany projekt „{rec.name}” z {new Date(rec.savedAt).toLocaleString('pl-PL')}.
      <button className="primary" data-testid="autosave-restore" onClick={async () => {
        await openProjectBytes(`${rec.name} (odzyskany)`, rec.data, { dirty: true })
        setRec(null)
      }}>Przywróć</button>
      <button onClick={() => { void clearAutosave(); setRec(null) }} data-testid="autosave-discard">Odrzuć</button>
    </div>
  )
}
