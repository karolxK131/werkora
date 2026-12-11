import {
  ActionIcon,
  AppShell,
  Paper,
  Burger,
  Divider,
  Group,
  NavLink,
  ScrollArea,
  Select,
  Stack,
  Text,
  ThemeIcon,
  Tooltip,
  UnstyledButton,
  useComputedColorScheme,
  useMantineColorScheme,
} from '@mantine/core'
import { useState } from 'react'
import { useDisclosure, useLocalStorage, useMediaQuery } from '@mantine/hooks'
import {
  IconBolt,
  IconBooks,
  IconBox,
  IconBuildingWarehouse,
  IconClock,
  IconFileInvoice,
  IconFileTypePdf,
  IconLayoutDashboard,
  IconLayoutSidebarLeftCollapse,
  IconLayoutSidebarLeftExpand,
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
import Offers from './pages/Offers'
import ProjectEditor from './pages/ProjectEditor'
import Projects from './pages/Projects'
import Settings, { Account } from './pages/Settings'
import Suppliers from './pages/Suppliers'
import Templates from './pages/Templates'
import { ModuleSwitcher, type WerkoraModule } from './werkora/ModuleSwitcher'

const MAIN_NAV: NavItem[] = [
  { to: '/', label: 'Panel główny', icon: IconLayoutDashboard },
  { to: '/projekty', label: 'Projekty', icon: IconFileInvoice },
  { to: '/oferty', label: 'Oferty', icon: IconFileTypePdf },
  { to: '/klienci', label: 'Klienci', icon: IconUsers },
]

/** Biblioteka: dane, z których buduje się wyceny. */
const LIBRARY: NavItem[] = [
  { to: '/materialy', label: 'Materiały', icon: IconBox },
  { to: '/zestawy', label: 'Zestawy montażowe', icon: IconStack2 },
  { to: '/robocizna', label: 'Robocizna i stawki', icon: IconClock, costsLabel: 'Robocizna (normy czasu)' },
  { to: '/dostawcy', label: 'Dostawcy', icon: IconBuildingWarehouse, costsOnly: true },
  { to: '/szablony', label: 'Szablony projektów', icon: IconTemplate },
]

const SETTINGS_NAV: NavItem = { to: '/ustawienia', label: 'Ustawienia', icon: IconSettings }

/** Werkora: konto, firma i moduły do przełącznika u góry ekranu (GET /api/platform/me). */
export function usePlatform(enabled = true) {
  return useQuery<{ modules: WerkoraModule[] }>({
    queryKey: ['platform-me'],
    queryFn: () => api('/platform/me'),
    enabled: enabled && isLoggedIn(),
    staleTime: 60_000,
  })
}

/** Konto bez dostępu do Wycen (rola „bez Wycen” albo firma bez modułu) – odsyła do modułów, które ma. */
function NoEstimateAccess({ modules }: { modules: WerkoraModule[] }) {
  const qc = useQueryClient()
  const nav = useNavigate()
  const others = modules.filter((m) => m.code !== 'ESTIMATE')
  const [account, setAccount] = useState(false)
  return (
    <Stack align="center" justify="center" mih="100vh" p="md" gap="md">
      <Text fw={700} size="xl">
        Nie masz dostępu do modułu Wyceny
      </Text>
      <Text c="dimmed" ta="center" maw={480}>
        {others.length
          ? 'Wybierz moduł, z którego korzystasz w tej firmie.'
          : 'Poproś właściciela lub administratora firmy o dostęp do modułu.'}
      </Text>
      {others.length > 0 && (
        <Group gap="xs">
          {others.map((m) => (
            <a key={m.code} href={m.path} style={{ color: m.color, fontWeight: 600 }}>
              {m.name}
            </a>
          ))}
        </Group>
      )}
      {/* konto Werkora (hasło, sesje) – także dla osób, które korzystają tylko z Czasu pracy lub Projektowania */}
      {account ? (
        <Paper withBorder p="md" w="100%" maw={480}>
          <Text fw={600} mb="sm">
            Moje konto
          </Text>
          <Account />
        </Paper>
      ) : (
        <UnstyledButton onClick={() => setAccount(true)}>
          <Text c="dimmed" td="underline">
            Moje konto (hasło, sesje)
          </Text>
        </UnstyledButton>
      )}
      <UnstyledButton
        onClick={async () => {
          await logout()
          qc.clear()
          nav('/login')
        }}
      >
        <Text c="dimmed" td="underline">
          Wyloguj
        </Text>
      </UnstyledButton>
    </Stack>
  )
}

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

type NavItem = { to: string; label: string; icon: typeof IconBox; costsOnly?: boolean; costsLabel?: string }

const isActive = (pathname: string, to: string) => (to === '/' ? pathname === '/' : pathname.startsWith(to))

function SideNav({ collapsed, onToggle, onNavigate }: { collapsed: boolean; onToggle: () => void; onNavigate: () => void }) {
  const nav = useNavigate()
  const loc = useLocation()
  const costs = useCanSeeCosts()
  const visible = (items: NavItem[]) => items.filter((n) => costs || !n.costsOnly)
  const label = (n: NavItem) => (!costs && n.costsLabel ? n.costsLabel : n.label)
  const libraryActive = LIBRARY.some((n) => isActive(loc.pathname, n.to))
  const [libOpen, setLibOpen] = useLocalStorage({ key: 'wyceny-nav-library', defaultValue: true })

  const link = (n: NavItem, child = false) => {
    const item = (
      <NavLink
        key={n.to}
        className="nav-link"
        label={collapsed ? undefined : label(n)}
        aria-label={label(n)}
        leftSection={<n.icon size={child && !collapsed ? 17 : 20} stroke={1.7} />}
        active={isActive(loc.pathname, n.to)}
        pl={child && !collapsed ? 'lg' : undefined}
        onClick={() => {
          nav(n.to)
          onNavigate()
        }}
      />
    )
    return collapsed ? (
      <Tooltip key={n.to} label={label(n)} position="right" withArrow>
        <div>{item}</div>
      </Tooltip>
    ) : (
      item
    )
  }

  return (
    <>
      <AppShell.Section>
        <Group gap={8} px={collapsed ? 0 : 'xs'} py="sm" justify={collapsed ? 'center' : 'flex-start'} wrap="nowrap">
          <ThemeIcon size={32} radius="md" color="amber.6" variant="filled" aria-hidden>
            <IconBolt size={20} />
          </ThemeIcon>
          {!collapsed && (
            <Text fw={700} className="app-brand" size="md" style={{ whiteSpace: 'nowrap' }}>
              Wyceny Elektryczne
            </Text>
          )}
        </Group>
      </AppShell.Section>
      <AppShell.Section grow component={ScrollArea} mt="xs" type="never">
        <Stack gap={2}>
          {visible(MAIN_NAV).map((n) => link(n))}
          {collapsed ? (
            <>
              <Divider my={6} color="rgba(255,255,255,0.08)" />
              {visible(LIBRARY).map((n) => link(n, true))}
            </>
          ) : (
            <NavLink
              className="nav-link"
              label="Biblioteka"
              leftSection={<IconBooks size={20} stroke={1.7} />}
              opened={libOpen || libraryActive}
              onChange={(o) => setLibOpen(o)}
              childrenOffset={0}
              active={libraryActive && !(libOpen || libraryActive)}
            >
              <Stack gap={2} mt={2}>
                {visible(LIBRARY).map((n) => link(n, true))}
              </Stack>
            </NavLink>
          )}
        </Stack>
      </AppShell.Section>
      <AppShell.Section>
        <Stack gap={2} pb="xs">
          {link(SETTINGS_NAV)}
          <Tooltip label={collapsed ? 'Rozwiń menu' : 'Zwiń menu'} position="right" withArrow>
            <UnstyledButton
              className="nav-collapse-btn nav-link"
              visibleFrom="sm"
              onClick={onToggle}
              aria-label={collapsed ? 'Rozwiń menu' : 'Zwiń menu'}
              p={8}
              style={{ display: 'flex', alignItems: 'center', gap: 12, justifyContent: collapsed ? 'center' : 'flex-start' }}
            >
              {collapsed ? <IconLayoutSidebarLeftExpand size={20} stroke={1.7} /> : <IconLayoutSidebarLeftCollapse size={20} stroke={1.7} />}
              {!collapsed && <Text size="sm">Zwiń menu</Text>}
            </UnstyledButton>
          </Tooltip>
        </Stack>
      </AppShell.Section>
    </>
  )
}

function Shell() {
  const [opened, { toggle, close }] = useDisclosure()
  const [collapsed, setCollapsed] = useLocalStorage({ key: 'wyceny-nav-collapsed', defaultValue: false })
  const nav = useNavigate()
  const me = useMe()
  // dopiero po wymuszonej zmianie hasła / konfiguracji 2FA – wcześniej serwer odpowiada 403
  const platform = usePlatform(!!me.data?.tenant_id && !me.data.must_change_password && !me.data.mfa_setup_required)
  const qc = useQueryClient()
  const { setColorScheme } = useMantineColorScheme()
  const scheme = useComputedColorScheme('light')
  const costs = useCanSeeCosts()
  const mobile = useMediaQuery('(max-width: 48em)')
  const mini = collapsed && !mobile

  if (me.data?.must_change_password) return <ForcePasswordChange email={me.data.email} />
  if (me.data?.mfa_setup_required) return <ForceMfaSetup />
  if (me.data && !me.data.tenant_id) return <NoTenant />
  const modules = platform.data?.modules
  if (modules && !modules.some((m) => m.code === 'ESTIMATE')) return <NoEstimateAccess modules={modules} />

  return (
    <AppShell
      layout="alt"
      header={{ height: 56 }}
      navbar={{ width: mini ? 68 : 248, breakpoint: 'sm', collapsed: { mobile: !opened } }}
      padding="md"
      classNames={{ header: 'app-header', navbar: 'app-navbar', main: 'app-main' }}
    >
      <AppShell.Header style={{ borderBottom: '3px solid #B45309' }}>
        <Group h="100%" px="md" justify="space-between" wrap="nowrap">
          <Group gap="xs" wrap="nowrap">
            <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" aria-label="Menu" />
            <Group gap={6} hiddenFrom="sm" wrap="nowrap">
              <IconBolt size={20} color="var(--mantine-color-amber-6)" />
              <Text fw={700}>Wyceny</Text>
            </Group>
            {/* Werkora: przełącznik modułów (tylko gdy użytkownik ma więcej niż jeden moduł) */}
            <ModuleSwitcher modules={platform.data?.modules ?? []} current="ESTIMATE" compact={!!mobile} onDark={scheme === 'dark'} />
          </Group>
          <Group gap="xs" wrap="nowrap">
            {me.data && <TenantSwitcher me={me.data} />}
            <Text size="sm" c="dimmed" className="hide-mobile">
              {me.data?.name}
            </Text>
            <Tooltip label={scheme === 'dark' ? 'Motyw jasny' : 'Motyw ciemny (do pracy wieczorem)'}>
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
      <AppShell.Navbar px={mini ? 8 : 'sm'}>
        <SideNav collapsed={mini} onToggle={() => setCollapsed((c) => !c)} onNavigate={close} />
      </AppShell.Navbar>
      <AppShell.Main>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/projekty" element={<Projects />} />
          <Route path="/projekty/:id" element={<ProjectEditor />} />
          <Route path="/oferty" element={<Offers />} />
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
