import { beforeEach, describe, expect, it } from 'vitest'
import { DEFAULT_FAVORITES, FAVORITES_KEY, FAVORITES_MAX, useFavorites } from './favorites'
import { createEditorStore, getEditorStore, setEditorStore } from '../store/editor'
import { pickFavorite } from './favorites'
import { allSymbols } from '../symbols/library'

const st = () => useFavorites.getState()

describe('ulubione symbole', () => {
  beforeEach(() => {
    localStorage.clear()
    st().reload()
  })

  it('bez zapisanej listy zaczyna od domyślnych, istniejących symboli', () => {
    expect(st().ids).toEqual(DEFAULT_FAVORITES)
  })

  it('dodaje, usuwa i zapisuje listę w przeglądarce', () => {
    st().add('pn.a.mcb')
    expect(st().ids.at(-1)).toBe('pn.a.mcb')
    st().remove('el.gn.1')
    expect(st().has('el.gn.1')).toBe(false)
    expect(JSON.parse(localStorage.getItem(FAVORITES_KEY)!)).toEqual(st().ids)
    st().reload()
    expect(st().ids).toContain('pn.a.mcb')
  })

  it('pusta lista zostaje pusta po ponownym wczytaniu (nie wracają domyślne)', () => {
    for (const id of [...st().ids]) st().remove(id)
    st().reload()
    expect(st().ids).toEqual([])
  })

  it('add na pozycji przenosi istniejący symbol zamiast go dublować', () => {
    st().add('el.o.wyp', 0)
    expect(st().ids[0]).toBe('el.o.wyp')
    expect(st().ids.filter((x) => x === 'el.o.wyp')).toHaveLength(1)
  })

  it('toggle, pomija nieznane id i pilnuje limitu', () => {
    st().toggle('pn.o.na')
    expect(st().has('pn.o.na')).toBe(true)
    st().toggle('pn.o.na')
    expect(st().has('pn.o.na')).toBe(false)
    st().add('nie-ma-takiego')
    expect(st().has('nie-ma-takiego')).toBe(false)
    for (const s of allSymbols()) st().add(s.id)
    expect(st().ids.length).toBe(FAVORITES_MAX)
  })

  it('odrzuca uszkodzony zapis i nieistniejące symbole', () => {
    localStorage.setItem(FAVORITES_KEY, JSON.stringify(['el.gn.1', 'stary-symbol', 'el.gn.1', 5]))
    st().reload()
    expect(st().ids).toEqual(['el.gn.1'])
    localStorage.setItem(FAVORITES_KEY, '{zepsute')
    st().reload()
    expect(st().ids).toEqual([])
  })

  it('kliknięcie ulubionego włącza wstawianie, ponowne – wraca do zaznaczania', () => {
    setEditorStore(createEditorStore(async () => { throw new Error('bez PDF w teście') }))
    pickFavorite('el.gn.2')
    expect(getEditorStore().getState().tool).toBe('place')
    expect(getEditorStore().getState().activeSymbolId).toBe('el.gn.2')
    pickFavorite('el.gn.2')
    expect(getEditorStore().getState().tool).toBe('select')
  })
})
