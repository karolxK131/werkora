import { describe, expect, it } from 'vitest'
import { detectWallSegments } from './rasterWalls'

/** Syntetyczny „skan”: pokój z grubych ścian (8 px), cienkie wymiary i napisy (1–2 px), szum i cień. */
function plan(w = 400, h = 300) {
  const g = new Uint8Array(w * h).fill(235)
  const rect = (x0: number, y0: number, x1: number, y1: number, v = 20) => {
    for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) g[y * w + x] = v
  }
  // ściany: obrys 50..350 × 40..260, grubość 8
  rect(50, 40, 350, 48)
  rect(50, 252, 350, 260)
  rect(50, 40, 58, 260)
  rect(342, 40, 350, 260)
  // cienka linia wymiarowa i „tekst”
  rect(60, 20, 340, 21)
  for (let i = 0; i < 10; i++) rect(100 + i * 6, 150, 102 + i * 6, 158)
  // cień: lewa połowa ciemniejsza, szum
  let seed = 7
  for (let i = 0; i < g.length; i++) {
    seed = (seed * 1103515245 + 12345) & 0x7fffffff
    const x = i % w
    g[i] = Math.max(0, Math.min(255, Math.round(g[i]! * (0.7 + 0.3 * (x / w)) + ((seed % 17) - 8))))
  }
  return { g, w, h }
}

describe('wykrywanie ścian na obrazie', () => {
  it('znajduje lica grubych ścian, pomija cienkie linie i napisy', () => {
    const { g, w, h } = plan()
    const r = detectWallSegments(g, w, h, { minLen: 30 })
    const horiz = r.segments.filter((s) => Math.abs(s.a.y - s.b.y) < 2)
    const ys = [...new Set(horiz.map((s) => Math.round((s.a.y + s.b.y) / 2)))].sort((a, b) => a - b)
    // lica: zewnętrzne i wewnętrzne obu ścian poziomych
    expect(ys).toEqual([40, 48, 252, 260])
    const vert = r.segments.filter((s) => Math.abs(s.a.x - s.b.x) < 2)
    const xs = [...new Set(vert.map((s) => Math.round((s.a.x + s.b.x) / 2)))].sort((a, b) => a - b)
    expect(xs).toEqual([50, 58, 342, 350])
    // cienka linia wymiarowa (y = 20) i „tekst” nie są ścianami
    expect(r.segments.some((s) => Math.abs(s.a.y - 20) < 3 || (s.a.y > 140 && s.a.y < 170 && s.a.x > 90 && s.a.x < 170))).toBe(false)
  })

  it('lekko przechylone zdjęcie – lico jako jeden odcinek ukośny', () => {
    const w = 300
    const h = 200
    const g = new Uint8Array(w * h).fill(230)
    // ściana grubości 7 px nachylona o ~3°
    for (let x = 20; x < 280; x++) {
      const y0 = Math.round(80 + (x - 20) * 0.05)
      for (let y = y0; y < y0 + 7; y++) g[y * w + x] = 25
    }
    const r = detectWallSegments(g, w, h, { minLen: 40 })
    const top = r.segments.find((s) => Math.min(s.a.y, s.b.y) < 85)!
    expect(Math.hypot(top.b.x - top.a.x, top.b.y - top.a.y)).toBeGreaterThan(240)
    expect(Math.abs(Math.atan2(top.b.y - top.a.y, top.b.x - top.a.x) * 180 / Math.PI)).toBeCloseTo(2.9, 0)
  })

  it('ściany wypełnione jednolitym szarym (bez konturu) są wykrywane', () => {
    const w = 500
    const h = 400
    const g = new Uint8Array(w * h).fill(255)
    for (let y = 60; y < 100; y++) for (let x = 60; x < 440; x++) g[y * w + x] = 140 // ściana 40 px, szara
    for (let y = 60; y < 340; y++) for (let x = 60; x < 100; x++) g[y * w + x] = 140
    const r = detectWallSegments(g, w, h, { minLen: 30 })
    const ys = new Set(r.segments.filter((s) => Math.abs(s.a.y - s.b.y) < 2).map((s) => Math.round(s.a.y)))
    expect(ys.has(60)).toBe(true)
    expect(ys.has(100)).toBe(true)
  })

  it('pomija ramkę obrazu, ciemne tło za kartką i litery napisów', () => {
    const w = 600
    const h = 400
    const g = new Uint8Array(w * h).fill(235)
    const rect = (x0: number, y0: number, x1: number, y1: number, v = 20) => {
      for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) g[y * w + x] = v
    }
    rect(0, 0, w, 6) // ramka obrazu
    rect(0, 0, 6, h)
    rect(500, 0, 600, 400, 40) // blat za kartką (szeroki ciemny pas)
    rect(100, 100, 400, 108) // prawdziwa ściana
    for (let i = 0; i < 6; i++) rect(150 + i * 14, 200, 154 + i * 14, 224) // „litery”: pionowe kreski 4×24 px
    const r = detectWallSegments(g, w, h, { minLen: 20 })
    expect(r.segments.some((s) => Math.abs(s.a.y - 100) < 2 && Math.abs(s.b.y - 100) < 2)).toBe(true)
    expect(r.segments.some((s) => s.a.x < 8 && s.b.x < 8)).toBe(false)
    expect(r.segments.some((s) => s.a.x > 480 && s.b.x > 480)).toBe(false)
    expect(r.segments.some((s) => s.a.y > 190 && s.a.y < 230)).toBe(false)
  })

  it('jasne ściany kreskowane ukośnie między cienkimi konturami (zdjęcie) są wykrywane', () => {
    const w = 520
    const h = 360
    const g = new Uint8Array(w * h).fill(200) // szary papier na zdjęciu
    const px = (x: number, y: number, v: number) => {
      if (x >= 0 && y >= 0 && x < w && y < h) g[y * w + x] = Math.min(g[y * w + x]!, v)
    }
    const rect = (x0: number, y0: number, x1: number, y1: number, v: number) => {
      for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) px(x, y, v)
    }
    // ściana pozioma 60..460 × 100..130: kontury 2 px (jak wymiary), w środku jasne kreski co 9 px pod 45°
    rect(60, 100, 460, 102, 120)
    rect(60, 128, 460, 130, 120)
    for (let k = 60 - 30; k < 460; k += 9) for (let t = 0; t < 26; t++) for (let q = 0; q < 2; q++) if (k + t + q >= 60 && k + t + q < 460) px(k + t + q, 102 + t, 165)
    // przeszkadzajki: linia wymiarowa 2 px, pojedyncze ukośne linie (meble), „napis”
    rect(60, 60, 460, 62, 120)
    for (let t = 0; t < 120; t++) for (let q = 0; q < 2; q++) px(100 + t + q, 200 + t, 130)
    for (let t = 0; t < 120; t++) for (let q = 0; q < 2; q++) px(300 + t + q, 320 - t, 130)
    for (let i = 0; i < 8; i++) for (let t = 0; t < 10; t++) px(200 + i * 7 + t / 2, 250 + t, 120)
    // szum matrycy
    let seed = 3
    for (let i = 0; i < g.length; i++) {
      seed = (seed * 1103515245 + 12345) & 0x7fffffff
      g[i] = Math.max(0, Math.min(255, g[i]! + (seed % 13) - 6))
    }
    const r = detectWallSegments(g, w, h, { minLen: 30 })
    const horiz = r.segments.filter((s) => Math.abs(s.a.y - s.b.y) < 2 && Math.abs(s.b.x - s.a.x) > 150)
    const ys = horiz.map((s) => (s.a.y + s.b.y) / 2)
    // lica ściany na konturach (górne ~100, dolne ~130), a nie w środku kreskowania
    expect(ys.some((y) => Math.abs(y - 100) <= 2)).toBe(true)
    expect(ys.some((y) => Math.abs(y - 130) <= 2)).toBe(true)
    expect(ys.some((y) => y > 106 && y < 124)).toBe(false)
    // linia wymiarowa, ukośne linie mebli i napis nie są ścianami
    expect(r.segments.some((s) => Math.abs(s.a.y - 61) < 4 && Math.abs(s.b.y - 61) < 4)).toBe(false)
    expect(r.segments.some((s) => Math.min(s.a.y, s.b.y) > 180)).toBe(false)
  })

  it('blade zdjęcie (tusz jasnoszary) – kontrast wyrównany, grube ściany dalej wykrywane', () => {
    const { g, w, h } = plan()
    for (let i = 0; i < g.length; i++) g[i] = Math.round(255 - (255 - g[i]!) * 0.4) // wyblakłe: ściany ~165
    const r = detectWallSegments(g, w, h, { minLen: 30 })
    const ys = new Set(r.segments.filter((s) => Math.abs(s.a.y - s.b.y) < 2).map((s) => Math.round((s.a.y + s.b.y) / 2)))
    expect([40, 48, 252, 260].every((y) => ys.has(y))).toBe(true)
  })
})
