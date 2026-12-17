import { Alert, Badge, Button, Card, ColorInput, FileButton, Group, Image, Modal, NumberInput, PasswordInput, Select, SimpleGrid, Stack, Table, Text, TextInput, Textarea, Title } from '@mantine/core'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useCanSeeCosts, useIsAdmin, useMe } from '../App'
import { api, clearSession, download, fmtDateTime, fmtNum, notifyError, notifyOk } from '../api'
import { SurchargeEditor } from './project/SettingsTab'
import { ActiveSessions, MfaPanel, TenantSecurity } from '../components/Mfa'
import { DeleteAccount, TenantDataPanel } from '../components/TenantData'
import ModuleAccess from './ModuleAccess'
import { PlanSettings, TimeSettings } from '../components/ModuleSettings'

function Company({ isAdmin }: { isAdmin: boolean }) {
  const costs = useCanSeeCosts()
  const qc = useQueryClient()
  const { data } = useQuery({ queryKey: ['company'], queryFn: () => api('/settings/company') })
  const [f, setF] = useState<any>(null)
  const [logoV, setLogoV] = useState(0)
  const [logoUrl, setLogoUrl] = useState<string | null>(null)
  useEffect(() => {
    if (data) setF(data)
  }, [data])
  useEffect(() => {
    if (!data?.has_logo) return
    fetch('/api/settings/company/logo', { credentials: 'same-origin' })
      .then((r) => (r.ok ? r.blob() : null))
      .then((b) => b && setLogoUrl(URL.createObjectURL(b)))
  }, [data?.has_logo, logoV])
  const [saving, setSaving] = useState(false)
  if (!f) return null
  const set = (k: string, v: any) => setF({ ...f, [k]: v })

  async function save(extra: any = {}) {
    if (saving) return
    setSaving(true)
    try {
      const body = { ...f, ...extra }
      for (const k of ['id', 'created_at', 'updated_at', 'has_logo', 'logo_mime']) delete body[k]
      body.hours_per_day = String(body.hours_per_day)
      const r = await api('/settings/company', { method: 'PUT', body })
      qc.setQueryData(['company'], r)
      notifyOk('Zapisano ustawienia firmy')
    } catch (e) {
      notifyError(e)
    } finally {
      setSaving(false)
    }
  }

  return (
    <Stack>
      <Card withBorder>
        <Text fw={600} mb="sm">
          Dane firmy (nagłówek oferty)
        </Text>
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <TextInput label="Nazwa firmy" value={f.name} disabled={!isAdmin} onChange={(e) => set('name', e.currentTarget.value)} />
          <TextInput label="NIP" value={f.tax_id} disabled={!isAdmin} onChange={(e) => set('tax_id', e.currentTarget.value)} />
          <TextInput label="Telefon" value={f.phone} disabled={!isAdmin} onChange={(e) => set('phone', e.currentTarget.value)} />
          <TextInput label="E-mail" value={f.email} disabled={!isAdmin} onChange={(e) => set('email', e.currentTarget.value)} />
          <TextInput label="Strona www" value={f.website} disabled={!isAdmin} onChange={(e) => set('website', e.currentTarget.value)} />
          <TextInput label="Rachunek bankowy" value={f.bank_account} disabled={!isAdmin} onChange={(e) => set('bank_account', e.currentTarget.value)} />
        </SimpleGrid>
        <Textarea mt="sm" label="Adres" autosize value={f.address} disabled={!isAdmin} onChange={(e) => set('address', e.currentTarget.value)} />
        <Group mt="md" align="flex-end">
          {logoUrl && <Image src={logoUrl} h={50} w="auto" fit="contain" />}
          {isAdmin && (
            <FileButton
              accept="image/png,image/jpeg"
              onChange={async (file) => {
                if (!file) return
                const form = new FormData()
                form.append('file', file)
                try {
                  await api('/settings/company/logo', { form, method: 'POST' })
                  qc.invalidateQueries({ queryKey: ['company'] })
                  setLogoV(logoV + 1)
                  notifyOk('Wgrano logo')
                } catch (e) {
                  notifyError(e)
                }
              }}
            >
              {(props) => (
                <Button variant="default" {...props}>
                  Wgraj logo (PNG/JPG)
                </Button>
              )}
            </FileButton>
          )}
          <ColorInput label="Kolor oferty" w={160} value={f.offer_color} disabled={!isAdmin} onChange={(v) => set('offer_color', v)} format="hex" />
          <TextInput label="Podpis (imię, nazwisko, funkcja)" value={f.signature_name} disabled={!isAdmin} onChange={(e) => set('signature_name', e.currentTarget.value)} />
        </Group>
      </Card>
      <Card withBorder>
        <Text fw={600} mb="sm">
          Domyślne warunki ofert
        </Text>
        <SimpleGrid cols={{ base: 1, sm: 3 }}>
          <NumberInput label="Ważność oferty [dni]" min={1} value={f.offer_validity_days} disabled={!isAdmin} onChange={(v) => set('offer_validity_days', Number(v))} />
          <NumberInput label="Przechowywanie ofert po anonimizacji klienta [lata]" description="Potem oferty są usuwane automatycznie (RODO)" min={1} max={30} value={f.offer_retention_years ?? 6} disabled={!isAdmin} onChange={(v) => set('offer_retention_years', Number(v))} />
          <TextInput label="Prefiks numeru projektu" description="litery, cyfry, „-” lub „_” (bez „/”), do 10 znaków" maxLength={10} value={f.project_number_prefix} disabled={!isAdmin} onChange={(e) => set('project_number_prefix', e.currentTarget.value)} />
        </SimpleGrid>
        <Textarea mt="sm" label="Warunki płatności" autosize value={f.payment_terms} disabled={!isAdmin} onChange={(e) => set('payment_terms', e.currentTarget.value)} />
        <Textarea mt="sm" label="Warunki gwarancji" autosize value={f.warranty_terms} disabled={!isAdmin} onChange={(e) => set('warranty_terms', e.currentTarget.value)} />
        <Textarea mt="sm" label="Wyłączenia z zakresu" autosize value={f.exclusions} disabled={!isAdmin} onChange={(e) => set('exclusions', e.currentTarget.value)} />
        <TextInput mt="sm" label="Stopka oferty" description="do 200 znaków – drukowana na każdej stronie oferty" maxLength={200} value={f.offer_footer} disabled={!isAdmin} onChange={(e) => set('offer_footer', e.currentTarget.value)} />
      </Card>
      {costs && <Card withBorder>
        <Text fw={600} mb="sm">
          Domyślne ustawienia nowych wycen
        </Text>
        <SimpleGrid cols={{ base: 1, sm: 3 }} mb="md">
          <NumberInput label="Wielkość zespołu" min={1} value={f.crew_size} disabled={!isAdmin} onChange={(v) => set('crew_size', Number(v))} />
          <NumberInput label="Godzin pracy dziennie" min={1} max={24} decimalSeparator="," value={Number(f.hours_per_day)} disabled={!isAdmin} onChange={(v) => set('hours_per_day', v)} />
        </SimpleGrid>
        <Text size="sm" fw={500} mb={4}>
          Domyślne narzuty (kopiowane do każdego nowego projektu)
        </Text>
        <SurchargeEditor value={f.default_surcharges} canEdit={isAdmin} onSave={(rows) => save({ default_surcharges: rows })} />
      </Card>}
      {isAdmin && (
        <Group justify="flex-end">
          <Button onClick={() => save()} loading={saving}>
            Zapisz ustawienia firmy
          </Button>
        </Group>
      )}
    </Stack>
  )
}

const TENANT_ROLE_LABEL: Record<string, string> = {
  owner: 'Właściciel',
  admin: 'Administrator',
  estimator: 'Kosztorysant (edycja)',
  employee: 'Pracownik (podgląd bez kosztów)',
  monter: 'Monter (tylko raport z budowy)',
  member: 'Bez dostępu do Wycen (inne moduły Werkora)',
}

// Rola wysyłana do API (owner zmienia się tylko przez „Przekaż firmę”).
const ROLE_OPTIONS = [
  { value: 'admin', label: 'Administrator' },
  { value: 'estimator', label: 'Kosztorysant (edycja)' },
  { value: 'viewer', label: 'Pracownik (podgląd bez kosztów)' },
  { value: 'monter', label: 'Monter (tylko raport z budowy)' },
  { value: 'none', label: 'Bez dostępu do Wycen (np. monter w Czasie pracy)' },
]

export function Users() {
  const qc = useQueryClient()
  const me = useMe()
  const { data = [] } = useQuery({ queryKey: ['users'], queryFn: () => api('/auth/users') })
  const [edit, setEdit] = useState<any | null>(null)
  const myRole = me.data?.tenant_role
  const isAdmin = myRole === 'owner' || myRole === 'admin'
  const isOwner = myRole === 'owner'
  const refresh = () => qc.invalidateQueries({ queryKey: ['users'] })

  async function removeMember(u: any) {
    if (!window.confirm(`Odebrać dostęp do firmy osobie ${u.name} (${u.email})? Konto zostanie wylogowane z tej firmy; jego wpisy w dzienniku pozostaną.`)) return
    try {
      await api(`/auth/users/${u.id}`, { method: 'DELETE' })
      notifyOk('Odebrano dostęp do firmy')
      setEdit(null)
      refresh()
    } catch (e) {
      notifyError(e)
    }
  }

  async function transferOwner(u: any) {
    if (!window.confirm(`Przekazać firmę osobie ${u.name}? Ta osoba zostanie właścicielem, a Ty administratorem. Tej operacji nie cofniesz sam – tylko nowy właściciel może przekazać firmę z powrotem.`)) return
    try {
      await api('/tenant/transfer-owner', { body: { user_id: u.id } })
      notifyOk('Firma przekazana. Jesteś teraz administratorem.')
      setEdit(null)
      refresh()
      qc.invalidateQueries({ queryKey: ['me'] })
    } catch (e) {
      notifyError(e)
    }
  }

  return (
    <Stack>
      <div className="table-scroll">
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Imię i nazwisko</Table.Th>
            <Table.Th>E-mail</Table.Th>
            <Table.Th>Rola</Table.Th>
            <Table.Th>Status</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {data.map((u: any) => (
            <Table.Tr key={u.id} className={isAdmin ? 'clickable' : ''} onClick={() => isAdmin && setEdit({ ...u, role: u.tenant_role === 'monter' ? 'monter' : u.role, password: '' })}>
              <Table.Td>
                {u.name} {u.id === me.data?.id && <Badge size="xs" variant="light">Ty</Badge>}
              </Table.Td>
              <Table.Td>{u.email}</Table.Td>
              <Table.Td>{TENANT_ROLE_LABEL[u.tenant_role] ?? u.tenant_role}</Table.Td>
              <Table.Td>{u.active ? <Badge color="teal">aktywny</Badge> : <Badge color="gray">nieaktywny</Badge>}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
      </div>
      <Text size="xs" c="dimmed">
        Pracownik widzi projekty, ilości, ceny sprzedaży i roboczogodziny – bez cen zakupu, kosztów, stawek, narzutów i marż (blokuje to serwer, nie tylko ekran).
      </Text>
      {isAdmin && (
        <Button w="fit-content" onClick={() => setEdit({ email: '', name: '', role: 'estimator', password: '', active: true })}>
          Dodaj użytkownika
        </Button>
      )}
      <Modal opened={!!edit} onClose={() => setEdit(null)} title={edit?.id ? 'Edycja użytkownika' : 'Nowy użytkownik'}>
        {edit && (
          <Stack>
            <TextInput label="E-mail" value={edit.email} disabled={!!edit.id} onChange={(e) => setEdit({ ...edit, email: e.currentTarget.value })} />
            <TextInput label="Imię i nazwisko" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.currentTarget.value })} />
            {edit.tenant_role === 'owner' ? (
              <TextInput label="Rola" value="Właściciel (zmiana tylko przez przekazanie firmy)" disabled />
            ) : (
              <Select label="Rola" data={ROLE_OPTIONS} value={edit.role} onChange={(v) => setEdit({ ...edit, role: v })} allowDeselect={false} />
            )}
            <Select
              label="Status"
              data={[
                { value: 'true', label: 'aktywny' },
                { value: 'false', label: 'nieaktywny' },
              ]}
              value={String(edit.active)}
              disabled={edit.tenant_role === 'owner'}
              onChange={(v) => setEdit({ ...edit, active: v === 'true' })}
              allowDeselect={false}
            />
            <PasswordInput label={edit.id ? 'Nowe hasło (opcjonalnie; użytkownik zmieni je przy logowaniu)' : 'Hasło startowe (min. 12 znaków; użytkownik zmieni je przy logowaniu)'} value={edit.password} onChange={(e) => setEdit({ ...edit, password: e.currentTarget.value })} />
            {edit.id && (
              <Text size="xs" c="dimmed">
                Zmiana roli lub dezaktywacja od razu wylogowuje tę osobę z firmy.
              </Text>
            )}
            <Button
              onClick={async () => {
                try {
                  const body = { email: edit.email, name: edit.name, role: edit.role, active: edit.active, password: edit.password || null }
                  if (edit.id) await api(`/auth/users/${edit.id}`, { method: 'PUT', body })
                  else await api('/auth/users', { body })
                  refresh()
                  setEdit(null)
                } catch (e) {
                  notifyError(e)
                }
              }}
            >
              Zapisz
            </Button>
            {edit.id && edit.tenant_role !== 'owner' && edit.id !== me.data?.id && (
              <Group justify="space-between">
                {isOwner && edit.active ? (
                  <Button variant="default" onClick={() => transferOwner(edit)}>
                    Przekaż firmę tej osobie
                  </Button>
                ) : (
                  <span />
                )}
                <Button color="red" variant="light" onClick={() => removeMember(edit)}>
                  Odbierz dostęp do firmy
                </Button>
              </Group>
            )}
          </Stack>
        )}
      </Modal>
    </Stack>
  )
}

/** Dane konta Werkora: imię i nazwisko (edycja), e-mail, firma i role w modułach – dla każdej osoby, także bez Wycen. */
function AccountInfo() {
  const qc = useQueryClient()
  const me = useMe()
  const platform = useQuery<any>({ queryKey: ['platform-me'], queryFn: () => api('/platform/me'), staleTime: 60_000 })
  const [name, setName] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  if (!me.data) return null
  const value = name ?? me.data.name
  const firm = me.data.tenants?.find((t: any) => t.id === me.data.tenant_id)?.name
  const modules: any[] = platform.data?.modules ?? []
  return (
    <Stack gap="xs">
      <Title order={5}>Dane konta</Title>
      <Group align="flex-end" wrap="nowrap">
        <TextInput label="Imię i nazwisko" value={value} onChange={(e) => setName(e.currentTarget.value)} style={{ flex: 1 }} />
        <Button
          variant="default"
          loading={saving}
          disabled={!value.trim() || value.trim() === me.data.name}
          onClick={async () => {
            setSaving(true)
            try {
              await api('/auth/me', { method: 'PATCH', body: { name: value } })
              notifyOk('Zapisano imię i nazwisko')
              setName(null)
              qc.invalidateQueries({ queryKey: ['me'] })
              qc.invalidateQueries({ queryKey: ['platform-me'] })
            } catch (e) {
              notifyError(e)
            } finally {
              setSaving(false)
            }
          }}
        >
          Zapisz
        </Button>
      </Group>
      <TextInput label="E-mail (login)" value={me.data.email} disabled />
      {firm && <TextInput label="Firma" value={firm} disabled />}
      {modules.length > 0 && (
        <div>
          <Text size="sm" fw={500} mb={4}>Moje moduły</Text>
          <Group gap={6}>
            {modules.map((m) => (
              <Badge key={m.code} variant="light" style={{ color: m.color }} component="a" href={m.path}>
                {m.name}: {roleLabel(m.role)}
              </Badge>
            ))}
          </Group>
          <Text size="xs" c="dimmed" mt={4}>Role nadaje właściciel lub administrator firmy.</Text>
        </div>
      )}
    </Stack>
  )
}

const MODULE_ROLE_NAMES: Record<string, string> = {
  owner: 'Właściciel', admin: 'Administrator', estimator: 'Kosztorysant', employee: 'Pracownik', monter: 'Monter',
  manager: 'Kierownik', accountant: 'Księgowość', designer: 'Projektant', viewer: 'Podgląd',
}
const roleLabel = (r?: string) => (r ? MODULE_ROLE_NAMES[r] ?? r : '')

export function Account() {
  const [f, setF] = useState({ old_password: '', new_password: '' })
  const qc = useQueryClient()
  const nav = useNavigate()
  const me = useMe()
  return (
    <Stack maw={420}>
      <AccountInfo />
      <Title order={5} mt="lg">
        Hasło
      </Title>
      <PasswordInput label="Obecne hasło" value={f.old_password} onChange={(e) => setF({ ...f, old_password: e.currentTarget.value })} />
      <PasswordInput label="Nowe hasło (min. 12 znaków, nie z listy popularnych haseł)" value={f.new_password} onChange={(e) => setF({ ...f, new_password: e.currentTarget.value })} />
      <Button
        w="fit-content"
        onClick={async () => {
          try {
            await api('/auth/change-password', { body: f }) // serwer ustawia tej przeglądarce nową sesję
            notifyOk('Zmieniono hasło. Inne sesje tego konta zostały wylogowane.')
            setF({ old_password: '', new_password: '' })
          } catch (e) {
            notifyError(e)
          }
        }}
      >
        Zmień hasło
      </Button>
      <Title order={5} mt="lg">
        Sesje
      </Title>
      <Text size="sm" c="dimmed">
        Kończy sesje tego konta na wszystkich urządzeniach i w każdej firmie (np. po zgubieniu telefonu lub laptopa). Trzeba będzie zalogować się ponownie.
      </Text>
      <Button
        w="fit-content"
        color="red"
        variant="light"
        onClick={async () => {
          if (!window.confirm('Wylogować to konto ze wszystkich urządzeń?')) return
          try {
            await api('/auth/logout-all', { method: 'POST' })
          } catch (e) {
            notifyError(e)
            return
          }
          clearSession()
          qc.clear()
          nav('/login')
        }}
      >
        Wyloguj wszędzie
      </Button>
      {me.data?.mfa_available !== false && <MfaPanel />}
      <ActiveSessions />
      <DeleteAccount />
    </Stack>
  )
}

function Backup() {
  const log = useQuery({ queryKey: ['audit'], queryFn: () => api('/admin/audit?limit=100') })
  return (
    <Stack>
      <Alert>
        Eksport JSON to wgląd w dane (projekty, wersje, materiały, ceny, zestawy, klientów, bez haseł i logo). To nie
        jest kopia zapasowa: nie da się z niego odtworzyć bazy. Kopia bazy SQLite powstaje automatycznie przy każdym
        uruchomieniu start.bat (katalog backend\backups). Ręcznie: python -m app.backup create, odtworzenie: python -m
        app.backup restore PLIK --yes (opis w README).
      </Alert>
      <Button w="fit-content" onClick={() => download('/admin/backup').catch(notifyError)}>
        Pobierz eksport danych (JSON)
      </Button>
      <Title order={5}>Dziennik operacji (ostatnie 100)</Title>
      <div className="table-scroll">
        <Table>
          <Table.Tbody>
            {(log.data || []).map((a: any, i: number) => (
              <Table.Tr key={i}>
                <Table.Td style={{ whiteSpace: 'nowrap' }}>{fmtDateTime(a.ts)}</Table.Td>
                <Table.Td>{a.user}</Table.Td>
                <Table.Td>
                  {a.action} · {a.entity} {a.entity_id ?? ''}
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </div>
    </Stack>
  )
}

const ENTITY_LABEL: Record<string, string> = {
  labor_trade: 'Stawka robocizny',
  difficulty_factor: 'Współczynnik trudności',
  company_settings: 'Ustawienia firmy',
}
const ACTION_LABEL: Record<string, string> = { create: 'dodanie', update: 'zmiana', delete: 'usunięcie' }
const FIELD_LABEL: Record<string, string> = {
  hourly_rate: 'stawka godzinowa', name: 'nazwa', market: 'rynek', currency: 'waluta', multiplier: 'mnożnik', kind: 'rodzaj',
  sort: 'kolejność', default_surcharges: 'narzuty domyślne', payment_terms: 'warunki płatności', warranty_terms: 'gwarancja',
  exclusions: 'wyłączenia', offer_footer: 'stopka oferty', offer_validity_days: 'ważność oferty (dni)', offer_retention_years: 'przechowywanie ofert po anonimizacji (lata)', crew_size: 'liczba osób w ekipie',
  hours_per_day: 'godziny pracy dziennie', address: 'adres', tax_id: 'NIP', email: 'e-mail', phone: 'telefon', website: 'strona www',
  bank_account: 'konto bankowe', offer_color: 'kolor oferty', signature_name: 'podpis', project_number_prefix: 'prefiks numeru', logo: 'logo',
}

function showValue(v: any): string {
  if (v === null || v === undefined) return '–'
  if (Array.isArray(v)) return v.map((x) => (x && typeof x === 'object' && 'code' in x ? `${x.code} ${x.pct}%${x.enabled === false ? ' (wył.)' : ''}` : showValue(x))).join(', ')
  if (typeof v === 'object') return Object.entries(v).map(([k, x]) => `${k}: ${showValue(x)}`).join('; ')
  const t = String(v)
  if (/^-?\d+(\.\d+)?$/.test(t)) return fmtNum(t, 4)
  return t.length > 120 ? t.slice(0, 117) + '…' : t
}

/** Historia zmian ustawień wpływających na wyceny (etap 5b, E5-07): kto, kiedy, z jakiej wartości na jaką. */
export function SettingsHistory() {
  const [entity, setEntity] = useState<string | null>(null)
  const h = useQuery({
    queryKey: ['settings-history', entity],
    queryFn: () => api(`/settings/history?limit=300${entity ? `&entity=${entity}` : ''}`),
  })
  return (
    <Stack>
      <Group justify="space-between" align="flex-end">
        <Text size="sm" c="dimmed">
          Zmiany stawek robocizny, współczynników trudności i ustawień firmy (narzuty domyślne, warunki, dane na ofercie). Historii nie można edytować ani usunąć.
          Zmiany sprzed aktualizacji 0.7.0 są tylko w dzienniku zdarzeń.
        </Text>
        <Select
          w={230}
          placeholder="Wszystkie ustawienia"
          clearable
          data={Object.entries(ENTITY_LABEL).map(([value, label]) => ({ value, label }))}
          value={entity}
          onChange={setEntity}
        />
      </Group>
      <div className="table-scroll">
        <Table fz="sm" data-testid="settings-history">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Kiedy</Table.Th>
              <Table.Th>Kto</Table.Th>
              <Table.Th>Co</Table.Th>
              <Table.Th>Pole</Table.Th>
              <Table.Th>Było</Table.Th>
              <Table.Th>Jest</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {(h.data || []).map((r: any) => (
              <Table.Tr key={r.id}>
                <Table.Td>{fmtDateTime(r.changed_at)}</Table.Td>
                <Table.Td>{r.user || <Text span c="dimmed" size="sm">system</Text>}</Table.Td>
                <Table.Td>
                  {ENTITY_LABEL[r.entity] || r.entity}: {r.label} <Badge size="xs" variant="light">{ACTION_LABEL[r.action] || r.action}</Badge>
                </Table.Td>
                <Table.Td>{r.field ? FIELD_LABEL[r.field] || r.field : '–'}</Table.Td>
                <Table.Td>{showValue(r.old_value)}</Table.Td>
                <Table.Td>{showValue(r.new_value)}</Table.Td>
              </Table.Tr>
            ))}
            {h.data && h.data.length === 0 && (
              <Table.Tr>
                <Table.Td colSpan={6}>
                  <Text size="sm" c="dimmed">Brak zapisanych zmian.</Text>
                </Table.Td>
              </Table.Tr>
            )}
          </Table.Tbody>
        </Table>
      </div>
    </Stack>
  )
}

/** Sekcja wspólnych ustawień Werkora. Grupy w menu: Firma, Moduły, Konto. */
export type SettingsSection = { id: string; label: string; group?: string; render: () => React.ReactNode }

/**
 * Jedna strona ustawień dla wszystkich modułów (zębatka w prawym górnym rogu Czasu pracy, Wycen i Projektowania).
 * Sekcje zależą od roli i modułów firmy: bez modułu Wyceny nie ma sekcji opartych o jego dane.
 */
export function useSettingsSections(modules: { code: string; role?: string }[] | undefined): SettingsSection[] {
  const isAdmin = useIsAdmin()
  const costs = useCanSeeCosts()
  const me = useMe()
  const isOwner = me.data?.tenant_role === 'owner'
  const has = (c: string) => !!modules?.some((m) => m.code === c)
  const est = has('ESTIMATE')
  const timeRole = modules?.find((m) => m.code === 'TIME')?.role
  const out: SettingsSection[] = []
  // właściciel i administrator: osoby i role we wszystkich modułach na jednej stronie (także firma bez Wycen);
  // kosztorysant widzi listę osób tylko do odczytu
  if (isAdmin) out.push({ id: 'uzytkownicy', group: 'Firma', label: 'Użytkownicy i dostęp', render: () => <ModuleAccess /> })
  else if (est && costs) out.push({ id: 'uzytkownicy', group: 'Firma', label: 'Użytkownicy', render: () => <Users /> })
  if (est && isAdmin) out.push({ id: 'kopie', group: 'Firma', label: 'Kopie zapasowe i dziennik', render: () => <Backup /> })
  if (isOwner)
    out.push({
      id: 'bezpieczenstwo', group: 'Firma', label: 'Bezpieczeństwo i dane firmy',
      render: () => (
        <Stack>
          {me.data?.mfa_available !== false && <TenantSecurity />}
          <TenantDataPanel tenantName={me.data?.tenants?.find((t: any) => t.id === me.data?.tenant_id)?.name ?? ''} />
        </Stack>
      ),
    })
  if (est && me.data?.tenant_role !== 'monter')  // monter nie ma ustawień firmy ani historii zmian
    out.push({
      id: 'wyceny', group: 'Moduły', label: 'Wyceny',
      render: () => (
        <Stack>
          <Company isAdmin={isAdmin} />
          {costs && (
            <>
              <Title order={4} mt="lg">Historia zmian</Title>
              <SettingsHistory />
            </>
          )}
        </Stack>
      ),
    })
  if (timeRole === 'owner' || timeRole === 'admin') out.push({ id: 'czas', group: 'Moduły', label: 'Czas pracy', render: () => <TimeSettings /> })
  if (has('PROJECTS')) out.push({ id: 'projektowanie', group: 'Moduły', label: 'Projektowanie', render: () => <PlanSettings /> })
  out.push({ id: 'konto', group: 'Konto', label: 'Moje konto', render: () => <Account /> })
  return out
}

/** Treść wspólnych ustawień: tytuł sekcji i jej zawartość (menu sekcji rysuje SettingsShell w App.tsx). */
export default function Settings({ section }: { section: SettingsSection }) {
  return (
    <Stack>
      <Title order={2}>{section.label}</Title>
      <Card withBorder>{section.render()}</Card>
    </Stack>
  )
}
