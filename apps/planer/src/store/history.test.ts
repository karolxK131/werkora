import { describe, expect, it } from 'vitest'
import { emptyHistory, execute, redo, undo } from './history'

describe('historia cofania', () => {
  it('cofa i ponawia zmianę', () => {
    const s0 = { a: 1, list: [1] }
    const r1 = execute(s0, emptyHistory(), 'zmiana', (d) => {
      d.a = 2
      d.list.push(2)
    })
    expect(r1.state).toEqual({ a: 2, list: [1, 2] })
    const u = undo(r1.state, r1.history)
    expect(u.state).toEqual(s0)
    const r = redo(u.state, u.history)
    expect(r.state).toEqual({ a: 2, list: [1, 2] })
  })

  it('nie zapisuje pustych zmian', () => {
    const r = execute({ a: 1 }, emptyHistory(), 'nic', () => {})
    expect(r.changed).toBe(false)
    expect(r.history.past).toHaveLength(0)
  })

  it('scala zmiany z tym samym kluczem w oknie czasu', () => {
    let s = { t: '' }
    let h = emptyHistory()
    for (const [i, ch] of ['a', 'b', 'c'].entries()) {
      const r = execute(s, h, 'pisanie', (d) => void (d.t += ch), 'field', 1000 + i * 100)
      s = r.state
      h = r.history
    }
    expect(h.past).toHaveLength(1)
    expect(undo(s, h).state).toEqual({ t: '' })
  })

  it('nowa zmiana czyści przyszłość', () => {
    const r1 = execute({ a: 1 }, emptyHistory(), 'x', (d) => void (d.a = 2))
    const u = undo(r1.state, r1.history)
    const r2 = execute(u.state, u.history, 'y', (d) => void (d.a = 3))
    expect(r2.history.future).toHaveLength(0)
  })
})
