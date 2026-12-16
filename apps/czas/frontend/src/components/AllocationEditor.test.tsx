import { fireEvent, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { renderApp } from '../test/render'
import AllocationEditor from './AllocationEditor'

const projects = [{ id: 3, number: 'P-1', name: 'Hala A' }]

describe('AllocationEditor', () => {
  it('pierwszy wiersz to projekt z całym czasem dnia', () => {
    const onChange = vi.fn()
    renderApp(<AllocationEditor value={[]} worked={480} projects={projects} onChange={onChange} />)
    fireEvent.click(screen.getByText('Podziel na projekty'))
    expect(onChange).toHaveBeenCalledWith([{ category: 'project', project_id: 3, minutes: 480 }])
  })

  it('pokazuje nieprzypisany i nadmiarowy czas', () => {
    const r = renderApp(
      <AllocationEditor value={[{ category: 'project', project_id: 3, minutes: 300 }]} worked={480} projects={projects} onChange={() => {}} />,
    )
    expect(screen.getByText('nieprzypisane 3:00 h')).toBeTruthy()
    r.unmount()
    renderApp(<AllocationEditor value={[{ category: 'project', project_id: 3, minutes: 540 }]} worked={480} projects={projects} onChange={() => {}} />)
    expect(screen.queryByText(/za dużo/)).toBeTruthy()
  })
})

describe('AllocationEditor – pole godzin', () => {
  it('„7:30” wpisane znak po znaku daje 7,5 h (nie 24 h)', () => {
    const onChange = vi.fn()
    renderApp(
      <AllocationEditor value={[{ category: 'project', project_id: 3, minutes: 480 }]} worked={480} projects={projects} onChange={onChange} />,
    )
    const input = screen.getByLabelText('Godziny') as HTMLInputElement
    for (const v of ['7', '7:', '7:3', '7:30']) fireEvent.change(input, { target: { value: v } })
    fireEvent.blur(input)
    const last = onChange.mock.calls.at(-1)![0]
    expect(last[0].minutes).toBe(450)
    expect(onChange.mock.calls.every((c) => c[0][0].minutes <= 450)).toBe(true)
  })

  it('„7,5” daje 7,5 h, a „730” nie zamienia się po cichu na 24 h', () => {
    const onChange = vi.fn()
    renderApp(
      <AllocationEditor value={[{ category: 'project', project_id: 3, minutes: 480 }]} worked={480} projects={projects} onChange={onChange} />,
    )
    const input = screen.getByLabelText('Godziny') as HTMLInputElement
    fireEvent.change(input, { target: { value: '7,5' } })
    fireEvent.blur(input)
    expect(onChange).toHaveBeenLastCalledWith([{ category: 'project', project_id: 3, minutes: 450 }])
    onChange.mockClear()
    fireEvent.change(input, { target: { value: '730' } })
    fireEvent.blur(input)
    expect(onChange).not.toHaveBeenCalled()
    expect(screen.getByText(/maks\. 24 h/)).toBeTruthy()
  })
})
