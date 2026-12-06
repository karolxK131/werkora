import { Button, Card, Checkbox, Group, NumberInput, Stack, Text, TextInput, Title } from '@mantine/core'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, notifyError, notifyOk } from '../api'

type Company = { id: number; name: string; tax_id: string | null; address: string | null; timezone: string }
type CompanySettings = {
  night_start: string
  default_settlement_months: number
  overtime_annual_limit_h: number
  require_full_allocation: boolean
}
type Holiday = { date: string; name: string }

const YEAR = new Date().getFullYear()

export default function Settings() {
  const company = useQuery({ queryKey: ['company'], queryFn: () => api<Company>('/org/company') })
  const settings = useQuery({ queryKey: ['company-settings'], queryFn: () => api<CompanySettings>('/org/settings') })
  const holidays = useQuery({ queryKey: ['holidays', YEAR], queryFn: () => api<Holiday[]>(`/org/holidays?year=${YEAR}`) })
  if (!company.data || !settings.data) return null
  return <SettingsForm company={company.data} settings={settings.data} holidays={holidays.data ?? []} />
}

function SettingsForm(props: { company: Company; settings: CompanySettings; holidays: Holiday[] }) {
  const qc = useQueryClient()
  const [c, setC] = useState({
    name: props.company.name,
    tax_id: props.company.tax_id ?? '',
    address: props.company.address ?? '',
  })
  const [s, setS] = useState<CompanySettings>({ ...props.settings, night_start: props.settings.night_start.slice(0, 5) })
  const year = YEAR
  const holidays = { data: props.holidays }

  async function save() {
    try {
      await api('/org/company', { method: 'PUT', body: { ...c, tax_id: c.tax_id || null, address: c.address || null } })
      await api('/org/settings', { method: 'PATCH', body: s })
      notifyOk('Zapisano ustawienia')
      qc.invalidateQueries()
    } catch (e) {
      notifyError(e)
    }
  }

  return (
    <Stack maw={640}>
      <Title order={2}>Ustawienia firmy</Title>
      <Card withBorder>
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
          <NumberInput
            label="Domyślny okres rozliczeniowy (miesiące)"
            min={1}
            max={12}
            value={s.default_settlement_months}
            onChange={(v) => setS({ ...s, default_settlement_months: Number(v) || 1 })}
          />
          <NumberInput
            label="Roczny limit nadgodzin (h)"
            min={0}
            max={416}
            value={s.overtime_annual_limit_h}
            onChange={(v) => setS({ ...s, overtime_annual_limit_h: Number(v) || 0 })}
          />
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
      <Card withBorder>
        <Title order={4} mb="sm">
          Święta w {year} r.
        </Title>
        {holidays.data?.map((h) => (
          <Text key={h.date} size="sm">
            {new Date(h.date).toLocaleDateString('pl-PL', { day: 'numeric', month: 'long', weekday: 'short' })} – {h.name}
          </Text>
        ))}
      </Card>
    </Stack>
  )
}
