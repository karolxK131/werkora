import { describe, expect, it } from 'vitest'
import { monthGrid, moveTarget, type Task } from './tasks'

const t = (id: number, status: string, position: number) => ({ id, status, position }) as Task

describe('moveTarget', () => {
  const tasks = [t(1, 'todo', 0), t(2, 'todo', 1), t(3, 'todo', 2), t(4, 'done', 0)]
  it('upuszczenie na kartę wstawia przed nią', () => {
    expect(moveTarget(tasks, 'todo', 1, 3)).toEqual({ status: 'todo', position: 0 })
    expect(moveTarget(tasks, 'done', 4, 2)).toEqual({ status: 'done', position: 0 })
  })
  it('upuszczenie na kolumnę dodaje na koniec (bez przenoszonej karty)', () => {
    expect(moveTarget(tasks, 'todo', null, 1)).toEqual({ status: 'todo', position: 2 })
    expect(moveTarget(tasks, 'review', null, 1)).toEqual({ status: 'review', position: 0 })
  })
})

describe('monthGrid', () => {
  it('pełne tygodnie od poniedziałku do niedzieli', () => {
    const g = monthGrid('2026-12')                 // 1.12.2026 to wtorek, 31.12 czwartek
    expect(g[0]).toBe('2026-11-30')
    expect(g[g.length - 1]).toBe('2027-01-03')
    expect(g.length % 7).toBe(0)
  })
})
