import { Badge, Button, Card, Group, NumberInput, Select, SimpleGrid, Stack, Switch, Table, Text, TextInput, Textarea } from '@mantine/core'
import { DateInput } from '@mantine/dates'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { STATUS, api, download, fmtDate, fmtDateTime, fmtMoney, fmtNum, notifyError, notifyOk } from '../../api'
import type { Mut } from '../ProjectEditor'
import { markDirty } from './dirty'
import { languageOptions, useAppConfig } from '../../appConfig'

export function useForm(p: any, keys: string[], formKey = keys[0]) {
  const init = () => Object.fromEntries(keys.map((k) => [k, p[k] ?? '']))
  const [f, setF] = useState<any>(init)
  useEffect(() => setF(init()), [p.id, p.updated_at])
  // niezapisane zmiany: ostrzeżenie przy zmianie zakładki i zamknięciu karty (P11)
  const dirty = JSON.stringify(f) !== JSON.stringify(init())
  useEffect(() => {
    markDirty(formKey, dirty)
    return () => markDirty(formKey, false)
  }, [dirty])
  return [f, (k: string, v: any) => setF((x: any) => ({ ...x, [k]: v }))] as const
}

export function DataTab({ p, mut, canEdit }: { p: any; mut: Mut; canEdit: boolean }) {
  const clients = useQuery({ queryKey: ['clients'], queryFn: () => api('/clients') })
  const users = useQuery({ queryKey: ['users'], queryFn: () => api('/auth/users') })
  const keys = ['name', 'client_id', 'investment_address', 'object_type', 'installation_type', 'area_m2', 'floors', 'deadline', 'responsible_id', 'notes']
  const [f, set] = useForm(p, keys)
  async function save() {
    const body: any = { ...f }
    body.area_m2 = f.area_m2 === '' ? null : String(f.area_m2)
    body.floors = f.floors === '' ? null : Number(f.floors)
    body.deadline = f.deadline || null
    body.client_id = f.client_id ? Number(f.client_id) : null
    body.responsible_id = f.responsible_id ? Number(f.responsible_id) : null
    await mut(`/projects/${p.id}`, { method: 'PATCH', body })
    notifyOk('Zapisano dane projektu')
  }
  return (
    <Card withBorder>
      <Stack>
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <TextInput label="Nazwa projektu" value={f.name} disabled={!canEdit} onChange={(e) => set('name', e.currentTarget.value)} />
          <TextInput label="Numer projektu" value={p.number} disabled />
          <Select
            label="Klient"
            searchable
            clearable
            data={(clients.data || []).map((c: any) => ({ value: String(c.id), label: c.name }))}
            value={f.client_id ? String(f.client_id) : null}
            disabled={!canEdit}
            onChange={(v) => set('client_id', v)}
          />
          <Select
            label="Osoba odpowiedzialna"
            clearable
            data={(users.data || []).map((u: any) => ({ value: String(u.id), label: u.name }))}
            value={f.responsible_id ? String(f.responsible_id) : null}
            disabled={!canEdit}
            onChange={(v) => set('responsible_id', v)}
          />
          <TextInput label="Adres inwestycji" value={f.investment_address} disabled={!canEdit} onChange={(e) => set('investment_address', e.currentTarget.value)} />
          <TextInput label="Rodzaj obiektu" value={f.object_type} disabled={!canEdit} onChange={(e) => set('object_type', e.currentTarget.value)} />
          <TextInput label="Rodzaj instalacji" value={f.installation_type} disabled={!canEdit} onChange={(e) => set('installation_type', e.currentTarget.value)} />
          <Group grow>
            <NumberInput label="Powierzchnia [m²]" decimalSeparator="," value={f.area_m2 === '' ? '' : Number(f.area_m2)} disabled={!canEdit} onChange={(v) => set('area_m2', v)} />
            <NumberInput label="Kondygnacje" min={0} value={f.floors === '' ? '' : Number(f.floors)} disabled={!canEdit} onChange={(v) => set('floors', v)} />
          </Group>
          <TextInput label="Kraj / waluta" value={`${p.country} / ${p.currency}`} disabled description="Ustalane przy tworzeniu – ceny nie są przenoszone między rynkami" />
          <DateInput label="Termin realizacji" valueFormat="DD.MM.YYYY" clearable value={f.deadline ? new Date(f.deadline) : null} disabled={!canEdit} onChange={(d: any) => set('deadline', d ? new Date(d).toISOString().slice(0, 10) : null)} />
          <TextInput label="Data utworzenia" value={fmtDateTime(p.created_at)} disabled />
        </SimpleGrid>
        <Textarea label="Notatki wewnętrzne" autosize minRows={3} value={f.notes} disabled={!canEdit} onChange={(e) => set('notes', e.currentTarget.value)} />
        {p.client && (
          <Text size="sm" c="dimmed">
            Kontakt: {[p.client.contact_person, p.client.phone, p.client.email, p.client.address].filter(Boolean).join(' · ') || 'brak danych – uzupełnij w zakładce Klienci'}
          </Text>
        )}
        {canEdit && (
          <Group justify="flex-end">
            <Button onClick={save}>Zapisz</Button>
          </Group>
        )}
      </Stack>
    </Card>
  )
}

export function OfferTab({ p, mut, canEdit }: { p: any; mut: Mut; canEdit: boolean }) {
  const cfg = useAppConfig()
  const qc = useQueryClient()
  const company = useQuery({ queryKey: ['company'], queryFn: () => api('/settings/company') })
  const offers = useQuery({ queryKey: ['offers', p.id], queryFn: () => api(`/offers?project_id=${p.id}`) })
  const keys = ['scope_description', 'execution_time', 'payment_terms', 'warranty_terms', 'exclusions', 'offer_notes', 'offer_language']
  const [f, set] = useForm(p, keys)
  const [opts, setOpts] = useState({ reveal_breakdown: false, include_variants: false, mark_sent: true, accept_missing_prices: false })

  async function save() {
    const body: any = {}
    for (const k of keys) body[k] = f[k] === '' && ['payment_terms', 'warranty_terms', 'exclusions'].includes(k) ? null : f[k]
    await mut(`/projects/${p.id}`, { method: 'PATCH', body })
    notifyOk('Zapisano treść oferty')
  }

  async function generate(kind: string) {
    try {
      await save()
      await download(`/projects/${p.id}/offers`, { method: 'POST', body: { kind, language: f.offer_language, ...opts } })
      qc.invalidateQueries({ queryKey: ['offers', p.id] })
      qc.invalidateQueries({ queryKey: ['project', String(p.id)] })
      notifyOk('Oferta wygenerowana i zapisana jako wersja projektu')
    } catch (e) {
      notifyError(e)
    }
  }

  const ph = (k: string) => (company.data?.[k] ? `Domyślnie z ustawień firmy: ${company.data[k]}` : 'Uzupełnij lub ustaw domyślny tekst w Ustawieniach')

  return (
    <Stack>
      <Card withBorder>
        <Stack>
          <Group grow>
            <Select
              label="Język oferty"
              data={languageOptions(cfg, f.offer_language)}
              value={f.offer_language}
              disabled={!canEdit}
              allowDeselect={false}
              onChange={(v) => set('offer_language', v)}
            />
            <TextInput label="Termin realizacji" value={f.execution_time} disabled={!canEdit} onChange={(e) => set('execution_time', e.currentTarget.value)} />
          </Group>
          <Textarea label="Zakres prac (opis dla klienta)" autosize minRows={3} value={f.scope_description} disabled={!canEdit} onChange={(e) => set('scope_description', e.currentTarget.value)} />
          <Textarea label="Warunki płatności" placeholder={ph('payment_terms')} autosize minRows={2} value={f.payment_terms ?? ''} disabled={!canEdit} onChange={(e) => set('payment_terms', e.currentTarget.value)} />
          <Textarea label="Warunki gwarancji" placeholder={ph('warranty_terms')} autosize minRows={2} value={f.warranty_terms ?? ''} disabled={!canEdit} onChange={(e) => set('warranty_terms', e.currentTarget.value)} />
          <Textarea label="Wyłączenia z zakresu prac" placeholder={ph('exclusions')} autosize minRows={2} value={f.exclusions ?? ''} disabled={!canEdit} onChange={(e) => set('exclusions', e.currentTarget.value)} />
          <Textarea label="Dodatkowe uwagi" autosize minRows={2} value={f.offer_notes} disabled={!canEdit} onChange={(e) => set('offer_notes', e.currentTarget.value)} />
          <Group>
            <Switch label="Ujawnij strukturę kosztów (materiały / robocizna / narzuty)" checked={opts.reveal_breakdown} onChange={(e) => setOpts({ ...opts, reveal_breakdown: e.currentTarget.checked })} />
            <Switch label="Dołącz porównanie wariantów" disabled={!p.variant_group} checked={opts.include_variants} onChange={(e) => setOpts({ ...opts, include_variants: e.currentTarget.checked })} />
            <Switch label="Ustaw status „Wysłany”" checked={opts.mark_sent} onChange={(e) => setOpts({ ...opts, mark_sent: e.currentTarget.checked })} />
            <Switch
              label="Generuj mimo braków cen"
              color="orange"
              checked={opts.accept_missing_prices}
              onChange={(e) => setOpts({ ...opts, accept_missing_prices: e.currentTarget.checked })}
            />
          </Group>
          <Text size="xs" c="dimmed">
            Oferta nie pokazuje cen zakupu, stawek, marży ani zysku – chyba że świadomie włączysz ujawnienie struktury kosztów. Każda oferta zapisuje zamrożoną wersję projektu. Jeśli w kosztorysie brakuje cen materiałów, sprzętu lub stawek robocizny, program poda listę braków i wygeneruje ofertę dopiero po świadomym potwierdzeniu.
          </Text>
          {canEdit && (
            <Group justify="flex-end">
              <Button variant="default" onClick={save}>
                Zapisz treść
              </Button>
              <Button variant="light" onClick={() => generate('simple')}>
                Oferta uproszczona PDF
              </Button>
              <Button onClick={() => generate('detailed')}>Oferta szczegółowa PDF</Button>
            </Group>
          )}
        </Stack>
      </Card>
      <Card withBorder>
        <Text fw={600} mb="sm">
          Wygenerowane oferty
        </Text>
        <Text size="xs" c="dimmed" mb="xs">
          Każda oferta jest zapisana w archiwum w chwili wystawienia – pobranie zwraca dokładnie ten sam plik, który dostał klient, niezależnie od późniejszych zmian cen, stawek czy danych firmy.
        </Text>
        <Table>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Numer</Table.Th>
              <Table.Th>Rodzaj</Table.Th>
              <Table.Th>Data</Table.Th>
              <Table.Th>Ważna do</Table.Th>
              <Table.Th className="num">Netto</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {(offers.data || []).map((o: any) => (
              <Table.Tr key={o.id}>
                <Table.Td>
                  {o.number}{' '}
                  {o.reconstructed && (
                    <Badge size="xs" color="orange" title="Oferta wystawiona przed archiwum dokumentów – plik odtworzony z zapisanej wersji, nie oryginał wysłany klientowi">
                      odtworzona
                    </Badge>
                  )}
                  {o.sha256 && (
                    <Text size="xs" c="dimmed" ff="monospace" title={`SHA-256: ${o.sha256}`}>
                      SHA-256 {o.sha256.slice(0, 12)}…
                    </Text>
                  )}
                </Table.Td>
                <Table.Td>
                  {o.kind === 'detailed' ? 'szczegółowa' : 'uproszczona'} ({o.language})
                </Table.Td>
                <Table.Td>{fmtDate(o.issued_at)}</Table.Td>
                <Table.Td>{fmtDate(o.valid_until)}</Table.Td>
                <Table.Td className="num">{fmtMoney(o.net, o.currency)}</Table.Td>
                <Table.Td>
                  <Group gap={4} wrap="nowrap">
                    <Button size="xs" variant="subtle" onClick={() => download(`/offers/${o.id}/pdf`).catch(notifyError)}>
                      Pobierz
                    </Button>
                    <Button size="xs" variant="subtle" color="gray" title="Wersja wewnętrzna z rozbiciem kosztów (materiały / robocizna / narzuty)" onClick={() => download(`/offers/${o.id}/pdf?reveal_breakdown=true`).catch(notifyError)}>
                      Rozbicie
                    </Button>
                  </Group>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Card>
    </Stack>
  )
}

const ACTIONS: Record<string, string> = {
  create: 'Utworzenie',
  update: 'Zmiana danych',
  status: 'Zmiana statusu',
  add_item: 'Dodanie pozycji',
  update_item: 'Zmiana pozycji',
  delete_item: 'Usunięcie pozycji',
  add_section: 'Dodanie sekcji',
  update_section: 'Zmiana sekcji',
  delete_section: 'Usunięcie sekcji',
  add_component: 'Dodanie składnika',
  update_component: 'Zmiana składnika',
  delete_component: 'Usunięcie składnika',
  create_version: 'Zapis wersji',
  restore_version: 'Przywrócenie wersji',
  refresh_prices: 'Aktualizacja cen',
  create_offer: 'Wygenerowanie oferty',
  duplicate: 'Utworzenie jako kopia',
  copy_items: 'Skopiowanie pozycji',
  delete: 'Przeniesienie do kosza',
  restore: 'Przywrócenie z kosza',
  approve_version: 'Zatwierdzenie wersji',
  reopen: 'Powrót do wyceny',
}

const FIELD_PL: Record<string, string> = {
  name: 'nazwa', quantity: 'ilość', unit: 'j.m.', notes: 'notatki', status: 'status', client_id: 'klient',
  vat_rate: 'VAT', payment_terms: 'warunki płatności', unit_cost: 'cena', qty_per_unit: 'ilość/jedn.', norm_hours: 'norma h',
  waste_pct: 'zużycie %', pricing_mode: 'sposób wyceny', fixed_unit_price: 'cena ręczna', area_m2: 'powierzchnia',
}

const num = (v: any) => (v !== null && v !== '' && !isNaN(Number(v)) ? fmtNum(v, 4) : String(v ?? '—'))

/** Szczegóły wpisu historii jako czytelny tekst (zamiast surowego JSON). */
function describe(d: any): string {
  const parts: string[] = []
  if (d.name) parts.push(`„${d.name}”`)
  if (d.item) parts.push(`pozycja „${d.item}”`)
  if (d.number !== undefined) parts.push(`nr ${d.number}`)
  if (d.old !== undefined && d.new !== undefined) parts.push(`${STATUS[d.old]?.label ?? d.old} → ${STATUS[d.new]?.label ?? d.new}`)
  if (d.reason) parts.push(`powód: ${d.reason}`)
  if (d.label) parts.push(`opis: ${d.label}`)
  if (d.quantity !== undefined && d.name) parts.push(`ilość ${num(d.quantity)}`)
  if (d.changes !== undefined) parts.push(`zmienionych cen: ${d.changes}`)
  if (d.count !== undefined) parts.push(`pozycji: ${d.count}`)
  for (const [k, v] of Object.entries<any>(d.fields || {})) parts.push(`${FIELD_PL[k] ?? k}: ${num(v.old)} → ${num(v.new)}`)
  return parts.join(' · ')
}

export function HistoryTab({ p }: { p: any }) {
  const { data = [] } = useQuery({ queryKey: ['history', p.id, p.updated_at], queryFn: () => api(`/projects/${p.id}/history`) })
  return (
    <Card withBorder>
      <div className="table-scroll">
        <Table>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Data</Table.Th>
              <Table.Th>Użytkownik</Table.Th>
              <Table.Th>Operacja</Table.Th>
              <Table.Th>Szczegóły</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {data.map((h: any, i: number) => {
              const { item_data, ...rest } = h.detail || {}
              return (
                <Table.Tr key={i}>
                  <Table.Td style={{ whiteSpace: 'nowrap' }}>{fmtDateTime(h.ts)}</Table.Td>
                  <Table.Td>{h.user}</Table.Td>
                  <Table.Td>{ACTIONS[h.action] || h.action}</Table.Td>
                  <Table.Td>
                    <Text size="xs" style={{ maxWidth: 520 }}>
                      {describe(rest) || '—'}
                    </Text>
                  </Table.Td>
                </Table.Tr>
              )
            })}
          </Table.Tbody>
        </Table>
      </div>
    </Card>
  )
}
