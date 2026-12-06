import { fireEvent, screen, waitFor } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { renderApp } from '../test/render'
import MyTimesheet from './MyTimesheet'

const WEEK = '2026-11-23'
const calendar = Array.from({ length: 7 }, (_, i) => ({
  work_date: `2026-11-${23 + i}`,
  holiday: null,
  employed: true,
  scheduled: i < 5,
  start_time: i < 5 ? '07:00:00' : null,
  end_time: i < 5 ? '15:00:00' : null,
  break_minutes: 0,
}))
const empty = {
  id: null, employee_id: 1, employee_name: 'Jan', week_start: WEEK, status: 'draft', version: 0, total_minutes: 0,
  night_minutes: 0, employee_comment: null, rejection_reason: null, rejection_type: null, submitted_at: null,
  approved_at: null, approved_by: null, contract_type: 'UOP', days: [], calendar, warnings: [], revisions: [],
  can_edit: true, can_approve: false,
}

function mockApi(sheet: object) {
  document.cookie = 'kadry_csrf=x; path=/'
  const puts: any[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = url.replace('/api/v1', '')
    let body: any = []
    if (path === `/me/timesheets/${WEEK}` && init?.method === 'PUT') {
      const b = JSON.parse(String(init.body))
      puts.push(b)
      body = { ...sheet, version: b.version + 1, days: b.days.map((d: any) => ({ ...d, worked_minutes: 480, night_minutes: 0, overtime_minutes: 0 })), total_minutes: 480 * b.days.length }
    } else if (path === `/me/timesheets/${WEEK}`) body = sheet
    return new Response(JSON.stringify(body), { headers: { 'content-type': 'application/json' } })
  }))
  return puts
}

const page = () => (
  <Routes>
    <Route path="/karta/:week" element={<MyTimesheet />} />
  </Routes>
)

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
  document.cookie = 'kadry_csrf=; Max-Age=0; path=/'
})

describe('MyTimesheet', () => {
  it('wypełnia tydzień wg harmonogramu i zapisuje automatycznie', async () => {
    const puts = mockApi(empty)
    renderApp(page(), `/karta/${WEEK}`)
    await waitFor(() => expect(screen.getByText('Wypełnij wg harmonogramu')).toBeTruthy())
    fireEvent.click(screen.getByText('Wypełnij wg harmonogramu'))
    expect(screen.getByText('40:00 h')).toBeTruthy()
    await waitFor(() => expect(puts.length).toBe(1), { timeout: 3000 })
    expect(puts[0].version).toBe(0)
    expect(puts[0].days).toHaveLength(5)
    expect(puts[0].days[0]).toMatchObject({ day_type: 'work', start_time: '07:00', end_time: '15:00' })
    await waitFor(() => expect(screen.getByTestId('save-state').textContent).toBe('Zapisano'))
  })

  it('karta zwrócona pokazuje powód, zatwierdzona jest tylko do odczytu', async () => {
    mockApi({ ...empty, id: 5, status: 'rejected', version: 3, rejection_reason: 'Brak środy', rejection_type: 'rejected' })
    const r = renderApp(page(), `/karta/${WEEK}`)
    await waitFor(() => expect(screen.getByText('Brak środy')).toBeTruthy())
    r.unmount()
    vi.unstubAllGlobals()
    mockApi({ ...empty, id: 5, status: 'approved', version: 4, can_edit: false, approved_by: 'Kierownik' })
    renderApp(page(), `/karta/${WEEK}`)
    await waitFor(() => expect(screen.getByText(/Zmiany wprowadza przełożony/)).toBeTruthy())
    expect(screen.queryByText('Wyślij do zatwierdzenia')).toBeNull()
  })
})
