import type { CountAs, Primitive, SymbolCategory, SymbolDef } from './types'
import { circle, dome, line, poly, polar, rect } from './draw'

/*
 * Symbole graficzne wg PN-EN 60617 (IEC 60617) – zestaw uzupełniający bibliotekę podstawową (electrical.ts).
 * Wszystkie symbole narysowane od nowa (własna geometria w mm), bez kopiowania grafik z tablic.
 * Zakres: przewody i połączenia, aparaty i zabezpieczenia, sprzęt instalacyjny, oświetlenie, odbiorniki,
 * sygnalizacja i pomiary, elementy, maszyny i przekształtniki. Symbole już obecne w bibliotece podstawowej
 * (np. gniazdo, łącznik jednobiegunowy, schodowy, krzyżowy, ściemniacz, wypust, kinkiet, wentylator) nie są powielane.
 * Symbole schematowe (aparaty, elementy) rysowane są poziomo: wyprowadzenia na osi x, punkt wstawienia = środek.
 */

const P = 'PN-EN 60617'
export const PNEN_CATEGORIES: SymbolCategory[] = [
  { id: 'pn-przewody', name: `${P}: przewody i połączenia`, trade: 'electrical' },
  { id: 'pn-aparaty', name: `${P}: aparaty i zabezpieczenia`, trade: 'electrical' },
  { id: 'pn-instalacyjne', name: `${P}: sprzęt instalacyjny`, trade: 'electrical' },
  { id: 'pn-oswietlenie', name: `${P}: oświetlenie`, trade: 'electrical' },
  { id: 'pn-odbiorniki', name: `${P}: odbiorniki`, trade: 'electrical' },
  { id: 'pn-pomiary', name: `${P}: sygnalizacja i pomiary`, trade: 'electrical' },
  { id: 'pn-elementy', name: `${P}: elementy i półprzewodniki`, trade: 'electrical' },
  { id: 'pn-maszyny', name: `${P}: maszyny i przekształtniki`, trade: 'electrical' },
]

const S = (d: string, fill: 'none' | 'solid' = 'none', w?: number): Primitive => ({ k: 'path', d, fill, w })
const T = (x: number, y: number, text: string, size = 1.4, anchor: 'start' | 'middle' | 'end' = 'middle', bold = false): Primitive => ({ k: 'text', x, y, text, size, anchor, bold })
type B = [number, number, number, number]

interface Spec {
  id: string
  category: string
  name: string
  keywords?: string[]
  countAs: CountAs
  body: Primitive[]
  bounds: B
  wall?: boolean
  port?: [number, number]
  defaults?: SymbolDef['defaults']
}
const def = (s: Spec): SymbolDef => ({ trade: 'electrical', defaults: {}, wall: false, ...s, keywords: ['pn-en 60617', 'iec 60617', ...(s.keywords ?? [])] })

/** Grot strzałki (wypełniony) na końcu odcinka (x1,y1)→(x2,y2). */
function arrow(x1: number, y1: number, x2: number, y2: number, size = 0.8): Primitive[] {
  const a = (Math.atan2(y2 - y1, x2 - x1) * 180) / Math.PI
  const l = polar(x2, y2, a + 180 - 22, size)
  const r = polar(x2, y2, a + 180 + 22, size)
  return [S(line(x1, y1, x2, y2)), S(poly([[x2, y2], l, r], true), 'solid')]
}
const X = (cx: number, cy: number, r: number) => [S(line(cx - r, cy - r, cx + r, cy + r)), S(line(cx - r, cy + r, cx + r, cy - r))]
/** Prostokąt obrócony wzdłuż odcinka (np. wkładka bezpiecznikowa na nożu łącznika). */
function bandAlong(x1: number, y1: number, x2: number, y2: number, half: number, t0: number, t1: number): string {
  const dx = x2 - x1, dy = y2 - y1
  const len = Math.hypot(dx, dy)
  const ux = dx / len, uy = dy / len, nx = -uy * half, ny = ux * half
  const p = (t: number, s: number): [number, number] => [x1 + dx * t + nx * s, y1 + dy * t + ny * s]
  return poly([p(t0, 1), p(t1, 1), p(t1, -1), p(t0, -1)], true)
}

// ---------- Przewody i połączenia ----------
const conductorTick = (x: number): Primitive => S(line(x - 0.5, 0.9, x + 0.5, -0.9))
/** końcówka znacznika: kółko (N), poprzeczka (PE) lub oba (PEN) */
function conductorMark(x: number, kind: 'N' | 'PE' | 'PEN'): Primitive[] {
  const out: Primitive[] = [conductorTick(x)]
  const end: [number, number] = [x + 0.5, -0.9]
  if (kind !== 'PE') out.push(S(circle(end[0] + 0.17, end[1] - 0.3, 0.34)))
  if (kind !== 'N') {
    // poprzeczka prostopadła do kreski, przy jej środku
    const m: [number, number] = [x + 0.25, -0.45]
    const p1 = polar(m[0], m[1], -60 + 90, 0.55)
    const p2 = polar(m[0], m[1], -60 - 90, 0.55)
    out.push(S(line(p1[0], p1[1], p2[0], p2[1])))
  }
  return out
}
const wireLine = (x0 = -3, x1 = 3) => S(line(x0, 0, x1, 0))
const W_BOUNDS: B = [-3.1, -1.7, 3.1, 1]
const earth = (y: number): Primitive[] => [S(line(0, y - 1.6, 0, y)), S(line(-1.6, y, 1.6, y)), S(line(-1.05, y + 0.6, 1.05, y + 0.6)), S(line(-0.5, y + 1.2, 0.5, y + 1.2))]

const wires: SymbolDef[] = [
  def({ id: 'pn.p.n', category: 'pn-przewody', name: 'Przewód neutralny N', keywords: ['przewód', 'neutralny', 'n', 'zero'], countAs: 'other', body: [wireLine(), ...conductorMark(0, 'N')], bounds: W_BOUNDS }),
  def({ id: 'pn.p.pe', category: 'pn-przewody', name: 'Przewód ochronny PE', keywords: ['przewód', 'ochronny', 'pe', 'uziemiający'], countAs: 'other', body: [wireLine(), ...conductorMark(0, 'PE')], bounds: W_BOUNDS }),
  def({ id: 'pn.p.pen', category: 'pn-przewody', name: 'Przewód ochronno-neutralny PEN', keywords: ['przewód', 'pen', 'ochronno-neutralny'], countAs: 'other', body: [wireLine(), ...conductorMark(0, 'PEN')], bounds: W_BOUNDS }),
  def({
    id: 'pn.p.3lnpe', category: 'pn-przewody', name: 'Linia trójfazowa 3L+N+PE', keywords: ['linia', 'trójfazowa', '3l', 'n', 'pe', '5 żył', 'przewód'], countAs: 'other',
    body: [wireLine(-4, 4), conductorTick(-2.6), conductorTick(-1.7), conductorTick(-0.8), ...conductorMark(0.4, 'N'), ...conductorMark(1.9, 'PE')], bounds: [-4.1, -1.7, 4.1, 1],
  }),
  def({ id: 'pn.p.gora', category: 'pn-przewody', name: 'Przewód odchodzący do góry', keywords: ['pion', 'w górę', 'do góry', 'odchodzący', 'piętro wyżej'], countAs: 'other', body: [S(line(-3, 0, 0, 0)), S(circle(0, 0, 0.4), 'solid'), ...arrow(0, 0, 2.4, -2.4)], bounds: [-3.1, -2.6, 2.6, 0.5] }),
  def({ id: 'pn.p.dol', category: 'pn-przewody', name: 'Przewód odchodzący w dół', keywords: ['pion', 'w dół', 'odchodzący', 'piętro niżej'], countAs: 'other', body: [S(line(-3, 0, 0, 0)), S(circle(0, 0, 0.4), 'solid'), ...arrow(2.4, -2.4, 0.35, -0.35)], bounds: [-3.1, -2.6, 2.6, 0.5] }),
  def({ id: 'pn.p.przelot', category: 'pn-przewody', name: 'Przewód przechodzący pionowo', keywords: ['pion', 'przelotowy', 'przechodzący', 'przez strop'], countAs: 'other', body: [S(circle(0, 0, 0.4), 'solid'), ...arrow(-2.2, 2.2, 2.2, -2.2)], bounds: [-2.3, -2.3, 2.3, 2.3] }),
  def({ id: 'pn.p.wezel', category: 'pn-przewody', name: 'Połączenie (odgałęzienie) przewodów', keywords: ['połączenie', 'odgałęzienie', 'węzeł', 'rozgałęzienie'], countAs: 'other', body: [S(line(-3, 0, 3, 0)), S(line(0, 0, 0, 2.5)), S(circle(0, 0, 0.45), 'solid')], bounds: [-3.1, -0.5, 3.1, 2.6] }),
  def({ id: 'pn.p.zacisk', category: 'pn-przewody', name: 'Zacisk (połączenie rozłączalne)', keywords: ['zacisk', 'złączka', 'rozłączalne'], countAs: 'other', body: [S(line(-3, 0, -0.5, 0)), S(circle(0, 0, 0.5)), S(line(0.5, 0, 3, 0))], bounds: [-3.1, -0.6, 3.1, 0.6] }),
  def({
    id: 'pn.p.listwa', category: 'pn-przewody', name: 'Listwa zaciskowa', keywords: ['listwa', 'zaciskowa', 'zaciski', 'złączki'], countAs: 'other',
    body: [S(rect(-3.6, -1, 7.2, 2)), ...[-2.4, -0.8, 0.8, 2.4].map((x) => S(circle(x, 0, 0.45)))], bounds: [-3.7, -1.1, 3.7, 1.1],
  }),
  def({ id: 'pn.p.gietki', category: 'pn-przewody', name: 'Przewód giętki (ruchomy)', keywords: ['giętki', 'ruchomy', 'linka', 'przedłużacz'], countAs: 'other', body: [S(line(-3.5, 0, -1.6, 0)), S('M-1.6 0C-1.1 -1.2 -0.5 -1.2 0 0C0.5 1.2 1.1 1.2 1.6 0'), S(line(1.6, 0, 3.5, 0))], bounds: [-3.6, -1, 3.6, 1] }),
  def({ id: 'pn.p.uziemienie', category: 'pn-przewody', name: 'Uziemienie (symbol ogólny)', keywords: ['uziemienie', 'uziom', 'ziemia'], countAs: 'other', body: earth(0), bounds: [-1.7, -1.7, 1.7, 1.3], port: [0, -1.6] }),
  def({ id: 'pn.p.uz-ochr', category: 'pn-przewody', name: 'Uziemienie ochronne', keywords: ['uziemienie', 'ochronne', 'pe', 'uziom'], countAs: 'other', body: [S(circle(0, 0.15, 2.3)), ...earth(0)], bounds: [-2.4, -2.2, 2.4, 2.5], port: [0, -1.6] }),
  def({ id: 'pn.p.masa', category: 'pn-przewody', name: 'Masa, korpus', keywords: ['masa', 'korpus', 'obudowa'], countAs: 'other', body: [S(line(0, -1.6, 0, 0)), S(line(-1.8, 0, 1.8, 0)), ...[-1.4, -0.4, 0.6, 1.6].map((x) => S(line(x, 0, x - 0.7, 0.9)))], bounds: [-2.2, -1.7, 1.9, 1] }),
  def({ id: 'pn.p.ekwi', category: 'pn-przewody', name: 'Ekwipotencjalność (połączenie wyrównawcze)', keywords: ['wyrównawcze', 'ekwipotencjalność', 'połączenie', 'szyna'], countAs: 'other', body: [S(line(0, -1.8, 0, 0)), S(poly([[-1.6, 0], [1.6, 0], [0, 1.8]], true))], bounds: [-1.7, -1.9, 1.7, 1.9] }),
  def({ id: 'pn.p.gsw', category: 'pn-przewody', name: 'Główna szyna wyrównawcza (GSW)', keywords: ['gsw', 'szyna', 'wyrównawcza', 'połączenia wyrównawcze'], countAs: 'other', body: [S(line(0, 0, 0, -0.5)), S(rect(-3, -2.6, 6, 2.1)), T(0, -1.05, 'GSW', 1.2, 'middle', true)], bounds: [-3.1, -2.7, 3.1, 0.1], wall: true, port: [0, -1.5], defaults: { mountingHeightCm: 50 } }),
]

// ---------- Aparaty i zabezpieczenia (schemat jednokreskowy, poziomo) ----------
const BLADE: [number, number, number, number] = [-1.5, 0, 1.7, -1.5]
/** łącznik: doprowadzenia + nóż + opcjonalny znak przy styku nieruchomym */
function contact(mark?: 'x' | 'bar' | 'o' | 'c'): Primitive[] {
  const out: Primitive[] = [S(line(-4, 0, -1.5, 0)), S(line(...BLADE)), S(line(2, 0, 4, 0))]
  if (mark === 'x') out.push(...X(2, 0, 0.5))
  if (mark === 'bar') out.push(S(line(2, -0.7, 2, 0.7)))
  if (mark === 'o') out.push(S(circle(2.4, 0, 0.4)))
  if (mark === 'c') out.push(S('M2 -0.55A0.55 0.55 0 0 1 2 0.55'))
  return out
}
const A_BOUNDS: B = [-4.1, -2, 4.1, 0.8]
const fuseBlade = S(bandAlong(...BLADE, 0.45, 0.22, 0.82))

const apparatus: SymbolDef[] = [
  def({ id: 'pn.a.lacznik', category: 'pn-aparaty', name: 'Łącznik (symbol ogólny), zestyk zwierny', keywords: ['łącznik', 'zestyk', 'zwierny', 'styk'], countAs: 'other', body: contact(), bounds: A_BOUNDS }),
  def({ id: 'pn.a.rozwierny', category: 'pn-aparaty', name: 'Zestyk rozwierny', keywords: ['zestyk', 'rozwierny', 'nc', 'styk'], countAs: 'other', body: [S(line(-4, 0, -1.5, 0)), S(line(-1.5, 0, 2.5, -0.9)), S(line(2, 0, 4, 0)), S(line(2, 0, 2, -1.1))], bounds: A_BOUNDS }),
  def({ id: 'pn.a.przelaczny', category: 'pn-aparaty', name: 'Zestyk przełączny', keywords: ['zestyk', 'przełączny', 'przełączający', 'co'], countAs: 'other', body: [S(line(-4, 0, -1.5, 0)), S(line(-1.5, 0, 2, -1.1)), S(line(2, -1.6, 4, -1.6)), S(line(2, -1.6, 2, -1.1)), S(line(2, 0.4, 4, 0.4))], bounds: [-4.1, -1.8, 4.1, 0.6] }),
  def({ id: 'pn.a.wylacznik', category: 'pn-aparaty', name: 'Wyłącznik', keywords: ['wyłącznik', 'aparat', 'zabezpieczenie'], countAs: 'other', body: contact('x'), bounds: A_BOUNDS }),
  def({ id: 'pn.a.mcb', category: 'pn-aparaty', name: 'Instalacyjny wyłącznik nadprądowy', keywords: ['wyłącznik', 'nadprądowy', 'eska', 's', 'mcb', 'b16', 'c16'], countAs: 'other', body: [...contact('x'), T(0, -2.3, 'I>', 1.2, 'middle', true)], bounds: [-4.1, -3.4, 4.1, 0.8] }),
  def({ id: 'pn.a.rcd', category: 'pn-aparaty', name: 'Wyłącznik różnicowoprądowy', keywords: ['różnicówka', 'różnicowoprądowy', 'rcd', 'rcbo', '30 ma'], countAs: 'other', body: [...contact('x'), T(0, -2.3, 'IΔ', 1.2, 'middle', true)], bounds: [-4.1, -3.4, 4.1, 0.8] }),
  def({ id: 'pn.a.odlacznik', category: 'pn-aparaty', name: 'Odłącznik', keywords: ['odłącznik', 'izolator'], countAs: 'other', body: contact('bar'), bounds: A_BOUNDS }),
  def({ id: 'pn.a.rozlacznik', category: 'pn-aparaty', name: 'Rozłącznik', keywords: ['rozłącznik', 'wyłącznik główny', 'izolacyjny'], countAs: 'other', body: contact('o'), bounds: [-4.1, -2, 4.1, 0.8] }),
  def({ id: 'pn.a.stycznik', category: 'pn-aparaty', name: 'Stycznik', keywords: ['stycznik', 'przekaźnik', 'zestyk'], countAs: 'other', body: contact('c'), bounds: A_BOUNDS }),
  def({ id: 'pn.a.bezpiecznik', category: 'pn-aparaty', name: 'Bezpiecznik topikowy', keywords: ['bezpiecznik', 'topikowy', 'wkładka', 'gg'], countAs: 'other', body: [S(line(-4, 0, 4, 0)), S(rect(-2, -0.8, 4, 1.6))], bounds: [-4.1, -0.9, 4.1, 0.9] }),
  def({ id: 'pn.a.rozl-bezp', category: 'pn-aparaty', name: 'Rozłącznik bezpiecznikowy', keywords: ['rozłącznik', 'bezpiecznikowy', 'podstawa', 'bezpiecznik'], countAs: 'other', body: [...contact('o'), fuseBlade], bounds: [-4.1, -2.2, 4.1, 0.8] }),
  def({ id: 'pn.a.odl-bezp', category: 'pn-aparaty', name: 'Odłącznik bezpiecznikowy', keywords: ['odłącznik', 'bezpiecznikowy', 'bezpiecznik'], countAs: 'other', body: [...contact('bar'), fuseBlade], bounds: [-4.1, -2.2, 4.1, 0.8] }),
  def({ id: 'pn.a.spd', category: 'pn-aparaty', name: 'Ogranicznik przepięć (odgromnik)', keywords: ['ogranicznik', 'przepięć', 'spd', 'odgromnik', 'warystorowy'], countAs: 'other', body: [S(line(0, -3.6, 0, -2)), S(rect(-0.9, -2, 1.8, 4)), ...arrow(0, -1.3, 0, 1.4, 0.7), S(line(0, 2, 0, 3)), ...earth(3).slice(1)], bounds: [-1.7, -3.7, 1.7, 4.3], port: [0, -3.6] }),
  def({ id: 'pn.a.warystor', category: 'pn-aparaty', name: 'Warystor', keywords: ['warystor', 'przepięcia'], countAs: 'other', body: [S(line(-4, 0, -2, 0)), S(rect(-2, -0.8, 4, 1.6)), S(line(2, 0, 4, 0)), S(poly([[-2.4, 1.4], [-1.4, 1.4], [1.8, -1.4]])), T(2.3, -1.4, 'U', 1, 'start')], bounds: [-4.1, -2.3, 4.1, 1.5] }),
  def({ id: 'pn.a.iskiernik', category: 'pn-aparaty', name: 'Iskiernik', keywords: ['iskiernik', 'przepięcia'], countAs: 'other', body: [...arrow(-4, 0, -0.35, 0, 1), ...arrow(4, 0, 0.35, 0, 1)], bounds: [-4.1, -0.6, 4.1, 0.6] }),
  def({ id: 'pn.a.wtyk', category: 'pn-aparaty', name: 'Łącze wtykowe (wtyk i gniazdo)', keywords: ['wtyk', 'wtyczka', 'łącze', 'złącze'], countAs: 'other', body: [S(line(-4, 0, -0.4, 0)), S(rect(-1.4, -0.35, 1, 0.7), 'solid'), S('M1.4 -1A1 1 0 0 0 1.4 1'), S(line(0.4, 0, 4, 0))], bounds: [-4.1, -1.1, 4.1, 1.1] }),
  def({ id: 'pn.a.rozrusznik', category: 'pn-aparaty', name: 'Rozrusznik silnika', keywords: ['rozrusznik', 'silnik', 'softstart', 'zabezpieczenie silnika'], countAs: 'other', body: [S(line(-4, 0, -1.6, 0)), S(rect(-1.6, -1.6, 3.2, 3.2)), S(line(1.6, 0, 4, 0)), S(line(-1.6, 1.6, 1.6, -1.6))], bounds: [-4.1, -1.7, 4.1, 1.7] }),
]

// ---------- Sprzęt instalacyjny (symbole ścienne: punkt wstawienia = lico ściany) ----------
const SW_C: [number, number] = [0, -1.6]
const swCircle = (fill: 'none' | 'solid' = 'none') => S(circle(SW_C[0], SW_C[1], 0.85), fill)
function lever(angle: number, len = 3.2, ticks = 1): Primitive[] {
  const start = polar(SW_C[0], SW_C[1], angle, 0.85)
  const end = polar(SW_C[0], SW_C[1], angle, len)
  const out: Primitive[] = [S(line(start[0], start[1], end[0], end[1]))]
  for (let i = 0; i < ticks; i++) {
    const base = polar(SW_C[0], SW_C[1], angle, len - i * 0.75)
    const tip = polar(base[0], base[1], angle + 90, 0.9)
    out.push(S(line(base[0], base[1], tip[0], tip[1])))
  }
  return out
}
const SW_BOUNDS: B = [-1.2, -4.8, 2.6, 0.2]
const swDefaults = { mountingHeightCm: 110, modules: 1 }
const outletDefaults = { mountingHeightCm: 30, modules: 1, supply: '230 V' }
const leverEnd = polar(SW_C[0], SW_C[1], -60, 3.2)

const installation: SymbolDef[] = [
  def({
    id: 'pn.i.gn-trafo', category: 'pn-instalacyjne', name: 'Gniazdo z transformatorem separacyjnym', keywords: ['gniazdo', 'transformator', 'separacyjny', 'golarka', 'łazienka'], countAs: 'outlet',
    body: [S(line(0, 0, 0, -1)), S(dome(0, -1, 2)), S(line(-2, -3.6, 2, -3.6)), S(circle(3.1, -1.9, 0.75)), S(circle(4.1, -1.9, 0.75))], bounds: [-2.2, -4.2, 5, 0.2], wall: true, port: [0, -1.8], defaults: outletDefaults,
  }),
  def({
    id: 'pn.i.gn-tel', category: 'pn-instalacyjne', name: 'Gniazdo telekomunikacyjne (symbol ogólny)', keywords: ['gniazdo', 'telekomunikacyjne', 'teletechniczne', 'tp', 'tv', 'tel'], countAs: 'lowvoltage',
    body: [S(line(0, 0, 0, -1)), S(line(-2, -1, 2, -1)), S(line(-2, -1, -2, -2.8)), S(line(2, -1, 2, -2.8)), S(line(-2, -2.8, 2, -2.8))], bounds: [-2.1, -2.9, 2.1, 0.1], wall: true, port: [0, -1.9], defaults: { mountingHeightCm: 30 },
  }),
  def({ id: 'pn.i.l-podsw', category: 'pn-instalacyjne', name: 'Łącznik z lampką (podświetlany)', keywords: ['włącznik', 'łącznik', 'podświetlany', 'lampka', 'kontrolka'], countAs: 'switch', body: [swCircle(), ...X(SW_C[0], SW_C[1], 0.6), ...lever(-60)], bounds: SW_BOUNDS, wall: true, port: SW_C, defaults: swDefaults }),
  def({ id: 'pn.i.l-szer', category: 'pn-instalacyjne', name: 'Łącznik szeregowy (świecznikowy wg normy)', keywords: ['włącznik', 'łącznik', 'szeregowy', 'świecznikowy', 'podwójny'], countAs: 'switch', body: [swCircle(), ...lever(-75, 3.1), ...lever(-30, 3.1)], bounds: [-1.2, -4.8, 3.6, 0.2], wall: true, port: SW_C, defaults: swDefaults }),
  def({ id: 'pn.i.l-grup', category: 'pn-instalacyjne', name: 'Łącznik grupowy (wielopozycyjny)', keywords: ['włącznik', 'łącznik', 'grupowy', 'wielopozycyjny', 'stopniowy'], countAs: 'switch', body: [swCircle(), ...lever(-60), S(`M${polar(0, -1.6, -85, 2.4).join(' ')}A2.4 2.4 0 0 1 ${polar(0, -1.6, -35, 2.4).join(' ')}`)], bounds: SW_BOUNDS, wall: true, port: SW_C, defaults: swDefaults }),
  def({ id: 'pn.i.l-ciegno', category: 'pn-instalacyjne', name: 'Łącznik pociągany (cięgnowy)', keywords: ['włącznik', 'łącznik', 'pociągany', 'cięgnowy', 'sznurek'], countAs: 'switch', body: [swCircle(), ...lever(-60), ...arrow(leverEnd[0] + 0.9, leverEnd[1] + 2.2, leverEnd[0] + 0.9, leverEnd[1] + 0.2, 0.6)], bounds: [-1.2, -4.8, 2.8, 0.2], wall: true, port: SW_C, defaults: swDefaults }),
  def({ id: 'pn.i.l-kranc', category: 'pn-instalacyjne', name: 'Łącznik krańcowy', keywords: ['łącznik', 'krańcowy', 'krańcówka', 'drzwiowy'], countAs: 'switch', body: [swCircle(), ...lever(-60, 2.7, 0), S(circle(...polar(0, -1.6, -60, 3.15), 0.45))], bounds: [-1.2, -4.7, 2.1, 0.2], wall: true, port: SW_C, defaults: swDefaults }),
  def({ id: 'pn.i.l-czas', category: 'pn-instalacyjne', name: 'Łącznik czasowy', keywords: ['łącznik', 'czasowy', 'automat schodowy', 'zegar'], countAs: 'switch', body: [swCircle(), ...lever(-60), S(circle(-2.2, -3.2, 0.9)), S(poly([[-2.2, -3.8], [-2.2, -3.2], [-1.75, -3.2]]))], bounds: [-3.2, -4.8, 2.6, 0.2], wall: true, port: SW_C, defaults: swDefaults }),
  def({ id: 'pn.i.prz-podsw', category: 'pn-instalacyjne', name: 'Przycisk podświetlany', keywords: ['przycisk', 'podświetlany', 'dzwonkowy', 'lampka'], countAs: 'switch', body: [S(circle(0, -1.6, 1.1)), ...X(0, -1.6, 0.75)], bounds: [-1.3, -2.9, 1.3, 0.2], wall: true, port: SW_C, defaults: swDefaults }),
]

// ---------- Oświetlenie (sufitowe: punkt wstawienia = środek) ----------
const lightDefaults = { mountingHeightCm: 260 }
const lampX = (r = 2) => [S(circle(0, 0, r)), ...X(0, 0, r * 0.7)]
function projector(spread: number, extra: Primitive[] = []): Primitive[] {
  const a = polar(0, 0, -spread, 1.2), b = polar(0, 0, spread, 1.2)
  const A = polar(0, 0, -spread, 4.6), Bp = polar(0, 0, spread, 4.6)
  return [S(circle(0, 0, 1.2)), S(line(a[0], a[1], A[0], A[1])), S(line(b[0], b[1], Bp[0], Bp[1])), ...extra]
}
const lighting: SymbolDef[] = [
  def({ id: 'pn.o.lampa', category: 'pn-oswietlenie', name: 'Lampa (symbol ogólny)', keywords: ['lampa', 'żarówka', 'oprawa', 'oświetlenie'], countAs: 'light', body: lampX(), bounds: [-2.1, -2.1, 2.1, 2.1], defaults: lightDefaults }),
  def({ id: 'pn.o.swietl', category: 'pn-oswietlenie', name: 'Świetlówka (symbol ogólny)', keywords: ['świetlówka', 'fluorescencyjna', 'liniowa', 'oprawa'], countAs: 'light', body: [S(line(-4.5, 0, 4.5, 0)), S(line(-4.5, -1.2, -4.5, 1.2)), S(line(4.5, -1.2, 4.5, 1.2))], bounds: [-4.6, -1.3, 4.6, 1.3], defaults: lightDefaults }),
  def({ id: 'pn.o.swietl5', category: 'pn-oswietlenie', name: 'Oprawa z pięcioma świetlówkami', keywords: ['świetlówka', 'oprawa', 'wieloświetlówkowa', 'rastrowa', '5'], countAs: 'light', body: [S(line(-4.5, 0, 4.5, 0)), S(line(-4.5, -1.2, -4.5, 1.2)), S(line(4.5, -1.2, 4.5, 1.2)), ...[-2, -1, 0, 1, 2].map((x) => S(line(x * 1.3, -0.6, x * 1.3, 0.6))), T(0, -1.2, '5', 1.3, 'middle', true)], bounds: [-4.6, -2.4, 4.6, 1.3], defaults: lightDefaults }),
  def({ id: 'pn.o.na', category: 'pn-oswietlenie', name: 'Lampa sodowa', keywords: ['lampa', 'sodowa', 'na', 'uliczna'], countAs: 'light', body: [...lampX(), T(0, 3.7, 'Na', 1.3)], bounds: [-2.1, -2.1, 2.1, 4], defaults: lightDefaults }),
  def({ id: 'pn.o.hg', category: 'pn-oswietlenie', name: 'Lampa rtęciowa', keywords: ['lampa', 'rtęciowa', 'hg', 'wyładowcza'], countAs: 'light', body: [...lampX(), T(0, 3.7, 'Hg', 1.3)], bounds: [-2.1, -2.1, 2.1, 4], defaults: lightDefaults }),
  def({ id: 'pn.o.proj', category: 'pn-oswietlenie', name: 'Projektor, reflektor (symbol ogólny)', keywords: ['projektor', 'reflektor', 'naświetlacz', 'halogen'], countAs: 'light', body: projector(28), bounds: [-1.3, -2.3, 4.7, 2.3], port: [0, 0], defaults: lightDefaults }),
  def({ id: 'pn.o.spot', category: 'pn-oswietlenie', name: 'Projektor o świetle skupionym (spot)', keywords: ['projektor', 'spot', 'skupiony', 'reflektor', 'punktowy'], countAs: 'light', body: projector(10, [S(line(1.3, 0, 4.4, 0))]), bounds: [-1.3, -1.3, 4.6, 1.3], port: [0, 0], defaults: lightDefaults }),
  def({ id: 'pn.o.flood', category: 'pn-oswietlenie', name: 'Projektor o świetle rozproszonym', keywords: ['projektor', 'rozproszony', 'naświetlacz', 'reflektor'], countAs: 'light', body: projector(45, [S(`M${polar(0, 0, -45, 3.6).join(' ')}A3.6 3.6 0 0 1 ${polar(0, 0, 45, 3.6).join(' ')}`)]), bounds: [-1.3, -3.4, 3.6, 3.4], port: [0, 0], defaults: lightDefaults }),
  def({ id: 'pn.o.ewak', category: 'pn-oswietlenie', name: 'Oprawa ewakuacyjna (z obwodu specjalnego)', keywords: ['ewakuacyjna', 'awaryjna', 'bezpieczeństwa', 'obwód specjalny'], countAs: 'light', body: [...lampX(), S(line(-3, 0, -2, 0), 'none', 0.5), S(line(2, 0, 3, 0), 'none', 0.5), S(circle(0, 0, 0.5), 'solid')], bounds: [-3.1, -2.1, 3.1, 2.1], defaults: lightDefaults }),
  def({ id: 'pn.o.lampka', category: 'pn-oswietlenie', name: 'Lampka sygnalizacyjna', keywords: ['lampka', 'sygnalizacyjna', 'kontrolka', 'sygnalizator'], countAs: 'other', body: [S(line(-3.2, 0, -1.3, 0)), S(circle(0, 0, 1.3)), ...X(0, 0, 0.92), S(line(1.3, 0, 3.2, 0))], bounds: [-3.3, -1.4, 3.3, 1.4] }),
]

// ---------- Odbiorniki (ścienne punkty zasilania z rysunkiem urządzenia) ----------
function appliance(id: string, name: string, keywords: string[], inner: Primitive[], supply = '230 V', mountingHeightCm?: number): SymbolDef {
  return def({
    id, category: 'pn-odbiorniki', name, keywords: ['odbiornik', 'urządzenie', ...keywords], countAs: 'device',
    body: [S(line(0, 0, 0, -0.6)), S(rect(-2.4, -5.2, 4.8, 4.6)), ...inner], bounds: [-2.5, -5.3, 2.5, 0.1], wall: true, port: [0, -2.9], defaults: { supply, mountingHeightCm },
  })
}
const wave = (y: number) => S(`M-1.6 ${y}C-1.2 ${y - 0.6} -0.8 ${y - 0.6} -0.4 ${y}S0.4 ${y + 0.6} 0.8 ${y}S1.4 ${y - 0.6} 1.6 ${y}`)
const loads: SymbolDef[] = [
  appliance('pn.u.wh', 'Grzejnik wody (podgrzewacz przepływowy)', ['grzejnik', 'wody', 'podgrzewacz', 'przepływowy', 'bojler'], [wave(-3.9), wave(-2.6), wave(-1.5)], '400 V', 120),
  appliance('pn.u.grz', 'Grzejnik elektryczny', ['grzejnik', 'elektryczny', 'konwektor', 'ogrzewanie'], [S(line(-1.6, -4, 1.6, -4)), S(line(-1.6, -2.9, 1.6, -2.9)), S(line(-1.6, -1.8, 1.6, -1.8))], '230 V', 30),
  appliance('pn.u.akum', 'Grzejnik elektryczny akumulacyjny', ['grzejnik', 'akumulacyjny', 'piec', 'ogrzewanie'], [S(line(-1.6, -4.3, 1.6, -4.3)), S(line(-1.6, -3.4, 1.6, -3.4)), S(rect(-1.6, -2.6, 3.2, 1.4), 'solid')], '400 V', 30),
  appliance('pn.u.kuchnia', 'Kuchenka elektryczna', ['kuchenka', 'płyta', 'kuchnia', 'elektryczna'], [S(circle(-1, -4, 0.6)), S(circle(1, -4, 0.6)), S(circle(-1, -1.9, 0.6)), S(circle(1, -1.9, 0.6))], '400 V', 10),
  appliance('pn.u.pralka', 'Pralka elektryczna', ['pralka', 'suszarka', 'pralnia'], [S(circle(0, -2.9, 1.5)), S(circle(0, -2.9, 0.45), 'solid')], '230 V', 110),
  appliance('pn.u.zamek', 'Zamek elektryczny (elektrozaczep)', ['zamek', 'elektrozaczep', 'rygiel', 'drzwi', 'furtka'], [S(circle(0, -3.6, 0.75)), S(poly([[-0.45, -3.1], [-0.8, -1.4], [0.8, -1.4], [0.45, -3.1]], true), 'solid')], '12 V', 100),
]

// ---------- Sygnalizacja i pomiary ----------
const meter = (id: string, name: string, label: string, keywords: string[]) =>
  def({ id, category: 'pn-pomiary', name, keywords: ['miernik', 'pomiar', ...keywords], countAs: 'other', body: [S(line(-3.6, 0, -1.8, 0)), S(circle(0, 0, 1.8)), T(0, 0.5, label, label.length > 2 ? 1.0 : 1.4, 'middle', true), S(line(1.8, 0, 3.6, 0))], bounds: [-3.7, -1.9, 3.7, 1.9] })
const counter = (id: string, name: string, label: string, keywords: string[], bars = 1) =>
  def({
    id, category: 'pn-pomiary', name, keywords: ['licznik', 'energii', 'pomiar', ...keywords], countAs: 'other',
    body: [S(rect(-3, -2, 6, 4)), ...Array.from({ length: bars }, (_, i) => S(line(-3, -1.2 + i * 0.5, 3, -1.2 + i * 0.5))), T(0, 1.1, label, 1.3, 'middle', true)], bounds: [-3.1, -2.1, 3.1, 2.1],
  })
const signalling: SymbolDef[] = [
  def({ id: 'pn.m.brzeczyk', category: 'pn-pomiary', name: 'Brzęczyk', keywords: ['brzęczyk', 'buzzer', 'sygnalizator'], countAs: 'lowvoltage', body: [S(dome(0, 0.6, 2)), S(line(-0.8, 0.6, -0.8, 2)), S(line(0.8, 0.6, 0.8, 2))], bounds: [-2.1, -1.5, 2.1, 2.1] }),
  def({ id: 'pn.m.syrena', category: 'pn-pomiary', name: 'Syrena', keywords: ['syrena', 'sygnalizator', 'alarm', 'sygnał akustyczny'], countAs: 'lowvoltage', body: [S(rect(-2.6, -0.8, 1.4, 1.6)), S(poly([[-1.2, -0.8], [1.8, -2.2], [1.8, 2.2], [-1.2, 0.8]], true)), S('M2.4 -1.2A2 2 0 0 1 2.4 1.2')], bounds: [-2.7, -2.3, 3, 2.3] }),
  meter('pn.m.a', 'Amperomierz', 'A', ['amperomierz', 'prąd']),
  meter('pn.m.v', 'Woltomierz', 'V', ['woltomierz', 'napięcie']),
  meter('pn.m.w', 'Watomierz', 'W', ['watomierz', 'moc']),
  meter('pn.m.hz', 'Częstościomierz', 'Hz', ['częstościomierz', 'częstotliwość']),
  meter('pn.m.cos', 'Miernik współczynnika mocy (cos φ)', 'cosφ', ['cos', 'współczynnik mocy', 'fi']),
  counter('pn.m.wh', 'Licznik energii czynnej', 'Wh', ['czynnej', 'kwh', 'licznik']),
  counter('pn.m.varh', 'Licznik energii biernej', 'varh', ['biernej', 'kvarh']),
  counter('pn.m.wh2', 'Licznik energii dwutaryfowy', 'Wh', ['dwutaryfowy', 'taryfa', 'g12'], 2),
]

// ---------- Elementy i półprzewodniki ----------
const leads = (a = 2, b = 4): Primitive[] => [S(line(-b, 0, -a, 0)), S(line(a, 0, b, 0))]
const diode = (extra: Primitive[] = [], bar = S(line(1, -1.1, 1, 1.1))): Primitive[] => [S(line(-4, 0, -1, 0)), S(poly([[-1, -1.1], [1, 0], [-1, 1.1]], true)), bar, S(line(1, 0, 4, 0)), ...extra]
const E_BOUNDS: B = [-4.1, -1.3, 4.1, 1.3]
const elements: SymbolDef[] = [
  def({ id: 'pn.e.r', category: 'pn-elementy', name: 'Rezystor', keywords: ['rezystor', 'opornik'], countAs: 'other', body: [...leads(), S(rect(-2, -0.7, 4, 1.4))], bounds: E_BOUNDS }),
  def({ id: 'pn.e.rn', category: 'pn-elementy', name: 'Rezystor nastawny', keywords: ['rezystor', 'nastawny', 'regulowany', 'zmienny'], countAs: 'other', body: [...leads(), S(rect(-2, -0.7, 4, 1.4)), ...arrow(-1.8, 1.6, 2, -1.8, 0.7)], bounds: [-4.1, -2, 4.1, 1.7] }),
  def({ id: 'pn.e.pot', category: 'pn-elementy', name: 'Potencjometr', keywords: ['potencjometr', 'dzielnik'], countAs: 'other', body: [...leads(), S(rect(-2, -0.7, 4, 1.4)), ...arrow(0, -2.6, 0, -0.75, 0.7)], bounds: [-4.1, -2.7, 4.1, 0.8] }),
  def({ id: 'pn.e.l', category: 'pn-elementy', name: 'Cewka, dławik (indukcyjność)', keywords: ['cewka', 'dławik', 'indukcyjność', 'uzwojenie'], countAs: 'other', body: [...leads(2.4), S('M-2.4 0A0.6 0.6 0 0 1 -1.2 0A0.6 0.6 0 0 1 0 0A0.6 0.6 0 0 1 1.2 0A0.6 0.6 0 0 1 2.4 0')], bounds: [-4.1, -0.8, 4.1, 0.2] }),
  def({ id: 'pn.e.lfe', category: 'pn-elementy', name: 'Cewka z rdzeniem (elektromagnes)', keywords: ['cewka', 'rdzeń', 'elektromagnes', 'dławik'], countAs: 'other', body: [...leads(2.4), S('M-2.4 0A0.6 0.6 0 0 1 -1.2 0A0.6 0.6 0 0 1 0 0A0.6 0.6 0 0 1 1.2 0A0.6 0.6 0 0 1 2.4 0'), S(line(-2.4, -1.2, 2.4, -1.2))], bounds: [-4.1, -1.3, 4.1, 0.2] }),
  def({ id: 'pn.e.c', category: 'pn-elementy', name: 'Kondensator', keywords: ['kondensator', 'pojemność', 'bateria kondensatorów'], countAs: 'other', body: [...leads(0.4), S(line(-0.4, -1.4, -0.4, 1.4)), S(line(0.4, -1.4, 0.4, 1.4))], bounds: [-4.1, -1.5, 4.1, 1.5] }),
  def({ id: 'pn.e.ce', category: 'pn-elementy', name: 'Kondensator elektrolityczny', keywords: ['kondensator', 'elektrolityczny', 'biegunowy'], countAs: 'other', body: [...leads(0.4), S(rect(-0.75, -1.4, 0.4, 2.8)), S(line(0.4, -1.4, 0.4, 1.4)), T(-1.4, -1.1, '+', 1.2)], bounds: [-4.1, -2.2, 4.1, 1.5] }),
  def({ id: 'pn.e.d', category: 'pn-elementy', name: 'Dioda półprzewodnikowa', keywords: ['dioda', 'prostownicza', 'złącze'], countAs: 'other', body: diode(), bounds: E_BOUNDS }),
  def({ id: 'pn.e.dz', category: 'pn-elementy', name: 'Dioda Zenera', keywords: ['dioda', 'zenera', 'stabilizacyjna'], countAs: 'other', body: diode([], S(poly([[1.5, -1.3], [1, -1.1], [1, 1.1], [0.5, 1.3]]))), bounds: [-4.1, -1.4, 4.1, 1.4] }),
  def({ id: 'pn.e.led', category: 'pn-elementy', name: 'Dioda LED (elektroluminescencyjna)', keywords: ['dioda', 'led', 'świecąca'], countAs: 'other', body: diode([...arrow(0, -1.3, 1.2, -2.6, 0.55), ...arrow(1, -1, 2.2, -2.3, 0.55)]), bounds: [-4.1, -2.8, 4.1, 1.3] }),
  def({ id: 'pn.e.tyr', category: 'pn-elementy', name: 'Tyrystor', keywords: ['tyrystor', 'scr', 'sterowany'], countAs: 'other', body: diode([S(line(1, 0.6, 2, 2))]), bounds: [-4.1, -1.3, 4.1, 2.1] }),
  def({ id: 'pn.e.bat', category: 'pn-elementy', name: 'Ogniwo, akumulator, bateria', keywords: ['ogniwo', 'akumulator', 'bateria', 'magazyn energii'], countAs: 'other', body: [...leads(0.5), S(line(-0.5, -1.6, -0.5, 1.6)), S(line(0.5, -0.8, 0.5, 0.8), 'none', 0.6), T(-1.3, -1.2, '+', 1.1)], bounds: [-4.1, -2.2, 4.1, 1.7] }),
]

// ---------- Maszyny i przekształtniki ----------
const machine = (id: string, name: string, label: string, keywords: string[], sub?: string) =>
  def({ id, category: 'pn-maszyny', name, keywords: ['maszyna', ...keywords], countAs: 'device', body: [S(line(0, -4, 0, -2.2)), S(circle(0, 0, 2.2)), T(0, sub ? -0.2 : 0.55, label, 1.6, 'middle', true), ...(sub ? [T(0, 1.4, sub, 1.1)] : [])], bounds: [-2.3, -4.1, 2.3, 2.3], port: [0, -4] })
const conv = (id: string, name: string, a: Primitive[], b: Primitive[], keywords: string[]) =>
  def({ id, category: 'pn-maszyny', name, keywords: ['przekształtnik', ...keywords], countAs: 'device', body: [S(line(-4, 0, -2, 0)), S(rect(-2, -2, 4, 4)), S(line(-2, 2, 2, -2)), S(line(2, 0, 4, 0)), ...a, ...b], bounds: [-4.1, -2.1, 4.1, 2.1] })
const AC_TL = [T(-1, -0.6, '~', 1.4)]
const DC_TL = [S(line(-1.5, -1.1, -0.5, -1.1)), S(line(-1.5, -0.7, -0.5, -0.7))]
const AC_BR = [T(1, 1.6, '~', 1.4)]
const DC_BR = [S(line(0.5, 0.7, 1.5, 0.7)), S(line(0.5, 1.1, 1.5, 1.1))]
const machines: SymbolDef[] = [
  machine('pn.n.m', 'Silnik (symbol ogólny)', 'M', ['silnik', 'napęd', 'motor']),
  machine('pn.n.m3', 'Silnik indukcyjny trójfazowy', 'M', ['silnik', 'trójfazowy', 'indukcyjny', 'klatkowy', '400'], '3~'),
  machine('pn.n.g', 'Prądnica, generator', 'G', ['prądnica', 'generator', 'agregat']),
  def({ id: 'pn.n.tr2', category: 'pn-maszyny', name: 'Transformator dwuuzwojeniowy', keywords: ['transformator', 'trafo', 'dwuuzwojeniowy', 'zasilacz'], countAs: 'device', body: [S(line(0, -4.6, 0, -2.8)), S(circle(0, -1.2, 1.6)), S(circle(0, 1.2, 1.6)), S(line(0, 2.8, 0, 4.6))], bounds: [-1.7, -4.7, 1.7, 4.7], port: [0, -4.6] }),
  def({ id: 'pn.n.tr3', category: 'pn-maszyny', name: 'Transformator trójuzwojeniowy', keywords: ['transformator', 'trójuzwojeniowy'], countAs: 'device', body: [S(line(0, -4.4, 0, -2.6)), S(circle(0, -1, 1.6)), S(circle(-1.1, 1, 1.6)), S(circle(1.1, 1, 1.6)), S(line(-1.9, 2.4, -2.8, 3.8)), S(line(1.9, 2.4, 2.8, 3.8))], bounds: [-2.9, -4.5, 2.9, 3.9], port: [0, -4.4] }),
  def({ id: 'pn.n.autotr', category: 'pn-maszyny', name: 'Autotransformator', keywords: ['autotransformator', 'transformator'], countAs: 'device', body: [S(line(0, -4, 0, -1.8)), S(circle(0, 0, 1.8)), S(`M${polar(0, 0, -30, 1.8).join(' ')}L2.6 -0.9L2.6 3.6`), S(line(0, 1.8, 0, 3.6))], bounds: [-1.9, -4.1, 2.7, 3.7], port: [0, -4] }),
  def({ id: 'pn.n.przekl', category: 'pn-maszyny', name: 'Przekładnik prądowy', keywords: ['przekładnik', 'prądowy', 'pomiar'], countAs: 'other', body: [S(line(-4, 0, 4, 0)), S(circle(0, 0, 1.2)), S(line(0, 1.2, 0, 2.6))], bounds: [-4.1, -1.3, 4.1, 2.7] }),
  def({ id: 'pn.n.przekl-u', category: 'pn-maszyny', name: 'Przekładnik napięciowy', keywords: ['przekładnik', 'napięciowy', 'pomiar'], countAs: 'other', body: [S(line(0, -3.8, 0, -2.2)), S(circle(0, -1, 1.2)), S(circle(0, 1, 1.2)), S(line(0, 2.2, 0, 3.8))], bounds: [-1.3, -3.9, 1.3, 3.9], port: [0, -3.8] }),
  conv('pn.n.konw', 'Przekształtnik (symbol ogólny)', [], [], ['zasilacz', 'konwerter']),
  conv('pn.n.prost', 'Prostownik (AC/DC)', AC_TL, DC_BR, ['prostownik', 'ac/dc', 'zasilacz']),
  conv('pn.n.fal', 'Falownik (DC/AC)', DC_TL, AC_BR, ['falownik', 'inwerter', 'dc/ac', 'fotowoltaika', 'pv']),
  conv('pn.n.dcdc', 'Przekształtnik DC/DC', DC_TL, DC_BR, ['dc/dc', 'przetwornica']),
]

export const PNEN_SYMBOLS: SymbolDef[] = [...wires, ...apparatus, ...installation, ...lighting, ...loads, ...signalling, ...elements, ...machines]
