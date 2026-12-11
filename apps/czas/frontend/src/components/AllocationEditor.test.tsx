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
