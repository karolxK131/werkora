// Werkora (faza 5): zapis bieżącego projektu na serwer, kolejka offline i otwieranie planu z serwera.
import { getEditorStore } from '../store/editor'
import { currentPlanerBytes, openProjectBytes } from '../io/projectFile'
import { deleteOutbox, listOutbox, putOutbox, writeAutosave } from '../io/autosave'
import { askChoice } from '../ui/ChoiceDialog'
import { loginUrl } from './access'
import { downloadPlan, readSync, updateEntry, uploadPlan } from './serverPlans'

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
    await deleteOutbox(s.project.id).catch(() => undefined)
    getEditorStore().setState({ dirty: false })
    s.setStatus(`Zapisano na serwerze firmy (wersja ${entry.revision})`)
    return true
  }
  if (out.kind === 'offline') {
    const e = updateEntry(s.project.id, { name, pending: true })
    // treść czeka w osobnej kolejce (po jednym rekordzie na plan) – „Nowy”/otwarcie innego planu jej nie kasuje
    await putOutbox({ projectId: s.project.id, uid: e.uid, name, savedAt: new Date().toISOString(), data: bytes })
    getEditorStore().setState({ dirty: false })
    s.setStatus('Brak połączenia – zapisano na tym urządzeniu, wyślę na serwer po powrocie sieci')
    return true
  }
  if (out.kind === 'error') {
    s.setStatus(`Nie zapisano na serwerze: ${out.message}`)
    if (out.sessionExpired) {
      // plan zostaje w pamięci i w autozapisie – pokazujemy czytelne okno zamiast uciętego napisu w pasku stanu
      const c = await askChoice({
        title: 'Sesja wygasła – plan nie został zapisany na serwerze',
        text: 'Twoja praca jest bezpieczna: zostaje w tej karcie i w autozapisie na tym urządzeniu. Zaloguj się ponownie (w nowej karcie), a potem wróć tutaj i zapisz plan jeszcze raz (Ctrl+S).',
        options: [{ id: 'login', label: 'Zaloguj ponownie', primary: true }],
      })
      if (c === 'login') window.open(loginUrl(), '_blank', 'noopener')
    }
  }
  return false
}

/** Otwiera plan z serwera i zapamiętuje jego rewizję (podstawa kolejnego zapisu). */
export async function openFromServer(uid: string): Promise<void> {
  // zaległy zapis offline tego planu: nie gubimy go po cichu – użytkownik wybiera
  const queued = (await listOutbox()).find((r) => r.uid === uid && readSync()[r.projectId]?.pending)
  if (queued) {
    const c = await askChoice({
      title: 'Zaległy zapis tego planu',
      text: `Plan „${queued.name}” ma zmiany zapisane na tym urządzeniu, które nie trafiły jeszcze na serwer. Otworzyć je (zapis zapyta o konflikt) czy wersję z serwera (zmiany lokalne zostaną odrzucone)?`,
      options: [{ id: 'server', label: 'Wersja z serwera' }, { id: 'local', label: 'Zmiany z urządzenia', primary: true }],
    })
    if (!c) return
    if (c === 'local') {
      await openProjectBytes('zaległy zapis', queued.data, { dirty: true })
      return
    }
    await deleteOutbox(queued.projectId).catch(() => undefined)
  }
  const { bytes, revision } = await downloadPlan(uid)
  await openProjectBytes('z serwera', bytes)
  const p = st().project
  updateEntry(p.id, { uid, revision, pending: false, name: p.name })
  await writeAutosave({ savedAt: new Date().toISOString(), name: p.name, data: bytes })
  getEditorStore().setState({ dirty: false })
  st().setStatus(`Otwarto z serwera: ${p.name} (wersja ${revision})`)
}

/** Wysyła zaległe zapisy (po powrocie sieci / przy starcie) – wszystkie plany z kolejki, niezależnie od tego,
 *  który projekt jest teraz otwarty. Konflikt zostawia w kolejce do ręcznego zapisu (Ctrl+S zapyta). */
let flushing: Promise<void> | null = null
export function flushPending(): Promise<void> {
  // jeden przebieg naraz (zdarzenie online potrafi przyjść kilka razy) – inaczej drugi wysłałby starą rewizję
  flushing ??= flushOnce().finally(() => {
    flushing = null
  })
  return flushing
}

async function flushOnce(): Promise<void> {
  const records = await listOutbox()
  for (const rec of records) {
    const state = readSync()
    const entry = state[rec.projectId]
    if (!entry?.pending) {
      await deleteOutbox(rec.projectId).catch(() => undefined) // zapis już wysłany (np. z drugiej karty)
      continue
    }
    const out = await uploadPlan({ ...entry, name: rec.name }, rec.data, entry.revision)
    if (out.kind === 'saved') {
      updateEntry(rec.projectId, { name: rec.name, revision: out.revision, pending: false })
      await deleteOutbox(rec.projectId).catch(() => undefined)
      st().setStatus(`Wysłano na serwer zaległy zapis: ${rec.name}`)
    } else if (out.kind === 'conflict') {
      st().setStatus(`Plan „${rec.name}” zmieniono na serwerze – otwórz go z Planów firmy, aby zdecydować (zaległy zapis czeka)`)
    }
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
