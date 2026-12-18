// Werkora: ustawienia modułów Czas pracy i Projektowanie na wspólnej stronie ustawień (Wyceny → /ustawienia).
// Czas pracy ma własne API pod /api/v1 na tej samej domenie – sesja i token CSRF platformy działają też tam.
import { Alert, Button, Card, Checkbox, Group, NumberInput, Select, Stack, Text, TextInput, Title } from '@mantine/core'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { csrfToken, notifyError, notifyOk } from '../api'

async function czas<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const headers: Record<string, string> = {}
  const t = csrfToken()
  if (t && method !== 'GET') headers['X-CSRF-Token'] = t
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const r = await fetch(`/api/v1${path}`, { method, headers, credentials: 'same-origin', body: body === undefined ? undefined : JSON.stringify(body) })
  if (!r.ok) {
    let d = `Czas pracy: błąd ${r.status}`
    try {
      const b = await r.json()
      if (typeof b?.detail === 'string') d = b.detail
    } catch {
      /* pusta odpowiedź */
    }
    throw new Error(d)
  }
  return r.json() as Promise<T>
}

type CzasCompany = { name: string; tax_id: string | null; address: string | null }
type CzasSettings = {
  night_start: string
  default_settlement_months: number
  overtime_annual_limit_h: number
  require_full_allocation: boolean
}
type Holiday = { date: string; name: string }
const YEAR = new Date().getFullYear()

/** Ustawienia Czasu pracy (dawniej „Ustawienia firmy” w module Czas pracy). */
export function TimeSettings() {
  const company = useQuery({ queryKey: ['czas-company'], queryFn: () => czas<CzasCompany>('/org/company'), retry: false })
  const settings = useQuery({ queryKey: ['czas-settings'], queryFn: () => czas<CzasSettings>('/org/settings'), retry: false })
  const holidays = useQuery({ queryKey: ['czas-holidays', YEAR], queryFn: () => czas<Holiday[]>(`/org/holidays?year=${YEAR}`), retry: false })
  const err = company.error || settings.error
  if (err)
    return (
      <Alert color="gray" title="Nie można wczytać ustawień Czasu pracy">
        {(err as Error).message}. Ustawienia Czasu pracy zmienia właściciel albo administrator w tym module.
      </Alert>
    )
  if (!company.data || !settings.data) return null
  return <TimeSettingsForm company={company.data} settings={settings.data} holidays={holidays.data ?? []} />
}

function TimeSettingsForm(props: { company: CzasCompany; settings: CzasSettings; holidays: Holiday[] }) {
  const qc = useQueryClient()
  const [c, setC] = useState({ name: props.company.name, tax_id: props.company.tax_id ?? '', address: props.company.address ?? '' })
  const [s, setS] = useState<CzasSettings>({ ...props.settings, night_start: props.settings.night_start.slice(0, 5) })
  async function save() {
    try {
      await czas('/org/company', 'PUT', { ...c, tax_id: c.tax_id || null, address: c.address || null })
      await czas('/org/settings', 'PATCH', s)
      notifyOk('Zapisano ustawienia Czasu pracy')
      qc.invalidateQueries({ queryKey: ['czas-company'] })
      qc.invalidateQueries({ queryKey: ['czas-settings'] })
    } catch (e) {
      notifyError(e)
    }
  }
  return (
    <Stack maw={640}>
      <Card withBorder>
        <Title order={4} mb="sm">
          Firma w Czasie pracy
        </Title>
        <Stack>
          <TextInput label="Nazwa firmy" required value={c.name} onChange={(e) => setC({ ...c, name: e.currentTarget.value })} />
          <TextInput label="NIP" value={c.tax_id} onChange={(e) => setC({ ...c, tax_id: e.currentTarget.value })} />
          <TextInput label="Adres" value={c.address} onChange={(e) => setC({ ...c, address: e.currentTarget.value })} />
        </Stack>
      </Card>
      <Card withBorder>
        <Title order={4} mb="sm">
          Czas pracy
        </Title>
        <Stack>
          <TextInput
            label="Początek pory nocnej"
            description="Pora nocna trwa 8 godzin między 21:00 a 7:00 (wg regulaminu pracy)"
            type="time"
            value={s.night_start}
            onChange={(e) => setS({ ...s, night_start: e.currentTarget.value })}
          />
          <NumberInput label="Domyślny okres rozliczeniowy (miesiące)" min={1} max={12} value={s.default_settlement_months}
            onChange={(v) => setS({ ...s, default_settlement_months: Number(v) || 1 })} />
          <NumberInput label="Roczny limit nadgodzin (h)" min={0} max={416} value={s.overtime_annual_limit_h}
            onChange={(v) => setS({ ...s, overtime_annual_limit_h: Number(v) || 0 })} />
          <Checkbox
            label="Wymagaj rozdzielenia całego czasu pracy na projekty przy wysyłce karty"
            description="Dotyczy osób przypisanych do projektów; resztę dnia można oznaczyć jako prace wewnętrzne"
            checked={s.require_full_allocation}
            onChange={(e) => setS({ ...s, require_full_allocation: e.currentTarget.checked })}
          />
        </Stack>
      </Card>
      <Group>
        <Button onClick={save}>Zapisz</Button>
      </Group>
      {props.holidays.length > 0 && (
        <Card withBorder>
          <Title order={4} mb="sm">
            Święta w {YEAR} r.
          </Title>
          {props.holidays.map((h) => (
            <Text key={h.date} size="sm">
              {new Date(h.date).toLocaleDateString('pl-PL', { day: 'numeric', month: 'long', weekday: 'short' })} – {h.name}
            </Text>
          ))}
        </Card>
      )}
    </Stack>
  )
}

/** Domyślne ustawienia nowych projektów w Projektowaniu. Klucz i pola czyta apps/planer/src/model/factory.ts. */
export const PLAN_DEFAULTS_KEY = 'werkora.plan.defaults'
type RouteMethod = 'plaster' | 'conduit' | 'ceiling' | 'surface'
type PlanDefaults = { routeHeightCm: number; endReserveCm: number; boardReserveCm: number; cableWastePercent: number; symbolScale: number; routeMethod: RouteMethod }
const ROUTE_METHODS: { value: RouteMethod; label: string }[] = [
  { value: 'plaster', label: 'Pod tynkiem (bruzda)' },
  { value: 'conduit', label: 'W peszlu pod tynkiem' },
  { value: 'ceiling', label: 'W stropie / posadzce (peszel)' },
  { value: 'surface', label: 'Natynkowo (korytko)' },
]
const PLAN_FALLBACK: PlanDefaults = { routeHeightCm: 250, endReserveCm: 20, boardReserveCm: 100, cableWastePercent: 5, symbolScale: 1, routeMethod: 'plaster' }

function readPlanDefaults(): PlanDefaults {
  try {
    return { ...PLAN_FALLBACK, ...(JSON.parse(localStorage.getItem(PLAN_DEFAULTS_KEY) ?? '{}') as Partial<PlanDefaults>) }
  } catch {
    return PLAN_FALLBACK
  }
}

export function PlanSettings() {
  const [d, setD] = useState<PlanDefaults>(readPlanDefaults)
  const num = (k: keyof PlanDefaults) => (v: string | number) => setD({ ...d, [k]: Number(v) || 0 })
  return (
    <Stack maw={640}>
      <Card withBorder>
        <Title order={4} mb={4}>
          Domyślne ustawienia nowych projektów
        </Title>
        <Text size="sm" c="dimmed" mb="sm">
          Każdy nowy projekt w Projektowaniu zaczyna z tymi wartościami. Pojedynczy projekt możesz zmienić w jego
          właściwościach (panel po prawej, gdy nic nie jest zaznaczone). Zapisywane na tym urządzeniu – Projektowanie
          działa także bez internetu.
        </Text>
        <Stack>
          <NumberInput label="Wysokość tras (cm)" description="Np. 250 cm pod stropem, 0 w posadzce" min={0} step={10} value={d.routeHeightCm} onChange={num('routeHeightCm')} />
          <NumberInput label="Zapas w puszce (cm)" description="Na każdym końcu trasy przy gnieździe, łączniku, oprawie" min={0} step={5} value={d.endReserveCm} onChange={num('endReserveCm')} />
          <NumberInput label="Zapas przy rozdzielnicy (cm)" description="Na końcu trasy przy rozdzielnicy (podłączenie aparatów)" min={0} step={10} value={d.boardReserveCm} onChange={num('boardReserveCm')} />
          <Select label="Ułożenie tras" description="Z niego liczone są bruzdy, peszel i korytka" data={ROUTE_METHODS} allowDeselect={false} value={d.routeMethod}
            onChange={(v) => v && setD({ ...d, routeMethod: v as RouteMethod })} />
          <NumberInput label="Naddatek przewodów (%)" min={0} max={100} value={d.cableWastePercent} onChange={num('cableWastePercent')} />
          <NumberInput label="Skala symboli" description="1 = ok. 4–5 mm na wydruku" min={0.1} max={10} step={0.1} decimalScale={2} value={d.symbolScale}
            onChange={(v) => setD({ ...d, symbolScale: Math.min(10, Math.max(0.1, Number(v) || 1)) })} />
        </Stack>
      </Card>
      <Group>
        <Button
          onClick={() => {
            localStorage.setItem(PLAN_DEFAULTS_KEY, JSON.stringify(d))
            notifyOk('Zapisano domyślne ustawienia Projektowania')
          }}
        >
          Zapisz
        </Button>
        <Button variant="default" onClick={() => setD(PLAN_FALLBACK)}>
          Przywróć fabryczne
        </Button>
      </Group>
    </Stack>
  )
}
