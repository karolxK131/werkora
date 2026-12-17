import {
  ActionIcon,
  Alert,
  Autocomplete,
  Badge,
  Button,
  Card,
  Group,
  NumberInput,
  Select,
  Stack,
  Text,
  TextInput,
  Textarea,
  Title,
} from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import { IconCheck, IconClock, IconPackage, IconPlus, IconSend, IconTrash } from '@tabler/icons-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { api, fmtDate, fmtNum, notifyError } from '../api'

/** Raport z budowy – ekran dla pracownika na telefonie lub tablecie: budowa, zużyty materiał, godziny pracy. */

type Site = { id: number; number: string; name: string; address: string; client_name?: string; status: string }
type Form = { sites: Site[]; trades: string[]; workers: { id: number; name: string }[]; me: { id: number; name: string } }
type MatLine = { key: number; material_id: string | null; label: string; name: string; unit: string; quantity: number | string }
type WorkLine = { key: number; worker: string; trade: string | null; hours: number | string }

let seq = 1
// lokalna data (nie UTC) – po północy w Polsce toISOString dawało jeszcze „wczoraj”
const today = () => {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
const MIN_DAYS_BACK = 366
const minDay = () => {
  const d = new Date()
  d.setDate(d.getDate() - MIN_DAYS_BACK)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
const MAX_QTY = 100000
const DRAFT_KEY = 'werkora_site_report_draft'
const newRequestId = () =>
  typeof crypto !== 'undefined' && 'randomUUID' in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2, 12)}`
type Draft = { site: string | null; day: string; note: string; mats: MatLine[]; work: WorkLine[] | null; requestId: string }
function loadDraft(): Draft | null {
  try {
    const raw = localStorage.getItem(DRAFT_KEY)
    return raw ? (JSON.parse(raw) as Draft) : null
  } catch {
    return null
  }
}
const emptyMat = (): MatLine => ({ key: seq++, material_id: null, label: '', name: '', unit: 'szt', quantity: '' })

function MaterialPicker({ line, onChange }: { line: MatLine; onChange: (l: MatLine) => void }) {
  const [q, setQ] = useState(line.label)
  const [dq] = useDebouncedValue(q, 250)
  const found = useQuery({
    queryKey: ['site-materials', dq],
    queryFn: () => api(`/materials?limit=30&q=${encodeURIComponent(dq)}`),
    enabled: dq.trim().length >= 2,
  })
  const items: any[] = found.data?.items ?? []
  const options = items.map((m) => ({ value: String(m.id), label: `${m.name} (${m.unit})` }))
  return (
    <Select
      label="Materiał"
      placeholder="Wpisz nazwę, np. YDY 3x2,5"
      searchable
      clearable
      size="md"
      data={line.material_id && !options.some((o) => o.value === line.material_id) ? [{ value: line.material_id, label: line.label }, ...options] : options}
      value={line.material_id}
      searchValue={q}
      onSearchChange={setQ}
      filter={({ options }) => options}
      nothingFoundMessage={dq.trim().length < 2 ? 'Wpisz co najmniej 2 znaki' : 'Brak w bibliotece – wpisz nazwę poniżej'}
      onChange={(v, opt) => {
        const m = items.find((x) => String(x.id) === v)
        onChange({ ...line, material_id: v, label: opt?.label ?? '', unit: m?.unit ?? line.unit, name: '' })
      }}
    />
  )
}

export default function SiteReport() {
  const qc = useQueryClient()
  const form = useQuery<Form>({ queryKey: ['site-report-form'], queryFn: () => api('/site-reports/form') })
  const mine = useQuery<any[]>({ queryKey: ['site-reports-mine'], queryFn: () => api('/site-reports/mine') })
  // szkic w localStorage (2.3): przeładowanie strony na budowie nie kasuje wpisanych danych
  const [draft] = useState(loadDraft)
  const [site, setSite] = useState<string | null>(draft?.site ?? null)
  const [day, setDay] = useState(draft?.day || today())
  const [note, setNote] = useState(draft?.note ?? '')
  const [mats, setMats] = useState<MatLine[]>(draft?.mats ?? [])
  const [work, setWork] = useState<WorkLine[] | null>(draft?.work ?? null)
  const [busy, setBusy] = useState(false)
  const [sent, setSent] = useState<string | null>(null)
  const [warn, setWarn] = useState<string | null>(null)
  // klucz idempotencji (2.1): ten sam do skutku wysyłki, więc ponowienie po zgubionej odpowiedzi nie tworzy duplikatu
  const requestId = useRef(draft?.requestId || newRequestId())
  const inFlight = useRef(false)
  useEffect(() => {
    if (draft) seq = Math.max(seq, ...[...(draft.mats ?? []), ...(draft.work ?? [])].map((x) => x.key + 1), 1)
  }, [])
  useEffect(() => {
    try {
      const empty = !note && mats.length === 0 && !work && !site
      if (empty) localStorage.removeItem(DRAFT_KEY)
      else localStorage.setItem(DRAFT_KEY, JSON.stringify({ site, day, note, mats, work, requestId: requestId.current }))
    } catch {
      /* pamięć pełna albo tryb prywatny */
    }
  }, [site, day, note, mats, work])

  const f = form.data
  // na start jeden wiersz godzin z zalogowaną osobą – najczęstszy przypadek
  const lines: WorkLine[] = work ?? (f ? [{ key: 0, worker: f.me.name, trade: null, hours: 8 }] : [])
  const setLines = (l: WorkLine[]) => setWork(l)
  const workerNames = [...new Set((f?.workers ?? []).map((w) => w.name))]
  const chosen = f?.sites.find((s) => String(s.id) === site)

  const validMats = mats.filter((m) => Number(m.quantity) > 0 && (m.material_id || m.name.trim()))
  const validWork = lines.filter((w) => Number(w.hours) > 0 && w.worker.trim())
  const hours = validWork.reduce((s, w) => s + Number(w.hours), 0)

  // walidacja bez cichego poprawiania wartości (2.7): użytkownik widzi, co jest nie tak
  const perWorker = new Map<string, number>()
  for (const w of validWork) perWorker.set(w.worker.trim().toLowerCase(), (perWorker.get(w.worker.trim().toLowerCase()) ?? 0) + Number(w.hours))
  const problems: string[] = []
  if (!day) problems.push('Podaj dzień pracy.')
  else if (day > today()) problems.push('Dzień pracy nie może być z przyszłości.')
  else if (day < minDay()) problems.push('Dzień pracy jest zbyt odległy – raport może dotyczyć najwyżej ostatniego roku.')
  if (lines.some((w) => Number(w.hours) > 24)) problems.push('Godziny jednej osoby nie mogą przekraczać 24 na dobę.')
  if (lines.some((w) => w.hours !== '' && Number(w.hours) < 0)) problems.push('Godziny nie mogą być ujemne.')
  if ([...perWorker.values()].some((h) => h > 24)) problems.push('Ta sama osoba ma w raporcie łącznie ponad 24 godziny.')
  if (validWork.some((w) => Number(w.hours) < 0.1)) problems.push('Najmniejsza liczba godzin to 0,1.')
  if (mats.some((m) => Number(m.quantity) > MAX_QTY)) problems.push(`Ilość materiału nie może przekraczać ${MAX_QTY.toLocaleString('pl-PL')}.`)
  if (mats.some((m) => m.quantity !== '' && Number(m.quantity) < 0)) problems.push('Ilość materiału nie może być ujemna.')
  const newStatus = chosen?.status === 'new'

  async function send() {
    if (!f || !site || inFlight.current || problems.length > 0) return
    inFlight.current = true
    setBusy(true)
    try {
      const byName = new Map(f.workers.map((w) => [w.name, w.id]))
      const res = await api('/site-reports', {
        body: {
          client_request_id: requestId.current,
          project_id: Number(site),
          report_date: day,
          note,
          materials: validMats.map((m) =>
            m.material_id ? { material_id: Number(m.material_id), quantity: String(m.quantity) } : { name: m.name.trim(), unit: m.unit || 'szt', quantity: String(m.quantity) },
          ),
          labor: validWork.map((w) => {
            const uid = byName.get(w.worker.trim())
            return { ...(uid ? { user_id: uid } : { worker_name: w.worker.trim() }), trade_name: w.trade ?? '', hours: String(w.hours) }
          }),
        },
      })
      setSent(`${chosen?.name ?? 'Budowa'} – ${fmtDate(day)}`)
      setWarn(res?.warning ?? null)
      requestId.current = newRequestId()
      try {
        localStorage.removeItem(DRAFT_KEY)
      } catch {
        /* ignorujemy */
      }
      setMats([])
      setWork(null)
      setNote('')
      qc.invalidateQueries({ queryKey: ['site-reports-mine'] })
      qc.invalidateQueries({ queryKey: ['site-reports'] })
      window.scrollTo({ top: 0, behavior: 'smooth' })
    } catch (e) {
      notifyError(e)
    } finally {
      inFlight.current = false
      setBusy(false)
    }
  }

  return (
    <Stack maw={720} mx="auto" gap="md" className="site-report">
      <Title order={2}>Raport z budowy</Title>
      {sent && (
        <Alert color="green" icon={<IconCheck size={18} />} withCloseButton onClose={() => setSent(null)} title="Raport wysłany">
          {sent}. Szef widzi go w sekcji Projekty.
        </Alert>
      )}
      {warn && (
        <Alert color="orange" withCloseButton onClose={() => setWarn(null)} title="Uwaga">
          {warn}
        </Alert>
      )}

      <Card withBorder>
        <Stack gap="sm">
          <Select
            label="Budowa"
            placeholder="Wybierz budowę"
            searchable
            size="md"
            data={(f?.sites ?? []).map((s) => ({ value: String(s.id), label: `${s.name}${s.address ? ' – ' + s.address : ''}` }))}
            value={site}
            onChange={setSite}
            nothingFoundMessage="Brak budowy o tej nazwie"
          />
          {chosen && (
            <Text size="sm" c="dimmed">
              {chosen.number}
              {chosen.client_name ? ` · ${chosen.client_name}` : ''}
            </Text>
          )}
          {newStatus && (
            <Alert color="orange" p="xs">
              To zlecenie jest jeszcze wyceną (nie zostało przyjęte do realizacji). Raport zostanie zapisany, ale upewnij się, że to właściwa budowa.
            </Alert>
          )}
          <TextInput label="Dzień pracy" type="date" size="md" value={day} min={minDay()} max={today()} onChange={(e) => setDay(e.currentTarget.value)} error={!day ? 'Podaj dzień pracy' : undefined} />
        </Stack>
      </Card>

      <Card withBorder>
        <Group justify="space-between" mb="xs">
          <Group gap={6}>
            <IconPackage size={20} aria-hidden />
            <Text fw={600}>Zużyty materiał</Text>
          </Group>
          {mats.length > 0 && <Badge variant="light">{validMats.length}</Badge>}
        </Group>
        <Stack gap="md">
          {mats.map((m, i) => (
            <Card key={m.key} withBorder p="sm" className="site-line">
              <Stack gap="xs">
                <MaterialPicker line={m} onChange={(l) => setMats(mats.map((x, j) => (j === i ? l : x)))} />
                {!m.material_id && (
                  <TextInput
                    label="albo nazwa spoza listy"
                    size="md"
                    value={m.name}
                    onChange={(e) => setMats(mats.map((x, j) => (j === i ? { ...x, name: e.currentTarget.value } : x)))}
                  />
                )}
                <Group gap="xs" align="flex-end" wrap="nowrap">
                  <NumberInput
                    label="Ilość"
                    size="md"
                    clampBehavior="none"
                    allowNegative={false}
                    error={Number(m.quantity) > MAX_QTY ? `Maksymalnie ${MAX_QTY.toLocaleString('pl-PL')}` : undefined}
                    decimalScale={3}
                    decimalSeparator=","
                    inputMode="decimal"
                    value={m.quantity}
                    onChange={(v) => setMats(mats.map((x, j) => (j === i ? { ...x, quantity: v } : x)))}
                    style={{ flex: 1 }}
                  />
                  <TextInput
                    label="J.m."
                    size="md"
                    w={90}
                    value={m.unit}
                    disabled={!!m.material_id}
                    onChange={(e) => setMats(mats.map((x, j) => (j === i ? { ...x, unit: e.currentTarget.value } : x)))}
                  />
                  <ActionIcon size={42} variant="subtle" color="red" aria-label="Usuń materiał" onClick={() => setMats(mats.filter((_, j) => j !== i))}>
                    <IconTrash size={20} />
                  </ActionIcon>
                </Group>
              </Stack>
            </Card>
          ))}
          <Button variant="light" size="md" leftSection={<IconPlus size={18} />} onClick={() => setMats([...mats, emptyMat()])}>
            Dodaj materiał
          </Button>
        </Stack>
      </Card>

      <Card withBorder>
        <Group justify="space-between" mb="xs">
          <Group gap={6}>
            <IconClock size={20} aria-hidden />
            <Text fw={600}>Godziny pracy</Text>
          </Group>
          <Text size="sm" c="dimmed">
            razem {fmtNum(hours)} h
          </Text>
        </Group>
        <Stack gap="md">
          {lines.map((w, i) => (
            <Card key={w.key} withBorder p="sm" className="site-line">
              <Stack gap="xs">
                <Autocomplete
                  label="Pracownik"
                  size="md"
                  data={workerNames}
                  value={w.worker}
                  onChange={(v) => setLines(lines.map((x, j) => (j === i ? { ...x, worker: v } : x)))}
                />
                <Group gap="xs" align="flex-end" wrap="nowrap">
                  <NumberInput
                    label="Godziny"
                    size="md"
                    clampBehavior="none"
                    allowNegative={false}
                    error={Number(w.hours) > 24 ? 'Maks. 24 h' : undefined}
                    step={0.5}
                    decimalScale={2}
                    decimalSeparator=","
                    inputMode="decimal"
                    value={w.hours}
                    onChange={(v) => setLines(lines.map((x, j) => (j === i ? { ...x, hours: v } : x)))}
                    w={110}
                  />
                  {(f?.trades.length ?? 0) > 0 && (
                    <Select
                      label="Rodzaj pracy"
                      size="md"
                      clearable
                      placeholder="domyślny"
                      data={f?.trades ?? []}
                      value={w.trade}
                      onChange={(v) => setLines(lines.map((x, j) => (j === i ? { ...x, trade: v } : x)))}
                      style={{ flex: 1 }}
                    />
                  )}
                  <ActionIcon size={42} variant="subtle" color="red" aria-label="Usuń wiersz godzin" onClick={() => setLines(lines.filter((_, j) => j !== i))}>
                    <IconTrash size={20} />
                  </ActionIcon>
                </Group>
              </Stack>
            </Card>
          ))}
          <Button variant="light" size="md" leftSection={<IconPlus size={18} />} onClick={() => setLines([...lines, { key: seq++, worker: '', trade: null, hours: 8 }])}>
            Dodaj pracownika
          </Button>
        </Stack>
      </Card>

      <Card withBorder>
        <Textarea label="Uwagi (co zrobiono, problemy)" size="md" autosize minRows={2} value={note} onChange={(e) => setNote(e.currentTarget.value)} />
      </Card>

      {problems.length > 0 && (
        <Alert color="red" p="xs">
          {problems.map((p) => (
            <div key={p}>{p}</div>
          ))}
        </Alert>
      )}
      <Button
        size="lg"
        leftSection={<IconSend size={20} />}
        loading={busy}
        disabled={!site || (validMats.length === 0 && validWork.length === 0) || problems.length > 0}
        onClick={send}
        className="site-send"
      >
        Wyślij raport
      </Button>

      {(mine.data?.length ?? 0) > 0 && (
        <Stack gap="xs" mt="md">
          <Text fw={600}>Moje ostatnie raporty</Text>
          {mine.data!.slice(0, 10).map((r) => (
            <Card key={r.id} withBorder p="sm">
              <Group justify="space-between" wrap="nowrap">
                <div>
                  <Text fw={500}>{r.project_name}</Text>
                  <Text size="sm" c="dimmed">
                    {fmtDate(r.report_date)} · {r.materials.length} materiał(y) · {fmtNum(r.labor_hours)} h
                  </Text>
                </div>
                <Badge color="green" variant="light" style={{ flexShrink: 0, overflow: 'visible' }}>
                  Wysłany
                </Badge>
              </Group>
            </Card>
          ))}
        </Stack>
      )}
    </Stack>
  )
}
