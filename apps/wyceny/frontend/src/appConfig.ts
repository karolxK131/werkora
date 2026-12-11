import { useQuery } from '@tanstack/react-query'
import { api } from './api'

// Rynki, waluty i języki dostępne w tej instalacji (E1-07, ENABLED_MARKETS po stronie serwera).
// Rynek DE i EUR są domyślnie wyłączone; dane DE zostają w bazie i są widoczne tam, gdzie już istnieją.
export type AppConfig = { enabled_markets: string[]; currencies: string[]; offer_languages: string[]; report_currency: string }

export const DEFAULT_CONFIG: AppConfig = { enabled_markets: ['PL'], currencies: ['PLN'], offer_languages: ['pl'], report_currency: 'PLN' }

const MARKET_LABEL: Record<string, string> = { PL: 'Polska PLN', DE: 'Niemcy EUR' }
const LANGUAGE_LABEL: Record<string, string> = { pl: 'Polski', de: 'Niemiecki' }

export function useAppConfig(): AppConfig {
  const q = useQuery({ queryKey: ['app-config'], queryFn: () => api<AppConfig>('/app-config'), staleTime: 300_000 })
  return q.data || DEFAULT_CONFIG
}

// Lista opcji z dostępnych wartości plus bieżąca wartość rekordu (żeby istniejące dane EUR/DE były widoczne).
export function withCurrent(options: string[], current?: string | null): string[] {
  return current && !options.includes(current) ? [...options, current] : options
}

export function marketOptions(cfg: AppConfig, current?: string | null) {
  return withCurrent(cfg.enabled_markets, current).map((m) => ({ value: m, label: MARKET_LABEL[m] || m }))
}

export function languageOptions(cfg: AppConfig, current?: string | null) {
  return withCurrent(cfg.offer_languages, current).map((l) => ({ value: l, label: LANGUAGE_LABEL[l] || l }))
}
