// Werkora: „Użytkownicy i dostęp” – jedna strona dla właściciela i administratora firmy.
// Dodanie osoby (konto + hasło startowe + role we wszystkich modułach naraz) i zmiana ról w tabeli:
// rola w Wycenach (w tym Monter, D-W6) przez /api/auth/users, role w Czasie pracy i Projektowaniu przez
// /api/platform/members/{id}/modules. Działa także w firmie bez modułu Wyceny.
import { Alert, Badge, Button, Chip, Code, CopyButton, Group, Modal, Paper, PasswordInput, Radio, Select, SimpleGrid, Stack, Table, Text, TextInput } from '@mantine/core'
import { useMediaQuery } from '@mantine/hooks'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useMe } from '../App'
import { api, fmtDateTime, notifyError, notifyOk } from '../api'

type Member = {
  user_id: number
  name: string
  email: string
  tenant_role: string
  active: boolean
  pending?: boolean
  last_seen_at?: string | null
  modules: Record<string, string>
}
type Members = { modules: string[]; module_roles: Record<string, string[]>; members: Member[] }

export const MODULE_NAME: Record<string, string> = { TIME: 'Czas pracy', ESTIMATE: 'Wyceny', PROJECTS: 'Projektowanie' }
export const MODULE_ROLE_LABEL: Record<string, string> = {
  admin: 'Administrator',
  manager: 'Kierownik',
  employee: 'Pracownik',
  monter: 'Monter',
  accountant: 'Księgowość',
  designer: 'Projektant',
  viewer: 'Podgląd',
  owner: 'Właściciel',
  estimator: 'Kosztorysant',
}
const ROLE_HINT: Record<string, string> = {
  'TIME:employee': 'własna karta czasu i urlopy',
  'TIME:manager': 'zatwierdza karty swojego zespołu',
  'TIME:accountant': 'rozliczenia i koszty pracy',
  'TIME:admin': 'cały moduł Czas pracy',
  'PROJECTS:designer': 'tworzy i zapisuje plany',
  'PROJECTS:viewer': 'tylko ogląda plany',
}

// Rola w firmie / Wycenach w API /api/auth/users (tenant_role → wartość wysyłana)
const API_ROLE: Record<string, string> = { admin: 'admin', estimator: 'estimator', employee: 'viewer', monter: 'monter', member: 'none' }
function estimateOptions(hasEstimate: boolean) {
  return hasEstimate
    ? [
        { value: 'admin', label: 'Administrator firmy (wszystkie moduły)' },
        { value: 'estimator', label: 'Kosztorysant (edycja, koszty)' },
        { value: 'viewer', label: 'Pracownik (podgląd bez kosztów)' },
        { value: 'monter', label: 'Monter (tylko raport z budowy)' },
        { value: 'none', label: 'Brak dostępu' },
      ]
    : [
        { value: 'admin', label: 'Administrator firmy (wszystkie moduły)' },
        { value: 'none', label: 'Zwykły użytkownik' },
      ]
}

type Preset = { id: string; label: string; role: string; modules: Record<string, string | null> }
const PRESETS: Preset[] = [
  { id: 'monter', label: 'Monter na budowie', role: 'monter', modules: { TIME: 'employee', PROJECTS: null } },
  { id: 'biuro', label: 'Biuro / kosztorysant', role: 'estimator', modules: { TIME: 'employee', PROJECTS: 'designer' } },
  { id: 'kierownik', label: 'Kierownik robót', role: 'viewer', modules: { TIME: 'manager', PROJECTS: 'viewer' } },
  { id: 'ksiegowosc', label: 'Księgowość', role: 'none', modules: { TIME: 'accountant', PROJECTS: null } },
  { id: 'admin', label: 'Administrator', role: 'admin', modules: {} },
]

/** Hasło startowe jak z serwera (python -m app.seed): 4 grupy po 4 znaki bez mylących liter i cyfr. */
export function startPassword(): string {
  const alphabet = 'abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789'
  for (;;) {
    const bytes = new Uint32Array(16)
    crypto.getRandomValues(bytes)
    const chars = Array.from(bytes, (b) => alphabet[b % alphabet.length])
    const pw = [0, 4, 8, 12].map((i) => chars.slice(i, i + 4).join('')).join('-')
    if (/\d/.test(pw) && /[a-z]/i.test(pw)) return pw
  }
}

type Draft = { name: string; email: string; role: string; modules: Record<string, string | null>; ownPassword: boolean; password: string; preset: string }

function presetDraft(p: Preset, base: Partial<Draft> = {}): Draft {
  return { name: '', email: '', ownPassword: false, password: '', ...base, role: p.role, modules: { ...p.modules }, preset: p.id }
}

function Credentials({ shown, onClose }: { shown: { name: string; email: string; password: string }; onClose: () => void }) {
  const text = `Werkora – ${window.location.origin}\nE-mail: ${shown.email}\nHasło startowe: ${shown.password}`
  return (
    <Modal opened onClose={onClose} title="Dane do pierwszego logowania">
      <Stack>
        <Text size="sm">
          Przekaż je osobie <b>{shown.name}</b> (SMS, osobiście). Hasło jest pokazywane tylko raz – przy pierwszym
          logowaniu trzeba ustawić własne.
        </Text>
        <Code block fz="md">
          {text}
        </Code>
        <Group justify="space-between">
          <CopyButton value={text}>
            {({ copied, copy }) => (
              <Button variant="light" onClick={copy}>
                {copied ? 'Skopiowano' : 'Kopiuj'}
              </Button>
            )}
          </CopyButton>
          <Button onClick={onClose}>Gotowe</Button>
        </Group>
      </Stack>
    </Modal>
  )
}

export default function ModuleAccess() {
  const qc = useQueryClient()
  const me = useMe()
  const [params, setParams] = useSearchParams()
  const { data } = useQuery<Members>({ queryKey: ['platform-members'], queryFn: () => api('/platform/members') })
  const [adding, setAdding] = useState<Draft | null>(null)
  const [saving, setSaving] = useState(false)
  const [edit, setEdit] = useState<(Member & { password: string }) | null>(null)
  const [shown, setShown] = useState<{ name: string; email: string; password: string } | null>(null)
  const isOwner = me.data?.tenant_role === 'owner'
  const mobile = useMediaQuery('(max-width: 48em)')

  // Czas pracy → kartoteka pracownika → „Utwórz konto Werkora” otwiera tu formularz z imieniem i e-mailem
  useEffect(() => {
    if (params.get('dodaj') !== '1' || !data) return
    const p = PRESETS.find((x) => x.id === (params.get('profil') ?? 'monter')) ?? PRESETS[0]!
    setAdding(presetDraft(p, { name: params.get('imie') ?? '', email: params.get('email') ?? '' }))
    setParams({}, { replace: true })
  }, [params, data, setParams])

  if (!data) return null
  const hasEstimate = data.modules.includes('ESTIMATE')
  const others = data.modules.filter((m) => m in data.module_roles)
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ['platform-members'] })
    qc.invalidateQueries({ queryKey: ['platform-me'] })
    qc.invalidateQueries({ queryKey: ['users'] })
  }

  async function setRole(u: Member, module: string, role: string | null) {
    try {
      await api(`/platform/members/${u.user_id}/modules`, { method: 'PUT', body: { module, role } })
      notifyOk(role ? `${u.name}: ${MODULE_NAME[module]} – ${MODULE_ROLE_LABEL[role] ?? role}` : `${u.name}: odebrano dostęp do modułu ${MODULE_NAME[module]}`)
      refresh()
    } catch (e) {
      notifyError(e)
    }
  }

  async function setFirmRole(u: Member, role: string) {
    try {
      await api(`/auth/users/${u.user_id}`, { method: 'PUT', body: { email: u.email, name: u.name, role, active: u.active, password: null } })
      const label = estimateOptions(hasEstimate).find((o) => o.value === role)?.label ?? role
      notifyOk(`${u.name}: ${hasEstimate ? 'Wyceny' : 'rola'} – ${label}`)
      refresh()
    } catch (e) {
      notifyError(e)
    }
  }

  async function create() {
    if (!adding || saving) return
    setSaving(true)
    try {
      const modules = Object.fromEntries(others.map((m) => [m, adding.modules[m] ?? null]))
      const r = await api<{ initial_password: string | null; name: string; email: string }>('/platform/members', {
        body: { name: adding.name, email: adding.email, role: adding.role, modules, password: adding.ownPassword ? adding.password : null },
      })
      setAdding(null)
      refresh()
      notifyOk(`Dodano: ${r.name}`)
      setShown({ name: r.name, email: r.email, password: r.initial_password ?? adding.password })
    } catch (e) {
      notifyError(e)
    } finally {
      setSaving(false)
    }
  }

  async function saveEdit(newPassword: boolean) {
    if (!edit) return
    const password = newPassword ? startPassword() : null
    try {
      await api(`/auth/users/${edit.user_id}`, {
        method: 'PUT',
        body: { email: edit.email, name: edit.name, role: edit.tenant_role === 'owner' ? 'admin' : API_ROLE[edit.tenant_role] ?? 'none', active: edit.active, password },
      })
      refresh()
      setEdit(null)
      if (password) setShown({ name: edit.name, email: edit.email, password })
      else notifyOk('Zapisano')
    } catch (e) {
      notifyError(e)
    }
  }

  async function removeMember(u: Member) {
    if (!window.confirm(`Odebrać dostęp do firmy osobie ${u.name} (${u.email})? Zostanie wylogowana ze wszystkich modułów; jej wpisy w dzienniku i kartach czasu pozostaną.`)) return
    try {
      await api(`/auth/users/${u.user_id}`, { method: 'DELETE' })
      notifyOk('Odebrano dostęp do firmy')
      setEdit(null)
      refresh()
    } catch (e) {
      notifyError(e)
    }
  }

  async function transferOwner(u: Member) {
    if (!window.confirm(`Przekazać firmę osobie ${u.name}? Ta osoba zostanie właścicielem, a Ty administratorem. Tej operacji nie cofniesz sam.`)) return
    try {
      await api('/tenant/transfer-owner', { body: { user_id: u.user_id } })
      notifyOk('Firma przekazana. Jesteś teraz administratorem.')
      setEdit(null)
      refresh()
      qc.invalidateQueries({ queryKey: ['me'] })
    } catch (e) {
      notifyError(e)
    }
  }

  const firmColumn = hasEstimate ? 'Wyceny' : 'Rola w firmie'
  const moduleSelect = (m: string, value: string | null, onChange: (v: string | null) => void, label: string, disabled = false, size = 'xs') => (
    <Select
      size={size}
      aria-label={label}
      data={[{ value: '', label: 'Brak dostępu' }, ...data.module_roles[m]!.map((r) => ({ value: r, label: MODULE_ROLE_LABEL[r] ?? r }))]}
      value={value ?? ''}
      onChange={(v) => onChange(v || null)}
      allowDeselect={false}
      disabled={disabled}
      miw={130}
    />
  )

  const firmCell = (u: Member, self: boolean) =>
u.tenant_role === 'owner' || self ? (
                      <Badge variant="light">{u.tenant_role === 'owner' ? 'Właściciel' : MODULE_ROLE_LABEL[u.tenant_role] ?? u.tenant_role}</Badge>
                    ) : (
                      <Select
                        size="xs"
                        aria-label={`${firmColumn} – ${u.name}`}
                        data={estimateOptions(hasEstimate)}
                        value={API_ROLE[u.tenant_role] ?? 'none'}
                        onChange={(v) => v && v !== API_ROLE[u.tenant_role] && setFirmRole(u, v)}
                        allowDeselect={false}
                        disabled={!u.active}
                        miw={170}
                      />
                    )

  const statusCell = (u: Member) =>
    !u.active ? (
      <Badge color="gray">nieaktywny</Badge>
    ) : u.pending ? (
      <Badge color="yellow" variant="light" title="Nie zalogował(a) się jeszcze – hasło startowe">czeka na 1. logowanie</Badge>
    ) : (
      <Text size="xs" c="dimmed">{u.last_seen_at ? `aktywny ${fmtDateTime(u.last_seen_at)}` : 'aktywny'}</Text>
    )

  // telefon: karta na osobę, role jedna pod drugą (tabela z 5 kolumnami nie mieści się na ekranie)
  const cards = (
    <Stack gap="sm">
      {data.members.map((u) => {
        const full = u.tenant_role === 'owner' || u.tenant_role === 'admin'
        const self = u.user_id === me.data?.id
        return (
          <Paper key={u.user_id} withBorder p="sm" opacity={u.active ? 1 : 0.6}>
            <Group justify="space-between" wrap="nowrap" align="flex-start">
              <div style={{ minWidth: 0 }}>
                <Text size="sm" fw={500}>
                  {u.name} {self && <Badge size="xs" variant="light">Ty</Badge>}
                </Text>
                <Text size="xs" c="dimmed" truncate>{u.email}</Text>
              </div>
              {!self && (
                <Button size="compact-xs" variant="subtle" onClick={() => setEdit({ ...u, password: '' })} aria-label={`Edytuj: ${u.name}`}>
                  Edytuj
                </Button>
              )}
            </Group>
            <Stack gap={6} mt="xs">
              <div>
                <Text size="xs" c="dimmed">{firmColumn}</Text>
                {firmCell(u, self)}
              </div>
              {others.map((m) => (
                <div key={m}>
                  <Text size="xs" c="dimmed">{MODULE_NAME[m]}</Text>
                  {full ? <Text size="sm" c="dimmed">pełny dostęp</Text> : moduleSelect(m, u.modules[m] ?? null, (v) => setRole(u, m, v), `${MODULE_NAME[m]} – ${u.name}`, !u.active)}
                </div>
              ))}
              <div>{statusCell(u)}</div>
            </Stack>
          </Paper>
        )
      })}
    </Stack>
  )

  return (
    <Stack>
      <Group justify="space-between" align="flex-start">
        <Text size="sm" c="dimmed" maw={620}>
          Każda osoba ma jedno konto Werkora (e-mail i hasło) i osobną rolę w każdym module. Właściciel i administrator
          firmy mają pełny dostęp do wszystkiego.
        </Text>
        <Button onClick={() => setAdding(presetDraft(PRESETS[0]!))}>Dodaj osobę</Button>
      </Group>
      {mobile ? cards : <div className="table-scroll">
        <Table verticalSpacing="xs">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Osoba</Table.Th>
              <Table.Th>{firmColumn}</Table.Th>
              {others.map((m) => (
                <Table.Th key={m}>{MODULE_NAME[m] ?? m}</Table.Th>
              ))}
              <Table.Th>Status</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {data.members.map((u) => {
              const full = u.tenant_role === 'owner' || u.tenant_role === 'admin'
              const self = u.user_id === me.data?.id
              return (
                <Table.Tr key={u.user_id} opacity={u.active ? 1 : 0.6}>
                  <Table.Td>
                    <Text size="sm" fw={500}>
                      {u.name} {self && <Badge size="xs" variant="light">Ty</Badge>}
                    </Text>
                    <Text size="xs" c="dimmed">{u.email}</Text>
                  </Table.Td>
                  <Table.Td>
                    {firmCell(u, self)}
                  </Table.Td>
                  {others.map((m) => (
                    <Table.Td key={m}>
                      {full ? (
                        <Text size="sm" c="dimmed">pełny dostęp</Text>
                      ) : (
                        moduleSelect(m, u.modules[m] ?? null, (v) => setRole(u, m, v), `${MODULE_NAME[m]} – ${u.name}`, !u.active)
                      )}
                    </Table.Td>
                  ))}
                  <Table.Td>{statusCell(u)}</Table.Td>
                  <Table.Td>
                    {!self && (
                      <Button size="compact-xs" variant="subtle" onClick={() => setEdit({ ...u, password: '' })} aria-label={`Edytuj: ${u.name}`}>
                        Edytuj
                      </Button>
                    )}
                  </Table.Td>
                </Table.Tr>
              )
            })}
          </Table.Tbody>
        </Table>
      </div>}
      <Text size="xs" c="dimmed">
        Zmiana roli działa od razu, a zmiana roli w {hasEstimate ? 'Wycenach' : 'firmie'} wylogowuje tę osobę. Monter widzi w Wycenach tylko
        formularz raportu z budowy (bez ofert, kwot i klientów). Pracownik w Czasie pracy pojawia się w kartotece po pierwszym
        wejściu – konto łączy się z kartoteką o tym samym adresie e-mail.
      </Text>

      <Modal opened={!!adding} onClose={() => setAdding(null)} title="Nowa osoba" size="lg" fullScreen={!!mobile}>
        {adding && (
          <form
            onSubmit={(e) => {
              e.preventDefault()
              create()
            }}
          >
            <Stack>
              <SimpleGrid cols={{ base: 1, sm: 2 }}>
                <TextInput label="Imię i nazwisko" required data-autofocus value={adding.name} onChange={(e) => setAdding({ ...adding, name: e.currentTarget.value })} />
                <TextInput label="E-mail (login)" type="email" required value={adding.email} onChange={(e) => setAdding({ ...adding, email: e.currentTarget.value })} />
              </SimpleGrid>
              <div>
                <Text size="sm" fw={500} mb={6}>Kim jest ta osoba?</Text>
                <Chip.Group
                  multiple={false}
                  value={adding.preset}
                  onChange={(v) => {
                    const p = PRESETS.find((x) => x.id === v)
                    if (p) setAdding(presetDraft(p, adding))
                  }}
                >
                  <Group gap={6}>
                    {PRESETS.filter((p) => hasEstimate || p.role === 'admin' || p.role === 'none' || p.id === 'monter').map((p) => (
                      <Chip key={p.id} value={p.id} size="sm">
                        {p.label}
                      </Chip>
                    ))}
                    {adding.preset === 'wlasne' && <Chip value="wlasne" size="sm">Własne ustawienia</Chip>}
                  </Group>
                </Chip.Group>
              </div>
              <SimpleGrid cols={{ base: 1, sm: 1 + others.length }}>
                <Select
                  label={firmColumn}
                  data={estimateOptions(hasEstimate)}
                  value={hasEstimate ? adding.role : adding.role === 'admin' ? 'admin' : 'none'}
                  onChange={(v) => v && setAdding({ ...adding, role: v, preset: 'wlasne' })}
                  allowDeselect={false}
                />
                {others.map((m) =>
                  adding.role === 'admin' ? (
                    <TextInput key={m} label={MODULE_NAME[m]} value="pełny dostęp" disabled />
                  ) : (
                    <div key={m}>
                      <Text size="sm" fw={500} mb={2}>{MODULE_NAME[m]}</Text>
                      {moduleSelect(m, adding.modules[m] ?? null, (v) => setAdding({ ...adding, modules: { ...adding.modules, [m]: v }, preset: 'wlasne' }), `Nowa osoba – ${MODULE_NAME[m]}`, false, 'sm')}
                      {adding.modules[m] && (
                        <Text size="xs" c="dimmed" mt={2}>{ROLE_HINT[`${m}:${adding.modules[m]}`]}</Text>
                      )}
                    </div>
                  ),
                )}
              </SimpleGrid>
              <Radio.Group
                label="Hasło"
                value={adding.ownPassword ? 'own' : 'gen'}
                onChange={(v) => setAdding({ ...adding, ownPassword: v === 'own' })}
              >
                <Stack gap={6} mt={4}>
                  <Radio value="gen" label="Wygeneruj hasło startowe (pokażę je po zapisaniu)" />
                  <Radio value="own" label="Wpiszę własne hasło startowe" />
                </Stack>
              </Radio.Group>
              {adding.ownPassword && (
                <PasswordInput
                  label="Hasło startowe (min. 12 znaków)"
                  required
                  value={adding.password}
                  onChange={(e) => setAdding({ ...adding, password: e.currentTarget.value })}
                />
              )}
              <Text size="xs" c="dimmed">Przy pierwszym logowaniu osoba ustawi własne hasło.</Text>
              <Group justify="flex-end">
                <Button variant="default" onClick={() => setAdding(null)}>Anuluj</Button>
                <Button type="submit" loading={saving}>Dodaj osobę</Button>
              </Group>
            </Stack>
          </form>
        )}
      </Modal>

      <Modal opened={!!edit} onClose={() => setEdit(null)} title={edit ? `Edycja: ${edit.name}` : ''}>
        {edit && (
          <Stack>
            <TextInput label="E-mail" value={edit.email} disabled />
            <TextInput label="Imię i nazwisko" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.currentTarget.value })} />
            <Select
              label="Status"
              data={[
                { value: 'true', label: 'aktywny' },
                { value: 'false', label: 'nieaktywny (nie może się zalogować)' },
              ]}
              value={String(edit.active)}
              disabled={edit.tenant_role === 'owner'}
              onChange={(v) => setEdit({ ...edit, active: v === 'true' })}
              allowDeselect={false}
            />
            <Group justify="space-between">
              {edit.tenant_role !== 'owner' ? (
                <Button variant="default" onClick={() => saveEdit(true)}>
                  Nowe hasło startowe
                </Button>
              ) : (
                <span />
              )}
              <Button onClick={() => saveEdit(false)}>Zapisz</Button>
            </Group>
            {edit.tenant_role !== 'owner' && (
              <Alert variant="light" color="gray" p="xs">
                <Group justify="space-between">
                  {isOwner && edit.active ? (
                    <Button size="xs" variant="subtle" onClick={() => transferOwner(edit)}>
                      Przekaż firmę tej osobie
                    </Button>
                  ) : (
                    <span />
                  )}
                  <Button size="xs" color="red" variant="light" onClick={() => removeMember(edit)}>
                    Odbierz dostęp do firmy
                  </Button>
                </Group>
              </Alert>
            )}
          </Stack>
        )}
      </Modal>
      {shown && <Credentials shown={shown} onClose={() => setShown(null)} />}
    </Stack>
  )
}
