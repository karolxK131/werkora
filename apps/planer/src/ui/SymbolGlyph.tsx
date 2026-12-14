import { memo } from 'react'
import type { SymbolDef } from '../symbols/types'

export const DEFAULT_STROKE_MM = 0.25

/** Rysuje prymitywy symbolu w jego lokalnym układzie (mm). */
/**
 * `upright`: obrót elementu – napisy w symbolu obrócone „do góry nogami” (90° < obrót < 270°)
 * obracane są o 180° w miejscu, żeby dało się je czytać (np. „2” w gnieździe podwójnym na ścianie od góry).
 */
import { flipAnchor, textUpsideDown, TEXT_MID } from '../symbols/upright'

export const SymbolGlyph = memo(function SymbolGlyph({ def, color = '#c00000', rotation = 0 }: { def: SymbolDef; color?: string; rotation?: number }) {
  const flip = textUpsideDown(rotation)
  return (
    <g stroke={color} fill="none" strokeWidth={DEFAULT_STROKE_MM} strokeLinecap="round" strokeLinejoin="round">
      {def.body.map((p, i) =>
        p.k === 'path' ? (
          <path key={i} d={p.d} fill={p.fill === 'solid' ? color : 'none'} strokeWidth={p.w ?? DEFAULT_STROKE_MM} />
        ) : (
          <text key={i} x={p.x} y={p.y} fontSize={p.size} textAnchor={flip ? flipAnchor(p.anchor) : (p.anchor ?? 'middle')} transform={flip ? `rotate(180 ${p.x} ${p.y - p.size * TEXT_MID})` : undefined} fontWeight={p.bold ? 700 : 400} fill={color} stroke="none" fontFamily="Arial, Helvetica, sans-serif">
            {p.text}
          </text>
        ),
      )}
    </g>
  )
})

/** Miniatura symbolu do biblioteki. */
export function SymbolPreview({ def, size = 34 }: { def: SymbolDef; size?: number }) {
  const [x0, y0, x1, y1] = def.bounds
  const pad = 0.8
  const w = x1 - x0 + 2 * pad
  const h = y1 - y0 + 2 * pad
  const s = Math.max(w, h)
  const vb = `${x0 - pad - (s - w) / 2} ${y0 - pad - (s - h) / 2} ${s} ${s}`
  return (
    <svg width={size} height={size} viewBox={vb} aria-hidden>
      <SymbolGlyph def={def} color="currentColor" />
    </svg>
  )
}
