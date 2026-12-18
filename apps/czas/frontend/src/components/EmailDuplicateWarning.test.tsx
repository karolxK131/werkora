import { screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { renderApp } from '../test/render'
import EmailDuplicateWarning from './EmailDuplicateWarning'

function mockApi(duplicates: { id: number; name: string; status: string }[]) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      calls.push(url)
      return new Response(JSON.stringify({ duplicates }), { headers: { 'content-type': 'application/json' } })
    }),
  )
  return calls
}

afterEach(() => vi.unstubAllGlobals())

describe('EmailDuplicateWarning', () => {
  it('ostrzega, gdy ten sam e-mail ma inna kartoteka (bez własnej)', async () => {
    const calls = mockApi([{ id: 3, name: 'Anna Nowak', status: 'active' }])
    renderApp(<EmailDuplicateWarning email=" Biuro@Firma.pl" excludeId={7} />)
    await waitFor(() => expect(screen.getByTestId('email-duplicate')).toBeTruthy())
    expect(screen.getByText('Anna Nowak').getAttribute('href')).toBe('/pracownicy/3')
    expect(calls[0]).toContain('/employees/email-check?email=biuro%40firma.pl&exclude_id=7')
  })

  it('nie pyta serwera o niepełny adres i nic nie pokazuje bez duplikatów', async () => {
    const calls = mockApi([])
    renderApp(<EmailDuplicateWarning email="biuro@fir" />)
    await new Promise((r) => setTimeout(r, 600))
    expect(calls).toHaveLength(0)
    expect(screen.queryByTestId('email-duplicate')).toBeNull()
  })
})
