import {
  AppShell,
  Badge,
  Burger,
  Button,
  Center,
  Group,
  Loader,
  NavLink,
  ScrollArea,
  Stack,
  Tabs,
  Text,
  useComputedColorScheme,
  useMantineColorScheme,
} from '@mantine/core'
import { useDisclosure, useMediaQuery } from '@mantine/hooks'
import {
  IconBeach,
  IconBriefcase,
  IconCalendarStats,
  IconCalendarWeek,
  IconClipboardCheck,
  IconChecklist,
  IconCoin,
  IconHome,
  IconFileCertificate,
  IconId,
  IconListCheck,
  IconSitemap,
  IconUsers,
} from '@tabler/icons-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import AccountWatch from './components/AccountWatch'
import { api, countSubmittedTimesheets, isLoggedIn, logout, ROLE_LABELS } from './api'
import ForcePasswordChange from './components/ForcePasswordChange'
import { lazy, Suspense, useEffect } from 'react'
import Home from './pages/Home'
import Login from './pages/Login'
import { can, useMe } from './useMe'
import { ModuleSwitcher } from './werkora/ModuleSwitcher'
import { WERKORA_HEADER_HEIGHT, WerkoraHeader } from './werkora/WerkoraHeader'
import { WERKORA, fetchPlatformMe, platformLoginUrl } from './werkora/mode'

// Ekrany rzadziej używane ładowane osobno (szybszy start na telefonie).
const Account = lazy(() => import('./pages/Account'))
const Settings = lazy(() => import('./pages/Settings'))
const Users = lazy(() => import('./pages/Users'))
const Employees = lazy(() => import('./pages/Employees'))
const EmployeeDetail = lazy(() => import('./pages/EmployeeDetail'))
const Organization = lazy(() => import('./pages/Organization'))
const MyTimesheet = lazy(() => import('./pages/MyTimesheet'))
const Approvals = lazy(() => import('./pages/Approvals'))
const TimesheetReview = lazy(() => import('./pages/TimesheetReview'))
const Leave = lazy(() => import('./pages/Leave'))
const LeaveManage = lazy(() => import('./pages/LeaveManage'))
const Projects = lazy(() => import('./pages/Projects'))
const MyTasks = lazy(() => import('./pages/Tasks'))
const Costs = lazy(() => import('./pages/Costs'))
const Month = lazy(() => import('./pages/Month'))
const DocumentsExpiring = lazy(() => import('./components/Documents'))
const RecordView = lazy(() => import('./pages/Month').then((m) => ({ default: m.RecordView })))
const ProjectDetail = lazy(() => import('./pages/Projects').then((m) => ({ default: m.ProjectDetail })))

// Menu zależy od uprawnień z /me – to wygoda; ochroną jest serwer (require w każdej trasie).
// Pozycje w grupach według zadań użytkownika (moja praca → zespół → kadry → administracja),
// żeby 15 płaskich pozycji nie zlewało się w jedną listę.
type NavItem = {
  to: string
  label: string
  icon: typeof IconHome
  perm?: string | string[]
  employee?: boolean
  count?: 'timesheets' | 'leave'
}
type NavSection = { title?: string; items: NavItem[] }
const NAV: NavSection[] = [
  {
    items: [{ to: '/', label: 'Start', icon: IconHome }],
  },
  {
    title: 'Moja praca',
    items: [
      { to: '/karta', label: 'Moja karta', icon: IconCalendarWeek, employee: true },
      { to: '/moje-zadania', label: 'Moje zadania', icon: IconListCheck, employee: true },
      { to: '/urlopy', label: 'Urlopy', icon: IconBeach },
    ],
  },
  {
    title: 'Zespół',
    items: [
      { to: '/zatwierdzanie', label: 'Zatwierdzanie kart', icon: IconChecklist, perm: 'timesheet.approve', count: 'timesheets' },
      { to: '/urlopy-kadry', label: 'Urlopy – decyzje', icon: IconClipboardCheck, perm: ['leave.approve', 'leave.record'], count: 'leave' },
      { to: '/projekty', label: 'Projekty', icon: IconBriefcase },
      { to: '/pracownicy', label: 'Pracownicy', icon: IconId },
      { to: '/dokumenty', label: 'Terminy dokumentów', icon: IconFileCertificate, perm: 'documents.deadlines' },
    ],
  },
  {
    title: 'Rozliczenia',
    items: [
      { to: '/miesiac', label: 'Miesiąc i ewidencja', icon: IconCalendarStats, perm: 'records.confirm' },
      { to: '/koszty', label: 'Koszty pracy', icon: IconCoin, perm: 'cost.view' },
    ],
  },
  {
    title: 'Administracja',
    items: [
      { to: '/organizacja', label: 'Organizacja', icon: IconSitemap, perm: 'employee.manage' },
      { to: '/uzytkownicy', label: 'Użytkownicy', icon: IconUsers, perm: 'user.manage' },
    ],
  },
]
// Ustawienia firmy i Moje konto nie są w menu – otwiera je zębatka w prawym górnym rogu (jak w innych modułach Werkora).

/** Werkora: sekcja wspólnych ustawień – Czas pracy (z uprawnieniem do ustawień firmy) albo Moje konto. */
const settingsTarget = (company: boolean) => (company ? '/ustawienia/czas' : '/ustawienia/konto')

/** Werkora: dawne adresy ustawień Czasu pracy prowadzą do wspólnych ustawień. */
function ToPlatformSettings({ company }: { company: boolean }) {
  useEffect(() => window.location.replace(settingsTarget(company)), [company])
  return <Loader />
}

/** Ustawienia (zębatka w nagłówku): zakładki „Ustawienia firmy” (z uprawnieniem) i „Moje konto”. */
function SettingsHub({ company }: { company: boolean }) {
  const loc = useLocation()
  const nav = useNavigate()
  const tab = company && loc.pathname.startsWith('/ustawienia') ? 'company' : 'account'
  return (
    <Stack gap="md">
      <Tabs value={tab} onChange={(v) => nav(v === 'company' ? '/ustawienia' : '/konto')} keepMounted={false}>
        <Tabs.List mb="md">
          {company && <Tabs.Tab value="company">Ustawienia firmy</Tabs.Tab>}
          <Tabs.Tab value="account">Moje konto</Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="company">{company && <Settings />}</Tabs.Panel>
        <Tabs.Panel value="account">
          <Account />
        </Tabs.Panel>
      </Tabs>
    </Stack>
  )
}

/** Liczba spraw czekających na użytkownika – te same zapytania co na stronie Start (wspólny cache). */
function useNavCounts(approver: boolean, leaveApprover: boolean) {
  const ts = useQuery({
    queryKey: ['timesheets', 'submitted-count'],
    queryFn: countSubmittedTimesheets,
    enabled: approver,
  })
  const leave = useQuery({
    queryKey: ['leave-requests', 'submitted'],
    queryFn: () => api<unknown[]>('/leave/requests?status=submitted'),
    enabled: leaveApprover,
  })
  return { timesheets: ts.data ?? 0, leave: leave.data?.length ?? 0 }
}

function Shell() {
  const [opened, { toggle, close }] = useDisclosure()
  const { data: me, isLoading, error } = useMe()
  // Werkora: moduły firmy do przełącznika u góry (Czas pracy · Wyceny · Projektowanie) z platformy.
  const platform = useQuery({ queryKey: ['platform-me'], queryFn: fetchPlatformMe, enabled: WERKORA, staleTime: 60_000 })
  const mobile = useMediaQuery('(max-width: 48em)')
  const nav = useNavigate()
  const loc = useLocation()
  const qc = useQueryClient()
  const { setColorScheme } = useMantineColorScheme()
  const scheme = useComputedColorScheme('light')
  const counts = useNavCounts(can(me, 'timesheet.approve'), can(me, 'leave.approve'))

  if (error && !me)
    return (
      <Center mih="100dvh" p="md">
        <Stack align="center" maw={420} gap="sm">
          <Text fw={600}>Nie udało się otworzyć Czasu pracy</Text>
          <Text size="sm" c="dimmed" ta="center">
            {error.message}
          </Text>
          {WERKORA &&
            (platform.data ? (
              <ModuleSwitcher modules={platform.data.modules} current="TIME" />
            ) : (
              <Button component="a" href="/">
                Przejdź do konta Werkora
              </Button>
            ))}
        </Stack>
      </Center>
    )
  if (isLoading || !me)
    return (
      <Center mih="100dvh">
        <Loader />
      </Center>
    )
  if (me.must_change_password) return <ForcePasswordChange email={me.email} />

  const allowed = (p?: string | string[]) => !p || (Array.isArray(p) ? p.some((x) => can(me, x)) : can(me, p))
  const sections = NAV.map((s) => ({ ...s, items: s.items.filter((n) => allowed(n.perm) && (!n.employee || me.employee_id)) }))
    .filter((s) => s.items.length > 0)
  const isActive = (to: string) => (to === '/' ? loc.pathname === '/' : loc.pathname === to || loc.pathname.startsWith(to + '/'))
  return (
    <AppShell header={{ height: WERKORA_HEADER_HEIGHT }} navbar={{ width: 248, breakpoint: 'sm', collapsed: { mobile: !opened } }} padding="md">
      <AccountWatch me={me} />
      <AppShell.Header className="app-header">
        <WerkoraHeader
          module="TIME"
          modules={WERKORA ? platform.data?.modules ?? [] : []}
          userName={me.name}
          userRole={ROLE_LABELS[me.role] ?? me.role}
          dark={scheme === 'dark'}
          onToggleDark={() => setColorScheme(scheme === 'dark' ? 'light' : 'dark')}
          compact={!!mobile}
          homeHref={import.meta.env.BASE_URL}
          onSettings={() => {
            close()
            // Werkora: wspólne ustawienia wszystkich modułów (strona platformy)
            if (WERKORA) window.location.assign(settingsTarget(can(me, 'settings.manage')))
            else nav(can(me, 'settings.manage') ? '/ustawienia' : '/konto')
          }}
          settingsHref={WERKORA ? settingsTarget(can(me, 'settings.manage')) : can(me, 'settings.manage') ? '/ustawienia' : '/konto'}
          settingsActive={loc.pathname.startsWith('/ustawienia') || loc.pathname.startsWith('/konto')}
          start={<Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" aria-label="Menu" />}
          onLogout={async () => {
            await logout()
            qc.clear()
            if (WERKORA) window.location.assign('/login')
            else nav('/login', { replace: true })
          }}
        />
      </AppShell.Header>
      <AppShell.Navbar p="xs" component="nav" aria-label="Menu główne">
        <AppShell.Section grow component={ScrollArea}>
          {sections.map((sec) => (
            <div key={sec.title ?? 'start'}>
              {sec.title && <div className="app-nav-section">{sec.title}</div>}
              {sec.items.map((n) => {
                const count = n.count ? counts[n.count] : 0
                const active = isActive(n.to)
                return (
                  <NavLink
                    key={n.to}
                    className="app-nav-link"
                    href={n.to}
                    label={n.label}
                    leftSection={<n.icon size={18} aria-hidden />}
                    rightSection={count > 0 && (
                      <Badge size="sm" variant="filled" circle={count < 10} aria-label={`${count} do rozpatrzenia`}>
                        {count}
                      </Badge>
                    )}
                    active={active}
                    aria-current={active ? 'page' : undefined}
                    onClick={(e) => {
                      e.preventDefault()
                      nav(n.to)
                      close()
                    }}
                  />
                )
              })}
            </div>
          ))}
        </AppShell.Section>
      </AppShell.Navbar>
      <AppShell.Main>
        <Suspense fallback={<Loader />}>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/konto" element={WERKORA ? <ToPlatformSettings company={false} /> : <SettingsHub company={can(me, 'settings.manage')} />} />
          <Route path="/karta" element={<MyTimesheet />} />
          <Route path="/karta/:week" element={<MyTimesheet />} />
          <Route path="/karty/:id" element={<TimesheetReview />} />
          {can(me, 'timesheet.approve') && <Route path="/zatwierdzanie" element={<Approvals />} />}
          <Route path="/urlopy" element={<Leave />} />
          {allowed(['leave.approve', 'leave.record']) && <Route path="/urlopy-kadry" element={<LeaveManage />} />}
          <Route path="/moje-zadania" element={<MyTasks />} />
          <Route path="/projekty" element={<Projects />} />
          <Route path="/projekty/:id" element={<ProjectDetail />} />
          {can(me, 'records.confirm') && <Route path="/miesiac" element={<Month />} />}
          {can(me, 'records.confirm') && <Route path="/miesiac/:month" element={<Month />} />}
          {can(me, 'records.confirm') && <Route path="/ewidencja/:id" element={<RecordView />} />}
          {can(me, 'cost.view') && <Route path="/koszty" element={<Costs />} />}
          {can(me, 'documents.deadlines') && <Route path="/dokumenty" element={<DocumentsExpiring />} />}
          {can(me, 'cost.view') && <Route path="/koszty/:month" element={<Costs />} />}
          <Route path="/pracownicy" element={<Employees />} />
          <Route path="/pracownicy/:id" element={<EmployeeDetail />} />
          {can(me, 'employee.manage') && <Route path="/organizacja" element={<Organization />} />}
          {can(me, 'user.manage') && <Route path="/uzytkownicy" element={<Users />} />}
          <Route path="/ustawienia" element={WERKORA ? <ToPlatformSettings company={can(me, 'settings.manage')} /> : <SettingsHub company={can(me, 'settings.manage')} />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </Suspense>
      </AppShell.Main>
    </AppShell>
  )
}

// Sprawdzenie sesji przy każdym renderze trasy (nie raz, przy renderze App) – inaczej po zalogowaniu
// trasa „/” mogła użyć starej wartości i odesłać z powrotem na /login (pętla przekierowań).
function Protected() {
  if (isLoggedIn()) return <Shell />
  if (WERKORA) return <ToPlatformLogin />
  return <Navigate to="/login" replace />
}

/** Werkora: logowanie jest jedno – na stronie platformy, z powrotem tutaj po zalogowaniu. */
function ToPlatformLogin() {
  useEffect(() => window.location.replace(platformLoginUrl()), [])
  return (
    <Center h="100vh">
      <Loader />
    </Center>
  )
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={WERKORA ? <ToPlatformLogin /> : <Login />} />
      <Route path="/*" element={<Protected />} />
    </Routes>
  )
}
