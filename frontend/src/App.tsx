import {
  ActionIcon,
  AppShell,
  Burger,
  Group,
  NavLink,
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
import { useQuery } from '@tanstack/react-query'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { api, getToken, setToken } from './api'
import ForcePasswordChange from './components/ForcePasswordChange'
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

const NAV = [
  { to: '/', label: 'Panel główny', icon: IconLayoutDashboard },
  { to: '/projekty', label: 'Projekty i wyceny', icon: IconFileInvoice },
  { to: '/materialy', label: 'Materiały', icon: IconBox },
  { to: '/zestawy', label: 'Zestawy montażowe', icon: IconStack2 },
  { to: '/robocizna', label: 'Robocizna i stawki', icon: IconClock },
  { to: '/dostawcy', label: 'Dostawcy', icon: IconBuildingWarehouse },
  { to: '/klienci', label: 'Klienci', icon: IconUsers },
  { to: '/szablony', label: 'Szablony projektów', icon: IconTemplate },
  { to: '/ustawienia', label: 'Ustawienia', icon: IconSettings },
]

export function useMe() {
  return useQuery({ queryKey: ['me'], queryFn: () => api('/auth/me'), enabled: !!getToken(), staleTime: 60_000 })
}

export function useCanEdit() {
  const me = useMe()
  return me.data ? me.data.role !== 'viewer' : false
}

function Shell() {
  const [opened, { toggle, close }] = useDisclosure()
  const nav = useNavigate()
  const loc = useLocation()
  const me = useMe()
  const { setColorScheme } = useMantineColorScheme()
  const scheme = useComputedColorScheme('light')

  if (me.data?.must_change_password) return <ForcePasswordChange email={me.data.email} />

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
                onClick={() => {
                  setToken(null)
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
        {NAV.map((n) => (
          <NavLink
            key={n.to}
            label={n.label}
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
          <Route path="/dostawcy" element={<Suppliers />} />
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
  return getToken() ? <Shell /> : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/*" element={<RequireAuth />} />
    </Routes>
  )
}
