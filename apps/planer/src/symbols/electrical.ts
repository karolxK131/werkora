import type { CountAs, Primitive, SymbolCategory, SymbolDef } from './types'
import { circle, dome, line, poly, polar, rect } from './draw'

/*
 * Biblioteka symboli instalacji elektrycznych.
 * Konwencja: oparta o PN-EN 60617-11 (symbole na planach instalacyjnych) i praktykę polskich projektów.
 * Symbole ścienne: punkt wstawienia (0,0) leży na licu ściany, symbol rysowany jest w stronę -y (do pomieszczenia).
 * Wymiary w mm na wydruku przy skali 1. Opis konwencji: docs/SYMBOLS.md.
 */

export const ELECTRICAL_CATEGORIES: SymbolCategory[] = [
  { id: 'gniazda', name: 'Gniazda', trade: 'electrical' },
  { id: 'laczniki', name: 'Łączniki', trade: 'electrical' },
  { id: 'oswietlenie', name: 'Oświetlenie', trade: 'electrical' },
  { id: 'rozdzielnice', name: 'Rozdzielnice i zasilanie', trade: 'electrical' },
  { id: 'urzadzenia', name: 'Punkty zasilania urządzeń', trade: 'electrical' },
  { id: 'czujniki', name: 'Czujniki i sterowanie', trade: 'electrical' },
  { id: 'wentylacja', name: 'Wentylatory', trade: 'electrical' },
  { id: 'teletechnika', name: 'Teletechnika', trade: 'electrical' },
]

const S = (d: string, fill: 'none' | 'solid' = 'none', w?: number): Primitive => ({ k: 'path', d, fill, w })
const T = (x: number, y: number, text: string, size = 1.4, anchor: 'start' | 'middle' | 'end' = 'middle', bold = false): Primitive => ({ k: 'text', x, y, text, size, anchor, bold })

interface Spec {
  id: string
  category: string
  name: string
  keywords?: string[]
  countAs: CountAs
  body: Primitive[]
  bounds: [number, number, number, number]
  wall: boolean
  port?: [number, number]
  defaults?: SymbolDef['defaults']
  legend?: string
}
const def = (s: Spec): SymbolDef => ({ trade: 'electrical', keywords: [], defaults: {}, ...s })

// ---------- Gniazda ----------
const socketStem = (len = 1) => S(line(0, 0, 0, -len))
const socketDome = (fill: 'none' | 'solid' = 'none', y = -1) => S(dome(0, y, 2), fill)
const pe = (y = -3.6) => S(line(-2, y, 2, y))
const multi = (n: number) => T(0, -4.4, String(n), 1.6, 'middle', true)
const SOCKET_BOUNDS: [number, number, number, number] = [-2.2, -4.2, 2.2, 0.2]
const SOCKET_MULTI_BOUNDS: [number, number, number, number] = [-2.2, -6, 2.2, 0.2]
const outletDefaults = { mountingHeightCm: 30, modules: 1, supply: '230 V' }

const sockets: SymbolDef[] = [
  def({ id: 'el.gn.1', category: 'gniazda', name: 'Gniazdo pojedyncze z uziemieniem', keywords: ['gniazdo', 'wtyczkowe', 'pe', '230'], countAs: 'outlet', body: [socketStem(), socketDome(), pe()], bounds: SOCKET_BOUNDS, wall: true, defaults: outletDefaults }),
  def({ id: 'el.gn.2', category: 'gniazda', name: 'Gniazdo podwójne z uziemieniem', keywords: ['gniazdo', 'podwójne', '2x'], countAs: 'outlet', body: [socketStem(), socketDome(), pe(), multi(2)], bounds: SOCKET_MULTI_BOUNDS, wall: true, defaults: { ...outletDefaults, modules: 2 } }),
  def({ id: 'el.gn.3', category: 'gniazda', name: 'Gniazdo potrójne z uziemieniem', keywords: ['gniazdo', 'potrójne', '3x'], countAs: 'outlet', body: [socketStem(), socketDome(), pe(), multi(3)], bounds: SOCKET_MULTI_BOUNDS, wall: true, defaults: { ...outletDefaults, modules: 3 } }),
  def({ id: 'el.gn.1-bez', category: 'gniazda', name: 'Gniazdo pojedyncze bez uziemienia', keywords: ['gniazdo', 'bez pe'], countAs: 'outlet', body: [socketStem(), socketDome()], bounds: [-2.2, -3.2, 2.2, 0.2], wall: true, defaults: outletDefaults }),
  def({ id: 'el.gn.1-ip', category: 'gniazda', name: 'Gniazdo hermetyczne IP44 z uziemieniem', keywords: ['gniazdo', 'hermetyczne', 'ip44', 'łazienka', 'zewnętrzne'], countAs: 'outlet', body: [socketStem(), socketDome('solid'), pe()], bounds: SOCKET_BOUNDS, wall: true, defaults: { ...outletDefaults, supply: '230 V IP44' } }),
  def({ id: 'el.gn.2-ip', category: 'gniazda', name: 'Gniazdo podwójne hermetyczne IP44', keywords: ['gniazdo', 'hermetyczne', 'podwójne', 'ip44'], countAs: 'outlet', body: [socketStem(), socketDome('solid'), pe(), multi(2)], bounds: SOCKET_MULTI_BOUNDS, wall: true, defaults: { ...outletDefaults, modules: 2, supply: '230 V IP44' } }),
  def({
    id: 'el.gn.400', category: 'gniazda', name: 'Gniazdo siłowe 3-fazowe 400 V', keywords: ['gniazdo', 'siłowe', '400', 'trójfazowe', '3f'], countAs: 'outlet',
    body: [S(line(0, 0, 0, -2)), S(dome(0, -2, 2)), pe(-4.6), S(line(-0.8, -0.3, 0.8, -0.9)), S(line(-0.8, -0.9, 0.8, -1.5)), S(line(-0.8, -1.5, 0.8, -2.1))],
    bounds: [-2.2, -5.2, 2.2, 0.2], wall: true, defaults: { mountingHeightCm: 110, modules: 1, supply: '400 V 16 A' },
  }),
  def({ id: 'el.gn.usb', category: 'gniazda', name: 'Gniazdo z ładowarką USB', keywords: ['gniazdo', 'usb', 'ładowarka'], countAs: 'outlet', body: [socketStem(), socketDome(), pe(), T(3, -1.6, 'USB', 1.1, 'start')], bounds: [-2.2, -4.2, 5.6, 0.2], wall: true, defaults: outletDefaults }),
  def({ id: 'el.gn.lacznik', category: 'gniazda', name: 'Gniazdo z łącznikiem', keywords: ['gniazdo', 'wyłącznik', 'łącznik'], countAs: 'outlet', body: [socketStem(), socketDome(), pe(), S(line(1.4, -2.5, 3.2, -4.6)), S(line(3.2, -4.6, 3.9, -4)) ], bounds: [-2.2, -4.8, 4.1, 0.2], wall: true, defaults: outletDefaults }),
]

// ---------- Łączniki ----------
const SW_C: [number, number] = [0, -1.6]
const swCircle = (fill: 'none' | 'solid' = 'none') => S(circle(SW_C[0], SW_C[1], 0.85), fill)
function lever(angle: number, len = 3.2, ticks = 1, tickDir = 1): Primitive[] {
  const start = polar(SW_C[0], SW_C[1], angle, 0.85)
  const end = polar(SW_C[0], SW_C[1], angle, len)
  const out: Primitive[] = [S(line(start[0], start[1], end[0], end[1]))]
  for (let i = 0; i < ticks; i++) {
    const base = polar(SW_C[0], SW_C[1], angle, len - i * 0.75)
    const tip = polar(base[0], base[1], angle + 90 * tickDir, 0.9)
    out.push(S(line(base[0], base[1], tip[0], tip[1])))
  }
  return out
}
const SW_BOUNDS: [number, number, number, number] = [-1.2, -4.8, 2.6, 0.2]
const switchDefaults = { mountingHeightCm: 110, modules: 1 }

const switches: SymbolDef[] = [
  def({ id: 'el.l.1', category: 'laczniki', name: 'Łącznik jednobiegunowy', keywords: ['włącznik', 'łącznik', 'pojedynczy', 'jednobiegunowy'], countAs: 'switch', body: [swCircle(), ...lever(-60)], bounds: SW_BOUNDS, wall: true, port: SW_C, defaults: switchDefaults }),
  def({ id: 'el.l.2', category: 'laczniki', name: 'Łącznik świecznikowy (podwójny)', keywords: ['włącznik', 'podwójny', 'świecznikowy', '2 klawisze'], countAs: 'switch', body: [swCircle(), ...lever(-60, 3.2, 2)], bounds: SW_BOUNDS, wall: true, port: SW_C, defaults: switchDefaults }),
  def({ id: 'el.l.2b', category: 'laczniki', name: 'Łącznik dwubiegunowy', keywords: ['włącznik', 'dwubiegunowy'], countAs: 'switch', body: [swCircle(), ...lever(-60), S(line(...polar(0, -1.6, -60, 2.2), ...polar(...polar(0, -1.6, -60, 2.2), 30, 0.9)))], bounds: SW_BOUNDS, wall: true, port: SW_C, defaults: switchDefaults }),
  def({ id: 'el.l.sch', category: 'laczniki', name: 'Łącznik schodowy (dwudrożny)', keywords: ['włącznik', 'schodowy', 'dwudrożny', 'korytarz'], countAs: 'switch', body: [swCircle(), ...lever(-40, 3), ...lever(140, 2.2, 1, 1)], bounds: [-2.4, -4.2, 2.8, 0.2], wall: true, port: SW_C, defaults: switchDefaults }),
  def({ id: 'el.l.krz', category: 'laczniki', name: 'Łącznik krzyżowy (pośredni)', keywords: ['włącznik', 'krzyżowy', 'pośredni'], countAs: 'switch', body: [swCircle(), ...lever(-40, 3), ...lever(140, 2.2), ...lever(-140, 3, 1, -1), ...lever(40, 2.2, 1, -1)], bounds: [-3, -4.2, 3, 0.2], wall: true, port: SW_C, defaults: switchDefaults }),
  def({ id: 'el.l.dim', category: 'laczniki', name: 'Ściemniacz', keywords: ['ściemniacz', 'dimmer', 'regulator'], countAs: 'switch', body: [swCircle(), ...lever(-60), S(line(-1.6, -0.4, 1.4, -3)), S(poly([[1.4, -3], [0.55, -2.75], [1.1, -2.2]], true), 'solid')], bounds: SW_BOUNDS, wall: true, port: SW_C, defaults: switchDefaults }),
  def({ id: 'el.l.prz', category: 'laczniki', name: 'Przycisk (monostabilny)', keywords: ['przycisk', 'dzwonkowy', 'monostabilny', 'impulsowy'], countAs: 'switch', body: [S(circle(0, -1.6, 1.1)), S(circle(0, -1.6, 0.4), 'solid')], bounds: [-1.3, -2.9, 1.3, 0.2], wall: true, port: SW_C, defaults: switchDefaults }),
  def({ id: 'el.l.zal', category: 'laczniki', name: 'Łącznik żaluzjowy / roletowy', keywords: ['żaluzje', 'rolety', 'roletowy'], countAs: 'switch', body: [swCircle(), S(poly([[1.6, -2.1], [2.4, -2.1], [2, -2.9]], true), 'solid'), S(poly([[1.6, -1.1], [2.4, -1.1], [2, -0.3]], true), 'solid')], bounds: [-1.1, -3.1, 2.6, 0.2], wall: true, port: SW_C, defaults: switchDefaults }),
  def({ id: 'el.l.1-ip', category: 'laczniki', name: 'Łącznik jednobiegunowy hermetyczny', keywords: ['włącznik', 'hermetyczny', 'ip44'], countAs: 'switch', body: [swCircle('solid'), ...lever(-60)], bounds: SW_BOUNDS, wall: true, port: SW_C, defaults: switchDefaults }),
]

// ---------- Oświetlenie ----------
const X = (cx: number, cy: number, r: number) => [S(line(cx - r, cy - r, cx + r, cy + r)), S(line(cx - r, cy + r, cx + r, cy - r))]
const lightDefaults = { mountingHeightCm: 260 }
const lights: SymbolDef[] = [
  def({ id: 'el.o.wyp', category: 'oswietlenie', name: 'Wypust oświetleniowy sufitowy', keywords: ['wypust', 'sufitowy', 'punkt świetlny', 'oświetlenie'], countAs: 'light', body: X(0, 0, 1.6), bounds: [-1.8, -1.8, 1.8, 1.8], wall: false, defaults: lightDefaults }),
  def({ id: 'el.o.kinkiet', category: 'oswietlenie', name: 'Wypust ścienny (kinkiet)', keywords: ['kinkiet', 'ścienny', 'wypust'], countAs: 'light', body: [S(line(0, 0, 0, -1)), ...X(0, -2.6, 1.6)], bounds: [-1.8, -4.4, 1.8, 0.2], wall: true, port: [0, -2.6], defaults: { mountingHeightCm: 200 } }),
  def({ id: 'el.o.oprawa', category: 'oswietlenie', name: 'Oprawa oświetleniowa (ogólnie)', keywords: ['oprawa', 'lampa', 'żyrandol', 'oświetlenie'], countAs: 'light', body: [S(circle(0, 0, 2.2)), ...X(0, 0, 1.55)], bounds: [-2.3, -2.3, 2.3, 2.3], wall: false, defaults: lightDefaults }),
  def({ id: 'el.o.downlight', category: 'oswietlenie', name: 'Oprawa wpuszczana (downlight, oczko)', keywords: ['oczko', 'downlight', 'wpuszczana', 'halogen', 'led'], countAs: 'light', body: [S(circle(0, 0, 1.4)), S(circle(0, 0, 0.5), 'solid')], bounds: [-1.5, -1.5, 1.5, 1.5], wall: false, defaults: lightDefaults }),
  def({ id: 'el.o.panel', category: 'oswietlenie', name: 'Panel LED / oprawa kwadratowa', keywords: ['panel', 'led', 'rastrowa', 'kwadratowa'], countAs: 'light', body: [S(rect(-3, -3, 6, 6)), ...X(0, 0, 3)], bounds: [-3.1, -3.1, 3.1, 3.1], wall: false, defaults: lightDefaults }),
  def({ id: 'el.o.liniowa', category: 'oswietlenie', name: 'Oprawa liniowa (świetlówkowa / LED)', keywords: ['liniowa', 'świetlówka', 'belka', 'led'], countAs: 'light', body: [S(rect(-4.5, -0.6, 9, 1.2)), S(line(-4.5, -1.4, -4.5, 1.4)), S(line(4.5, -1.4, 4.5, 1.4))], bounds: [-4.7, -1.5, 4.7, 1.5], wall: false, defaults: lightDefaults }),
  def({ id: 'el.o.tasma', category: 'oswietlenie', name: 'Taśma LED', keywords: ['taśma', 'led', 'listwa', 'podświetlenie'], countAs: 'light', body: [S('M-5 0L5 0', 'none', 0.5), S(circle(-3, 0, 0.35), 'solid'), S(circle(0, 0, 0.35), 'solid'), S(circle(3, 0, 0.35), 'solid'), T(0, -1, 'LED', 1.1)], bounds: [-5.1, -2, 5.1, 0.5], wall: false, defaults: lightDefaults }),
  def({ id: 'el.o.awaryjna', category: 'oswietlenie', name: 'Oprawa oświetlenia awaryjnego', keywords: ['awaryjna', 'ewakuacyjna', 'aw'], countAs: 'light', body: [S(circle(0, 0, 2.2)), ...X(0, 0, 1.55), S(circle(0, 0, 0.6), 'solid'), T(0, 3.9, 'AW', 1.2)], bounds: [-2.3, -2.3, 2.3, 4.2], wall: false, defaults: lightDefaults }),
  def({ id: 'el.o.zew', category: 'oswietlenie', name: 'Oprawa zewnętrzna (IP)', keywords: ['zewnętrzna', 'elewacyjna', 'ogrodowa', 'ip'], countAs: 'light', body: [S(circle(0, -2.6, 2.2)), S('M-2.2 -2.6A2.2 2.2 0 0 1 2.2 -2.6Z', 'solid'), ...X(0, -2.6, 1.55), S(line(0, 0, 0, -0.4))], bounds: [-2.3, -4.9, 2.3, 0.2], wall: true, port: [0, -2.6], defaults: { mountingHeightCm: 200 } }),
]

// ---------- Rozdzielnice i zasilanie ----------
const boards: SymbolDef[] = [
  def({ id: 'el.r.rg', category: 'rozdzielnice', name: 'Rozdzielnica główna', keywords: ['rozdzielnica', 'rg', 'tablica', 'skrzynka'], countAs: 'board', body: [S(rect(-4, -4, 8, 4)), S(poly([[-4, 0], [4, -4], [4, 0]], true), 'solid')], bounds: [-4.1, -4.1, 4.1, 0.1], wall: true, port: [0, -2], defaults: { mountingHeightCm: 150, supply: '400 V' } }),
  def({ id: 'el.r.rp', category: 'rozdzielnice', name: 'Rozdzielnica piętrowa / podrozdzielnia', keywords: ['rozdzielnica', 'piętrowa', 'podrozdzielnia', 'tablica'], countAs: 'board', body: [S(rect(-3.5, -3.5, 7, 3.5)), S(poly([[-3.5, 0], [3.5, -3.5], [3.5, 0]], true), 'solid'), S(line(-3.5, -3.5, 3.5, 0))], bounds: [-3.6, -3.6, 3.6, 0.1], wall: true, port: [0, -1.75], defaults: { mountingHeightCm: 150 } }),
  def({ id: 'el.r.licznik', category: 'rozdzielnice', name: 'Układ pomiarowy (licznik)', keywords: ['licznik', 'kwh', 'pomiar', 'złącze'], countAs: 'board', body: [S(rect(-3, -3.6, 6, 3.6)), T(0, -1.3, 'kWh', 1.4)], bounds: [-3.1, -3.7, 3.1, 0.1], wall: true, port: [0, -1.8], defaults: { mountingHeightCm: 150 } }),
  def({ id: 'el.r.zk', category: 'rozdzielnice', name: 'Złącze kablowe / przyłącze', keywords: ['złącze', 'zk', 'przyłącze', 'zasilanie'], countAs: 'board', body: [S(rect(-3, -3.6, 6, 3.6)), T(0, -1.3, 'ZK', 1.5, 'middle', true)], bounds: [-3.1, -3.7, 3.1, 0.1], wall: true, port: [0, -1.8], defaults: {} }),
  def({ id: 'el.r.puszka', category: 'rozdzielnice', name: 'Puszka rozgałęźna', keywords: ['puszka', 'rozgałęźna', 'połączeniowa'], countAs: 'device', body: [S(circle(0, 0, 1.2)), S(circle(0, 0, 0.35), 'solid')], bounds: [-1.3, -1.3, 1.3, 1.3], wall: false, defaults: {} }),
]

// ---------- Punkty zasilania urządzeń ----------
function devicePoint(id: string, name: string, label: string, keywords: string[], supply: string, mountingHeightCm?: number): SymbolDef {
  return def({
    id, category: 'urzadzenia', name, keywords: ['zasilanie', 'punkt', 'urządzenie', ...keywords], countAs: 'device',
    body: [S(line(0, 0, 0, -0.8)), S(rect(-1.9, -4.6, 3.8, 3.8)), T(0, -2.25, label, label.length > 2 ? 1.05 : 1.35, 'middle', true)],
    bounds: [-2, -4.7, 2, 0.1], wall: true, port: [0, -2.7], defaults: { supply, mountingHeightCm },
  })
}
const devices: SymbolDef[] = [
  def({ id: 'el.u.ogolny', category: 'urzadzenia', name: 'Punkt zasilania urządzenia (ogólny)', keywords: ['zasilanie', 'punkt', 'wypust', 'urządzenie'], countAs: 'device', body: [S(line(0, 0, 0, -0.8)), S(rect(-1.9, -4.6, 3.8, 3.8)), S(circle(0, -2.7, 0.55), 'solid')], bounds: [-2, -4.7, 2, 0.1], wall: true, port: [0, -2.7], defaults: { supply: '230 V' } }),
  devicePoint('el.u.plyta', 'Płyta indukcyjna', 'PI', ['płyta', 'indukcja', 'kuchenka', '400'], '400 V', 10),
  devicePoint('el.u.piekarnik', 'Piekarnik', 'PK', ['piekarnik'], '230 V', 50),
  devicePoint('el.u.zmywarka', 'Zmywarka', 'ZM', ['zmywarka'], '230 V', 30),
  devicePoint('el.u.pralka', 'Pralka / suszarka', 'PR', ['pralka', 'suszarka'], '230 V', 110),
  devicePoint('el.u.bojler', 'Podgrzewacz wody (bojler)', 'B', ['bojler', 'podgrzewacz', 'ciepła woda'], '230 V', 180),
  devicePoint('el.u.klima', 'Klimatyzacja / pompa ciepła', 'KL', ['klimatyzacja', 'pompa ciepła', 'split'], '230 V', 220),
  devicePoint('el.u.ev', 'Ładowarka samochodu (EV)', 'EV', ['ładowarka', 'samochód', 'wallbox'], '400 V', 120),
  devicePoint('el.u.brama', 'Napęd bramy / rolet', 'M', ['brama', 'napęd', 'roleta', 'silnik'], '230 V'),
  devicePoint('el.u.ogrz', 'Ogrzewanie elektryczne / mata', 'OG', ['ogrzewanie', 'mata', 'grzejnik'], '230 V', 30),
]

// ---------- Czujniki i sterowanie ----------
function sensor(id: string, name: string, label: string, keywords: string[], wall = false): SymbolDef {
  const cy = wall ? -2 : 0
  return def({
    id, category: 'czujniki', name, keywords: ['czujnik', ...keywords], countAs: 'sensor',
    body: [...(wall ? [S(line(0, 0, 0, -0.2))] : []), S(circle(0, cy, 1.8)), T(0, cy + 0.5, label, label.length > 2 ? 1.0 : 1.3, 'middle', true)],
    bounds: [-1.9, cy - 1.9, 1.9, cy + 1.9], wall, port: [0, cy], defaults: { mountingHeightCm: wall ? 220 : undefined },
  })
}
const sensors: SymbolDef[] = [
  def({ id: 'el.c.pir', category: 'czujniki', name: 'Czujnik ruchu (PIR)', keywords: ['czujnik', 'ruchu', 'pir', 'obecności'], countAs: 'sensor', body: [S(dome(0, -0.3, 2.2)), S('M-1.2 -1.2A1.6 1.6 0 0 1 1.2 -1.2'), S('M-0.6 -0.8A0.8 0.8 0 0 1 0.6 -0.8'), T(0, -3.2, 'PIR', 1, 'middle', true)], bounds: [-2.3, -4.2, 2.3, 0.1], wall: true, port: [0, -1.2], defaults: { mountingHeightCm: 220 } }),
  sensor('el.c.dym', 'Czujka dymu', 'S', ['dymu', 'pożarowa', 'dym']),
  sensor('el.c.co', 'Czujnik tlenku węgla (CO)', 'CO', ['co', 'czad', 'tlenek']),
  sensor('el.c.zal', 'Czujnik zalania', 'W', ['zalania', 'woda', 'wyciek']),
  sensor('el.c.term', 'Termostat / czujnik temperatury', 't°', ['termostat', 'temperatury', 'regulator'], true),
  sensor('el.c.zmierzch', 'Czujnik zmierzchowy', 'LX', ['zmierzchowy', 'światła', 'oświetlenia']),
  def({ id: 'el.c.panel', category: 'czujniki', name: 'Panel sterowania / automatyka (smart home)', keywords: ['panel', 'sterowanie', 'smart', 'automatyka', 'dotykowy'], countAs: 'sensor', body: [S(line(0, 0, 0, -0.5)), S(rect(-2.6, -4.3, 5.2, 3.8)), S(rect(-1.8, -3.6, 3.6, 2.4))], bounds: [-2.7, -4.4, 2.7, 0.1], wall: true, port: [0, -2.4], defaults: { mountingHeightCm: 140 } }),
]

// ---------- Wentylatory ----------
const prop = 'M0 0C0.9 -1.6 2 -0.5 0 0C-2 0.5 -0.9 1.6 0 0Z'
const fans: SymbolDef[] = [
  def({ id: 'el.w.sufit', category: 'wentylacja', name: 'Wentylator sufitowy / kanałowy', keywords: ['wentylator', 'wywiew', 'kanałowy', 'sufitowy'], countAs: 'device', body: [S(circle(0, 0, 2.2)), S(prop, 'solid')], bounds: [-2.3, -2.3, 2.3, 2.3], wall: false, defaults: { supply: '230 V' } }),
  def({ id: 'el.w.scienny', category: 'wentylacja', name: 'Wentylator ścienny (łazienkowy)', keywords: ['wentylator', 'łazienkowy', 'ścienny', 'wyciąg'], countAs: 'device', body: [S(line(0, 0, 0, -0.2)), S(circle(0, -2.4, 2.2)), S('M0 -2.4C0.9 -4 2 -2.9 0 -2.4C-2 -1.9 -0.9 -0.8 0 -2.4Z', 'solid')], bounds: [-2.3, -4.7, 2.3, 0.1], wall: true, port: [0, -2.4], defaults: { supply: '230 V', mountingHeightCm: 220 } }),
  def({ id: 'el.w.okap', category: 'wentylacja', name: 'Okap kuchenny', keywords: ['okap', 'wyciąg', 'kuchnia'], countAs: 'device', body: [S(line(0, 0, 0, -0.5)), S(poly([[-3, -0.5], [3, -0.5], [1.4, -3.5], [-1.4, -3.5]], true)), T(0, -1.6, 'OK', 1.1, 'middle', true)], bounds: [-3.1, -3.6, 3.1, 0.1], wall: true, port: [0, -2], defaults: { supply: '230 V', mountingHeightCm: 200 } }),
]

// ---------- Teletechnika ----------
function teleOutlet(id: string, name: string, label: string, keywords: string[]): SymbolDef {
  return def({
    id, category: 'teletechnika', name, keywords: ['gniazdo', 'teletechnika', ...keywords], countAs: 'lowvoltage',
    body: [S(line(0, 0, 0, -0.8)), S(poly([[-2.2, -0.8], [2.2, -0.8], [0, -3.8]], true)), T(0, -4.4, label, 1.2, 'middle', true)],
    bounds: [-2.3, -5.4, 2.3, 0.1], wall: true, port: [0, -1.8], defaults: { mountingHeightCm: 30 },
  })
}
const tele: SymbolDef[] = [
  teleOutlet('el.t.lan', 'Gniazdo komputerowe RJ45', 'LAN', ['rj45', 'lan', 'internet', 'komputerowe', 'ethernet']),
  teleOutlet('el.t.lan2', 'Gniazdo komputerowe podwójne 2×RJ45', '2LAN', ['rj45', 'lan', 'podwójne']),
  teleOutlet('el.t.tv', 'Gniazdo antenowe RTV', 'TV', ['tv', 'antenowe', 'rtv', 'telewizja']),
  teleOutlet('el.t.sat', 'Gniazdo RTV-SAT', 'SAT', ['sat', 'satelitarne']),
  def({ id: 'el.t.dzwonek', category: 'teletechnika', name: 'Dzwonek / gong', keywords: ['dzwonek', 'gong'], countAs: 'lowvoltage', body: [S(line(-2, -0.6, 2, -0.6)), S(dome(0, -0.6, 1.8, false)), S(line(0, -2.4, 0, -3))], bounds: [-2.1, -3.1, 2.1, 0.1], wall: true, port: [0, -1.4], defaults: { mountingHeightCm: 220 } }),
  def({ id: 'el.t.domofon', category: 'teletechnika', name: 'Unifon domofonu / wideodomofonu', keywords: ['domofon', 'wideodomofon', 'unifon'], countAs: 'lowvoltage', body: [S(line(0, 0, 0, -0.5)), S(rect(-2, -4.5, 4, 4)), T(0, -2, 'D', 1.6, 'middle', true)], bounds: [-2.1, -4.6, 2.1, 0.1], wall: true, port: [0, -2.5], defaults: { mountingHeightCm: 150 } }),
  def({ id: 'el.t.ap', category: 'teletechnika', name: 'Punkt dostępowy Wi-Fi', keywords: ['wifi', 'ap', 'access point', 'sieć'], countAs: 'lowvoltage', body: [S(circle(0, 0, 0.5), 'solid'), S('M-1.3 -1A1.7 1.7 0 0 1 1.3 -1'), S('M-2.2 -1.7A2.8 2.8 0 0 1 2.2 -1.7')], bounds: [-2.3, -2.9, 2.3, 0.6], wall: false, defaults: {} }),
  def({ id: 'el.t.alarm', category: 'teletechnika', name: 'Manipulator alarmu', keywords: ['alarm', 'manipulator', 'klawiatura', 'sswin'], countAs: 'lowvoltage', body: [S(line(0, 0, 0, -0.5)), S(rect(-2.2, -4.3, 4.4, 3.8)), T(0, -1.9, 'AL', 1.3, 'middle', true)], bounds: [-2.3, -4.4, 2.3, 0.1], wall: true, port: [0, -2.4], defaults: { mountingHeightCm: 150 } }),
]

export const ELECTRICAL_SYMBOLS: SymbolDef[] = [...sockets, ...switches, ...lights, ...boards, ...devices, ...sensors, ...fans, ...tele]
