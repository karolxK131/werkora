import '@mantine/core/styles.css'
import '@mantine/notifications/styles.css'
import './styles.css'
import './werkora/werkora.css'

import { MantineProvider, localStorageColorSchemeManager } from '@mantine/core'
import { Notifications } from '@mantine/notifications'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App'
import { WERKORA } from './werkora/mode'
import { cssVariablesResolver, theme } from './theme'

if (WERKORA) document.documentElement.classList.add('werkora')

const queryClient = new QueryClient({ defaultOptions: { queries: { refetchOnWindowFocus: false, retry: 1 } } })

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <MantineProvider
      theme={theme}
      cssVariablesResolver={cssVariablesResolver}
      defaultColorScheme={WERKORA ? 'light' : 'auto'}
      // Werkora: jeden zapamiętany tryb dzienny/nocny dla wszystkich modułów (ta sama domena)
      colorSchemeManager={localStorageColorSchemeManager({ key: WERKORA ? 'werkora-theme' : 'kadry-theme' })}
    >
      <Notifications position="top-center" />
      <QueryClientProvider client={queryClient}>
        <BrowserRouter basename={import.meta.env.BASE_URL.replace(/\/$/, '')}>
          <App />
        </BrowserRouter>
      </QueryClientProvider>
    </MantineProvider>
  </StrictMode>,
)
