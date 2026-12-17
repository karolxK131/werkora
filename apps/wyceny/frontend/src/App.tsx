import {
  AppShell,
  Paper,
  Burger,
  Group,
  NavLink,
  ScrollArea,
  Select,
  Stack,
  Text,
  UnstyledButton,
  useComputedColorScheme,
  useMantineColorScheme,
} from '@mantine/core'
import { useDisclosure, useMediaQuery } from '@mantine/hooks'
import {
  IconBox,
  IconBuildingWarehouse,
  IconClock,
  IconFileInvoice,
  IconFileTypePdf,
  IconHelmet,
  IconLayoutDashboard,
  IconStack2,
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
import Settings, { useSettingsSections } from './pages/Settings'
import SiteReport from './pages/SiteReport'
import Suppliers from './pages/Suppliers'
import Templates from './pages/Templates'
import { type WerkoraModule } from './werkora/ModuleSwitcher'
import { roleName, WERKORA_HEADER_HEIGHT, WerkoraHeader } from './werkora/WerkoraHeader'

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

/** Werkora: konto, firma i moduły do przełącznika u góry ekranu (GET /api/platform/me). */
export function usePlatform(enabled = true) {
  return useQuery<{ modules: WerkoraModule[] }>({
    queryKey: ['platform-me'],
    queryFn: () => api('/platform/me'),
    enabled: enabled && isLoggedIn(),
    staleTime: 60_000,
  })
}

/** Konto bez dostępu do Wycen (np. monter tylko w Czasie pracy) – strona startowa: moduły z rolą, Moje konto. */
function NoEstimateAccess({ modules }: { modules: WerkoraModule[] }) {
  const qc = useQueryClient()
  const nav = useNavigate()
  const me = useMe()
  const others = modules.filter((m) => m.code !== 'ESTIMATE')
  const firm = me.data?.tenants?.find((t: any) => t.id === me.data?.tenant_id)?.name
  return (
    <Stack align="center" justify="center" mih="100vh" p="md" gap="md">
      <Group gap={8}>
        <span className="werkora-logo-mark" aria-hidden style={{ display: 'grid', placeItems: 'center', width: 36, height: 36, borderRadius: 9, background: '#1F2937', color: '#fff', fontWeight: 800 }}>W</span>
        <Text fw={700} size="xl">Werkora</Text>
      </Group>
      <Text fw={600} size="lg" ta="center">
        {me.data?.name ? `Witaj, ${me.data.name}` : 'Witaj'}
        {firm ? <Text span c="dimmed" fw={400}>{` – ${firm}`}</Text> : null}
      </Text>
      {others.length > 0 ? (
        <>
          <Text c="dimmed" ta="center" maw={480}>Wybierz moduł, z którego korzystasz:</Text>
          <Stack gap="sm" w="100%" maw={420}>
            {others.map((m) => (
              <Paper key={m.code} component="a" href={m.path} withBorder p="md" radius="md" style={{ borderLeft: `6px solid ${m.color}`, textDecoration: 'none', color: 'inherit' }}>
                <Group justify="space-between" wrap="nowrap">
                  <div>
                    <Text fw={700} style={{ color: m.color }}>{m.name}</Text>
                    <Text size="sm" c="dimmed">Twoja rola: {roleName(m.role)}</Text>
                  </div>
                  <Text fw={600} style={{ color: m.color }} aria-hidden>Otwórz →</Text>
                </Group>
              </Paper>
            ))}
          </Stack>
        </>
      ) : (
        <Text c="dimmed" ta="center" maw={480}>
          Nie masz jeszcze dostępu do żadnego modułu. Poproś właściciela lub administratora firmy o dostęp
          (Ustawienia → Użytkownicy i dostęp).
        </Text>
      )}
      <Group gap="lg" mt="sm">
        <UnstyledButton onClick={() => nav('/ustawienia/konto')}>
          <Text c="dimmed" td="underline">Moje konto (imię, hasło, sesje)</Text>
        </UnstyledButton>
        <UnstyledButton
          onClick={async () => {
            await logout()
            qc.clear()
            nav('/login')
          }}
        >
          <Text c="dimmed" td="underline">Wyloguj</Text>
        </UnstyledButton>
      </Group>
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

/** Rola w aktywnej firmie: owner / admin / estimator / employee / monter. */
export function useTenantRole(): string | null {
  const me = useMe()
  return me.data?.tenant_role ?? null
}

/** Czy interfejs pokazuje koszty, ceny zakupu, stawki, narzuty i marże. Employee ich nie dostaje z API
 *  (allowlista na serwerze) – tu tylko nie rysujemy pustych kolumn i nie pytamy o zablokowane trasy. */
export function useCanSeeCosts() {
  const role = useTenantRole()
  return role !== null && role !== 'employee' && role !== 'monter'
}

/** Monter (D-W6): w Wycenach widzi tylko raport z budowy – bez panelu, ofert, projektów i bibliotek. */
export function useIsMonter() {
  return useTenantRole() === 'monter'
}

export function useIsAdmin() {
  const role = useTenantRole()
  return role === 'owner' || role === 'admin'
}

type NavItem = { to: string; label: string; icon: typeof IconBox; costsOnly?: boolean; costsLabel?: string }
type NavSection = { title?: string; items: NavItem[] }

/** Menu w grupach z podpisami – ten sam układ co w Czasie pracy (wspólny wygląd modułów Werkora). */
/** Budowa: raport pracownika z telefonu (materiał i godziny na zleceniu). */
const SITE: NavItem[] = [{ to: '/raport', label: 'Raport z budowy', icon: IconHelmet }]

const NAV: NavSection[] = [
  { items: MAIN_NAV.slice(0, 1) },
  { title: 'Budowa', items: SITE },
  { title: 'Wyceny', items: MAIN_NAV.slice(1) },
  { title: 'Biblioteka', items: LIBRARY },
]
// Ustawienia nie są w menu – otwiera je zębatka w prawym górnym rogu (jak w innych modułach Werkora).

const isActive = (pathname: string, to: string) => (to === '/' ? pathname === '/' : pathname.startsWith(to))

function SideNav({ onNavigate }: { onNavigate: () => void }) {
  const nav = useNavigate()
  const loc = useLocation()
  const costs = useCanSeeCosts()
  const monter = useIsMonter()
  const label = (n: NavItem) => (!costs && n.costsLabel ? n.costsLabel : n.label)
  const sections = monter ? [{ items: SITE }] : NAV  // monter: tylko „Raport z budowy”
  return (
    <AppShell.Section grow component={ScrollArea}>
      {sections.map((sec: NavSection) => (
        <div key={sec.title ?? 'start'}>
          {sec.title && <div className="app-nav-section">{sec.title}</div>}
          {sec.items
            .filter((n) => costs || !n.costsOnly)
            .map((n) => {
              const active = isActive(loc.pathname, n.to)
              return (
                <NavLink
                  key={n.to}
                  className="app-nav-link"
                  href={n.to}
                  label={label(n)}
                  leftSection={<n.icon size={18} aria-hidden />}
                  active={active}
                  aria-current={active ? 'page' : undefined}
                  onClick={(e) => {
                    e.preventDefault()
                    nav(n.to)
                    onNavigate()
                  }}
                />
              )
            })}
        </div>
      ))}
    </AppShell.Section>
  )
}

/** Wspólne ustawienia Werkora pod /ustawienia/:sekcja – ta sama strona z każdego modułu (zębatka w nagłówku). */
function SettingsShell({ modules }: { modules: WerkoraModule[] }) {
  const [opened, { toggle, close }] = useDisclosure()
  const nav = useNavigate()
  const loc = useLocation()
  const me = useMe()
  const qc = useQueryClient()
  const { setColorScheme } = useMantineColorScheme()
  const scheme = useComputedColorScheme('light')
  const mobile = useMediaQuery('(max-width: 48em)')
  const sections = useSettingsSections(modules)
  const id = loc.pathname.split('/')[2]
  if (id === 'dostep') return <Navigate to="/ustawienia/uzytkownicy" replace /> // dawne „Dostęp do modułów”
  const current = sections.find((x) => x.id === id)
  if (!current) return <Navigate to={`/ustawienia/${sections[0]!.id}`} replace />
  const groups = [...new Set(sections.map((x) => x.group))]
  return (
    <AppShell
      header={{ height: WERKORA_HEADER_HEIGHT }}
      navbar={{ width: 248, breakpoint: 'sm', collapsed: { mobile: !opened } }}
      padding="md"
      classNames={{ header: 'app-header', main: 'app-main' }}
    >
      <AppShell.Header>
        <WerkoraHeader
          module={null}
          modules={modules}
          userName={me.data?.name}
          userRole={roleName(me.data?.tenant_role)}
          dark={scheme === 'dark'}
          onToggleDark={() => setColorScheme(scheme === 'dark' ? 'light' : 'dark')}
          compact={!!mobile}
          homeHref="/ustawienia"
          settingsHref="/ustawienia"
          settingsActive
          start={<Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" aria-label="Menu" />}
          onLogout={async () => {
            await logout()
            qc.clear()
            nav('/login')
          }}
        />
      </AppShell.Header>
      <AppShell.Navbar p="xs" component="nav" aria-label="Ustawienia" className="settings-nav">
        <AppShell.Section grow component={ScrollArea}>
          {groups.map((g) => (
            <div key={g}>
              <div className="app-nav-section">{g}</div>
              {sections
                .filter((x) => x.group === g)
                .map((x) => (
                  <NavLink
                    key={x.id}
                    className="app-nav-link"
                    href={`/ustawienia/${x.id}`}
                    label={x.label}
                    active={x.id === current.id}
                    aria-current={x.id === current.id ? 'page' : undefined}
                    onClick={(e) => {
                      e.preventDefault()
                      nav(`/ustawienia/${x.id}`)
                      close()
                    }}
                  />
                ))}
            </div>
          ))}
        </AppShell.Section>
      </AppShell.Navbar>
      <AppShell.Main>
        <Settings section={current} />
      </AppShell.Main>
    </AppShell>
  )
}

function Shell() {
  const [opened, { toggle, close }] = useDisclosure()
  const nav = useNavigate()
  const loc = useLocation()
  const me = useMe()
  // dopiero po wymuszonej zmianie hasła / konfiguracji 2FA – wcześniej serwer odpowiada 403
  const platform = usePlatform(!!me.data?.tenant_id && !me.data.must_change_password && !me.data.mfa_setup_required)
  const qc = useQueryClient()
  const { setColorScheme } = useMantineColorScheme()
  const scheme = useComputedColorScheme('light')
  const costs = useCanSeeCosts()
  const monter = useIsMonter()
  const mobile = useMediaQuery('(max-width: 48em)')

  // rola montera znana dopiero po /auth/me – wcześniej nie rysujemy panelu (pytałby o zablokowane trasy)
  if (me.isPending && isLoggedIn()) return null
  if (me.data?.must_change_password) return <ForcePasswordChange email={me.data.email} />
  if (me.data?.mfa_setup_required) return <ForceMfaSetup />
  if (me.data && !me.data.tenant_id) return <NoTenant />
  const modules = platform.data?.modules
  if (loc.pathname === '/ustawienia' || loc.pathname.startsWith('/ustawienia/')) {
    // bez odpowiedzi platformy (stara instalacja samych Wycen) – ustawienia samych Wycen
    const fallback = platform.isError ? [{ code: 'ESTIMATE' as const, name: 'Wyceny', path: '/', color: '#B45309', role: me.data?.tenant_role }] : null
    const mods = modules ?? fallback
    return mods ? <SettingsShell modules={mods} /> : null
  }
  // moduły jeszcze nieznane – nie rysujemy panelu Wycen (osoba bez Wycen dostałaby 403 z /api/dashboard)
  if (platform.isLoading) return null
  if (modules && !modules.some((m) => m.code === 'ESTIMATE')) return <NoEstimateAccess modules={modules} />

  return (
    <AppShell
      header={{ height: WERKORA_HEADER_HEIGHT }}
      navbar={{ width: 248, breakpoint: 'sm', collapsed: { mobile: !opened } }}
      padding="md"
      classNames={{ header: 'app-header', main: 'app-main' }}
    >
      <AppShell.Header>
        <WerkoraHeader
          module="ESTIMATE"
          modules={modules ?? []}
          userName={me.data?.name}
          userRole={roleName(me.data?.tenant_role)}
          dark={scheme === 'dark'}
          onToggleDark={() => setColorScheme(scheme === 'dark' ? 'light' : 'dark')}
          compact={!!mobile}
          homeHref={monter ? '/raport' : '/'}
          settingsHref="/ustawienia/wyceny"
          onSettings={() => {
            nav('/ustawienia/wyceny')
            close()
          }}
          settingsActive={loc.pathname.startsWith('/ustawienia')}
          start={<Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" aria-label="Menu" />}
          extra={me.data && !mobile ? <TenantSwitcher me={me.data} /> : undefined}
          onLogout={async () => {
            await logout()
            qc.clear()
            nav('/login')
          }}
        />
      </AppShell.Header>
      <AppShell.Navbar p="xs" component="nav" aria-label="Menu główne">
        <SideNav onNavigate={close} />
      </AppShell.Navbar>
      <AppShell.Main>
        {monter ? (
          <Routes>
            <Route path="/raport" element={<SiteReport />} />
            <Route path="*" element={<Navigate to="/raport" replace />} />
          </Routes>
        ) : (
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/projekty" element={<Projects />} />
          <Route path="/projekty/:id" element={<ProjectEditor />} />
          <Route path="/oferty" element={<Offers />} />
          <Route path="/raport" element={<SiteReport />} />
          <Route path="/materialy" element={<Materials />} />
          <Route path="/zestawy" element={<Assemblies />} />
          <Route path="/robocizna" element={<Labor />} />
          <Route path="/dostawcy" element={me.data && !costs ? <Navigate to="/" /> : <Suppliers />} />
          <Route path="/klienci" element={<Clients />} />
          <Route path="/szablony" element={<Templates />} />
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
        )}
      </AppShell.Main>
    </AppShell>
  )
}

function RequireAuth() {
  // sprawdzane przy każdym renderze trasy, nie raz przy starcie aplikacji
  const loc = useLocation()
  const back = loc.pathname === '/' ? '' : `?next=${encodeURIComponent(loc.pathname + loc.search)}`
  return isLoggedIn() ? <Shell /> : <Navigate to={`/login${back}`} replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/*" element={<RequireAuth />} />
    </Routes>
  )
}
