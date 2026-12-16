// Werkora (faza 5): zapis bieżącego projektu na serwer, kolejka offline i otwieranie planu z serwera.
import { getEditorStore } from '../store/editor'
import { currentPlanerBytes, openProjectBytes } from '../io/projectFile'
import { readAutosave, writeAutosave } from '../io/autosave'
import { unpackPlaner } from '../io/planerFormat'
import { askChoice } from '../ui/ChoiceDialog'
import { downloadPlan, entryFor, readSync, updateEntry, uploadPlan } from './serverPlans'

const st = () => getEditorStore().getState()

/** Zapis na serwer (Ctrl+S w Werkorze). Zwraca true, gdy zmiany są bezpieczne (na serwerze albo w kolejce). */
export async function saveToServer(): Promise<boolean> {
  const s = st()
  const bytes = currentPlanerBytes()
  const name = s.project.name
  await writeAutosave({ savedAt: new Date().toISOString(), name, data: bytes })
  let entry = updateEntry(s.project.id, { name })
  let out = await uploadPlan(entry, bytes, entry.revision)
  if (out.kind === 'conflict') {
    const c = await askChoice({
      title: 'Plan zmieniony na serwerze',
      text: `${out.detail}. Nadpisać go Twoją wersją, czy otworzyć wersję z serwera (Twoje zmiany zostaną odrzucone)?`,
      options: [{ id: 'server', label: 'Otwórz z serwera' }, { id: 'overwrite', label: 'Nadpisz serwer', primary: true }],
    })
    if (c === 'server') {
      await openFromServer(entry.uid)
      return true
    }
    if (c !== 'overwrite') return false
    out = await uploadPlan(entry, bytes, out.revision)
  }
  if (out.kind === 'saved') {
    entry = updateEntry(s.project.id, { name, revision: out.revision, pending: false })
    getEditorStore().setState({ dirty: false })
    s.setStatus(`Zapisano na serwerze firmy (wersja ${entry.revision})`)
    return true
  }
  if (out.kind === 'offline') {
    updateEntry(s.project.id, { name, pending: true })
    getEditorStore().setState({ dirty: false })
    s.setStatus('Brak połączenia – zapisano na tym urządzeniu, wyślę na serwer po powrocie sieci')
    return true
  }
  if (out.kind === 'error') s.setStatus(`Nie zapisano na serwerze: ${out.message}`)
  return false
}

/** Otwiera plan z serwera i zapamiętuje jego rewizję (podstawa kolejnego zapisu). */
export async function openFromServer(uid: string): Promise<void> {
  const { bytes, revision } = await downloadPlan(uid)
  await openProjectBytes('z serwera', bytes)
  const p = st().project
  updateEntry(p.id, { uid, revision, pending: false, name: p.name })
  await writeAutosave({ savedAt: new Date().toISOString(), name: p.name, data: bytes })
  getEditorStore().setState({ dirty: false })
  st().setStatus(`Otwarto z serwera: ${p.name} (wersja ${revision})`)
}

/** Wysyła zaległe zapisy (po powrocie sieci / przy starcie). Wysyła tylko projekt z autozapisu – ten
 *  sam, który był ostatnio edytowany; konflikt zostawia w kolejce do ręcznego zapisu (Ctrl+S zapyta). */
let flushing: Promise<void> | null = null
export function flushPending(): Promise<void> {
  // jeden przebieg naraz (zdarzenie online potrafi przyjść kilka razy) – inaczej drugi wysłałby starą rewizję
  flushing ??= flushOnce().finally(() => {
    flushing = null
  })
  return flushing
}

async function flushOnce(): Promise<void> {
  const state = readSync()
  if (!Object.values(state).some((e) => e.pending)) return
  const rec = await readAutosave()
  if (!rec) return
  const { project } = await unpackPlaner(rec.data)
  const entry = state[project.id]
  if (!entry?.pending) return
  const out = await uploadPlan(entryFor(project.id, project.name, state), rec.data, entry.revision)
  if (out.kind === 'saved') {
    updateEntry(project.id, { name: project.name, revision: out.revision, pending: false })
    st().setStatus(`Wysłano na serwer zaległy zapis: ${project.name}`)
  } else if (out.kind === 'conflict') {
    st().setStatus(`Plan „${project.name}” zmieniono na serwerze – zapisz ponownie (Ctrl+S), aby zdecydować`)
  }
}

let started = false
/** Start synchronizacji w tle (wywoływane raz po wejściu do Projektowania w Werkorze). */
export function startPlanSync() {
  if (started) return
  started = true
  const run = () => void flushPending().catch(() => undefined)
  window.addEventListener('online', run)
  run()
}
