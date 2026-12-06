import {
  ActionIcon,
  AppShell,
  Burger,
  Group,
  NavLink,
  Select,
  Text,
  Tooltip,
  useComputedColorScheme,
  useMantineColorScheme,
} from '@mantine/core'
import { useDisclosure } from '@mantine/hooks'
import {
  IconBolt,
  IconBox,
  IconBuildingWarehouse,
  IconClock,
  IconFileInvoice,
  IconLayoutDashboard,
  IconLogout,
  IconMoon,
  IconSettings,
  IconStack2,
  IconSun,
  IconTemplate,
  IconUsers,
} from '@tabler/icons-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { api, isLoggedIn, logout, notifyError } from './api'
import ForcePasswordChange from './components/ForcePasswordChange'
import { ForceMfaSetup } from './components/Mfa'
import { NoTenant } from './components/TenantData'
import Assemblies from './pages/Assemblies'
import Clients from './pages/Clients'
import Dashboard from './pages/Dashboard'
import Labor from './pages/Labor'
import Login from './pages/Login'
import Materials from './pages/Materials'
import ProjectEditor from './pages/ProjectEditor'
import Projects from './pages/Projects'
import Settings from './pages/Settings'
import Suppliers from './pages/Suppliers'
import Templates from './pages/Templates'

const NAV: { to: string; label: string; icon: typeof IconBox; costsOnly?: boolean; costsLabel?: string }[] = [
  { to: '/', label: 'Panel główny', icon: IconLayoutDashboard },
  { to: '/projekty', label: 'Projekty i wyceny', icon: IconFileInvoice },
  { to: '/materialy', label: 'Materiały', icon: IconBox },
  { to: '/zestawy', label: 'Zestawy montażowe', icon: IconStack2 },
  { to: '/robocizna', label: 'Robocizna i stawki', icon: IconClock, costsLabel: 'Robocizna (normy czasu)' },
  { to: '/dostawcy', label: 'Dostawcy', icon: IconBuildingWarehouse, costsOnly: true },
  { to: '/klienci', label: 'Klienci', icon: IconUsers },
  { to: '/szablony', label: 'Szablony projektów', icon: IconTemplate },
  { to: '/ustawienia', label: 'Ustawienia', icon: IconSettings },
]

export function useMe() {
  return useQuery({ queryKey: ['me'], queryFn: () => api('/auth/me'), enabled: isLoggedIn(), staleTime: 60_000 })
}

type TenantRef = { id: string; name: string; role: string }

/** Wybór aktywnej firmy (etap 3) – widoczny tylko, gdy konto należy do więcej niż jednej firmy. */
export function TenantSwitcher({ me }: { me: { tenant_id: string | null; tenants?: TenantRef[] } }) {
  const qc = useQueryClient()
  const nav = useNavigate()
  const tenants = me.tenants ?? []
  if (tenants.length < 2) return null
  return (
    <Select
      aria-label="Firma"
      size="xs"
      w={220}
      allowDeselect={false}
      data={tenants.map((t) => ({ value: t.id, label: t.name }))}
      value={me.tenant_id}
      onChange={async (id) => {
        if (!id || id === me.tenant_id) return
        try {
          await api('/session/tenant', { method: 'POST', body: { tenant_id: id } }) // firma zmieniana w sesji na serwerze
          qc.clear() // dane poprzedniej firmy nie mogą zostać w pamięci podręcznej
          nav('/')
        } catch (e) {
          notifyError(e)
        }
      }}
    />
  )
}

export function useCanEdit() {
  const me = useMe()
  return me.data ? me.data.role !== 'viewer' : false
}

/** Rola w aktywnej firmie: owner / admin / estimator / employee. */
export function useTenantRole(): string | null {
  const me = useMe()
  return me.data?.tenant_role ?? null
}

/** Czy interfejs pokazuje koszty, ceny zakupu, stawki, narzuty i marże. Employee ich nie dostaje z API
 *  (allowlista na serwerze) – tu tylko nie rysujemy pustych kolumn i nie pytamy o zablokowane trasy. */
export function useCanSeeCosts() {
  const role = useTenantRole()
  return role !== null && role !== 'employee'
}

export function useIsAdmin() {
  const role = useTenantRole()
  return role === 'owner' || role === 'admin'
}

function Shell() {
  const [opened, { toggle, close }] = useDisclosure()
  const nav = useNavigate()
  const loc = useLocation()
  const me = useMe()
  const qc = useQueryClient()
  const { setColorScheme } = useMantineColorScheme()
  const scheme = useComputedColorScheme('light')
  const costs = useCanSeeCosts()

  if (me.data?.must_change_password) return <ForcePasswordChange email={me.data.email} />
  if (me.data?.mfa_setup_required) return <ForceMfaSetup />
  if (me.data && !me.data.tenant_id) return <NoTenant />

  return (
    <AppShell header={{ height: 56 }} navbar={{ width: 240, breakpoint: 'sm', collapsed: { mobile: !opened } }} padding="md">
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between">
          <Group gap="xs">
            <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" aria-label="Menu" />
            <IconBolt size={22} color="var(--mantine-color-yellow-6)" />
            <Text fw={700}>Wyceny Elektryczne</Text>
          </Group>
          <Group gap="xs">
            {me.data && <TenantSwitcher me={me.data} />}
            <Text size="sm" c="dimmed" className="hide-mobile">
              {me.data?.name}
            </Text>
            <Tooltip label={scheme === 'dark' ? 'Motyw jasny' : 'Motyw ciemny'}>
              <ActionIcon variant="default" onClick={() => setColorScheme(scheme === 'dark' ? 'light' : 'dark')} aria-label="Motyw">
                {scheme === 'dark' ? <IconSun size={18} /> : <IconMoon size={18} />}
              </ActionIcon>
            </Tooltip>
            <Tooltip label="Wyloguj">
              <ActionIcon
                variant="default"
                aria-label="Wyloguj"
                onClick={async () => {
                  await logout()
                  qc.clear()
                  nav('/login')
                }}
              >
                <IconLogout size={18} />
              </ActionIcon>
            </Tooltip>
          </Group>
        </Group>
      </AppShell.Header>
      <AppShell.Navbar p="xs">
        {NAV.filter((n) => costs || !n.costsOnly).map((n) => (
          <NavLink
            key={n.to}
            label={!costs && n.costsLabel ? n.costsLabel : n.label}
            leftSection={<n.icon size={18} />}
            active={n.to === '/' ? loc.pathname === '/' : loc.pathname.startsWith(n.to)}
            onClick={() => {
              nav(n.to)
              close()
            }}
          />
        ))}
      </AppShell.Navbar>
      <AppShell.Main>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/projekty" element={<Projects />} />
          <Route path="/projekty/:id" element={<ProjectEditor />} />
          <Route path="/materialy" element={<Materials />} />
          <Route path="/zestawy" element={<Assemblies />} />
          <Route path="/robocizna" element={<Labor />} />
          <Route path="/dostawcy" element={me.data && !costs ? <Navigate to="/" /> : <Suppliers />} />
          <Route path="/klienci" element={<Clients />} />
          <Route path="/szablony" element={<Templates />} />
          <Route path="/ustawienia" element={<Settings />} />
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
      </AppShell.Main>
    </AppShell>
  )
}

function RequireAuth() {
  // sprawdzane przy każdym renderze trasy, nie raz przy starcie aplikacji
  return isLoggedIn() ? <Shell /> : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/*" element={<RequireAuth />} />
    </Routes>
  )
}
