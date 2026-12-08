import {
  ActionIcon,
  AppShell,
  Burger,
  Center,
  Group,
  Loader,
  NavLink,
  Text,
  Tooltip,
  useComputedColorScheme,
  useMantineColorScheme,
} from '@mantine/core'
import { useDisclosure } from '@mantine/hooks'
import {
  IconBeach,
  IconBriefcase,
  IconCalendarStats,
  IconCalendarWeek,
  IconClipboardCheck,
  IconChecklist,
  IconClockHour4,
  IconCoin,
  IconHome,
  IconFileCertificate,
  IconId,
  IconListCheck,
  IconLogout,
  IconMoon,
  IconSettings,
  IconSitemap,
  IconSun,
  IconUser,
  IconUsers,
} from '@tabler/icons-react'
import { useQueryClient } from '@tanstack/react-query'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { isLoggedIn, logout } from './api'
import ForcePasswordChange from './components/ForcePasswordChange'
import { lazy, Suspense } from 'react'
import Home from './pages/Home'
import Login from './pages/Login'
import { can, useMe } from './useMe'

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
type NavItem = { to: string; label: string; icon: typeof IconHome; perm?: string | string[]; employee?: boolean }
const NAV: NavItem[] = [
  { to: '/', label: 'Start', icon: IconHome },
  { to: '/karta', label: 'Moja karta', icon: IconCalendarWeek, employee: true },
  { to: '/zatwierdzanie', label: 'Zatwierdzanie kart', icon: IconChecklist, perm: 'timesheet.approve' },
  { to: '/urlopy', label: 'Urlopy', icon: IconBeach },
  { to: '/urlopy-kadry', label: 'Urlopy – decyzje', icon: IconClipboardCheck, perm: ['leave.approve', 'leave.record'] },
  { to: '/moje-zadania', label: 'Moje zadania', icon: IconListCheck, employee: true },
  { to: '/projekty', label: 'Projekty', icon: IconBriefcase },
  { to: '/miesiac', label: 'Miesiąc i ewidencja', icon: IconCalendarStats, perm: 'records.confirm' },
  { to: '/koszty', label: 'Koszty pracy', icon: IconCoin, perm: 'cost.view' },
  { to: '/pracownicy', label: 'Pracownicy', icon: IconId },
  { to: '/dokumenty', label: 'Terminy dokumentów', icon: IconFileCertificate, perm: 'documents.deadlines' },
  { to: '/organizacja', label: 'Organizacja', icon: IconSitemap, perm: 'employee.manage' },
  { to: '/uzytkownicy', label: 'Użytkownicy', icon: IconUsers, perm: 'user.manage' },
  { to: '/ustawienia', label: 'Ustawienia firmy', icon: IconSettings, perm: 'settings.manage' },
  { to: '/konto', label: 'Moje konto', icon: IconUser },
]

function Shell() {
  const [opened, { toggle, close }] = useDisclosure()
  const { data: me, isLoading } = useMe()
  const nav = useNavigate()
  const loc = useLocation()
  const qc = useQueryClient()
  const { setColorScheme } = useMantineColorScheme()
  const scheme = useComputedColorScheme('light')

  if (isLoading || !me)
    return (
      <Center mih="100dvh">
        <Loader />
      </Center>
    )
  if (me.must_change_password) return <ForcePasswordChange email={me.email} />

  const allowed = (p?: string | string[]) => !p || (Array.isArray(p) ? p.some((x) => can(me, x)) : can(me, p))
  const items = NAV.filter((n) => allowed(n.perm) && (!n.employee || me.employee_id))
  return (
    <AppShell header={{ height: 56 }} navbar={{ width: 240, breakpoint: 'sm', collapsed: { mobile: !opened } }} padding="md">
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between" wrap="nowrap">
          <Group gap="xs" wrap="nowrap">
            <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" aria-label="Menu" />
            <IconClockHour4 color="var(--mantine-color-teal-6)" />
            <Text fw={600} truncate>
              {me.company_name}
            </Text>
          </Group>
          <Group gap="xs" wrap="nowrap">
            <Tooltip label="Tryb jasny / ciemny">
              <ActionIcon
                variant="subtle"
                aria-label="Tryb jasny / ciemny"
                onClick={() => setColorScheme(scheme === 'dark' ? 'light' : 'dark')}
              >
                {scheme === 'dark' ? <IconSun size={18} /> : <IconMoon size={18} />}
              </ActionIcon>
            </Tooltip>
            <Tooltip label="Wyloguj">
              <ActionIcon
                variant="subtle"
                aria-label="Wyloguj"
                onClick={async () => {
                  await logout()
                  qc.clear()
                  nav('/login', { replace: true })
                }}
              >
                <IconLogout size={18} />
              </ActionIcon>
            </Tooltip>
          </Group>
        </Group>
      </AppShell.Header>
      <AppShell.Navbar p="xs">
        {items.map((n) => (
          <NavLink
            key={n.to}
            label={n.label}
            leftSection={<n.icon size={18} />}
            active={n.to === '/' ? loc.pathname === '/' : loc.pathname === n.to || loc.pathname.startsWith(n.to + '/')}
            onClick={() => {
              nav(n.to)
              close()
            }}
          />
        ))}
      </AppShell.Navbar>
      <AppShell.Main>
        <Suspense fallback={<Loader />}>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/konto" element={<Account />} />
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
          {can(me, 'settings.manage') && <Route path="/ustawienia" element={<Settings />} />}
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
  return isLoggedIn() ? <Shell /> : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/*" element={<Protected />} />
    </Routes>
  )
}
