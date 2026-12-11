import { memo } from 'react'
import type { SymbolDef } from '../symbols/types'

export const DEFAULT_STROKE_MM = 0.25

/** Rysuje prymitywy symbolu w jego lokalnym układzie (mm). */
export const SymbolGlyph = memo(function SymbolGlyph({ def, color = '#c00000' }: { def: SymbolDef; color?: string }) {
  return (
    <g stroke={color} fill="none" strokeWidth={DEFAULT_STROKE_MM} strokeLinecap="round" strokeLinejoin="round">
      {def.body.map((p, i) =>
        p.k === 'path' ? (
          <path key={i} d={p.d} fill={p.fill === 'solid' ? color : 'none'} strokeWidth={p.w ?? DEFAULT_STROKE_MM} />
        ) : (
          <text key={i} x={p.x} y={p.y} fontSize={p.size} textAnchor={p.anchor ?? 'middle'} fontWeight={p.bold ? 700 : 400} fill={color} stroke="none" fontFamily="Arial, Helvetica, sans-serif">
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
