import { getSymbol, MM_TO_PT } from '../symbols/library'
import type { LegendElement, Project } from '../model/types'
import { LEGEND, legendEntries, legendSize } from '../reports/legend'
import { SymbolGlyph } from './SymbolGlyph'
import { DASH } from './ElementsOverlay'

const FONT = 'Arial, Helvetica, sans-serif'

export function LegendView({ el, project }: { el: LegendElement; project: Project }) {
  const entries = legendEntries(project, el)
  const size = legendSize(entries, 1)
  return (
    <g data-id={el.id} data-testid="el-legend" transform={`translate(${el.x} ${el.y}) scale(${el.scale})`}>
      <rect width={size.width} height={size.height} fill="#fff" stroke="#000" strokeWidth={0.6} />
      <text x={LEGEND.pad} y={LEGEND.pad + 9} fontSize={8} fontWeight={700} fontFamily={FONT}>{el.title}</text>
      <line x1={0} x2={size.width} y1={LEGEND.header + LEGEND.pad - 2} y2={LEGEND.header + LEGEND.pad - 2} stroke="#000" strokeWidth={0.4} />
      {entries.length === 0 ? <text x={LEGEND.pad} y={LEGEND.header + LEGEND.pad + 8} fontSize={6} fill="#777" fontFamily={FONT}>(brak elementów)</text> : null}
      {entries.map((e, i) => {
        const cy = LEGEND.header + LEGEND.pad + i * LEGEND.row + LEGEND.row / 2
        const ix = LEGEND.pad + LEGEND.icon / 2
        let icon: React.ReactNode = null
        if (e.kind === 'symbol') {
          const def = getSymbol(e.symbolId)
          if (def) {
            const [x0, y0, x1, y1] = def.bounds
            const k = Math.min(1, (LEGEND.row - 2) / ((y1 - y0) * MM_TO_PT), LEGEND.icon / ((x1 - x0) * MM_TO_PT)) * MM_TO_PT
            icon = (
              <g transform={`translate(${ix - ((x0 + x1) / 2) * k} ${cy - ((y0 + y1) / 2) * k}) scale(${k})`}>
                <SymbolGlyph def={def} color="#c00000" />
              </g>
            )
          }
        } else if (e.kind === 'line') {
          icon = <line x1={LEGEND.pad} x2={LEGEND.pad + LEGEND.icon} y1={cy} y2={cy} stroke={e.style.color} strokeWidth={Math.min(1.5, e.style.width)} strokeDasharray={DASH[e.style.dash]} />
        } else {
          icon = <rect x={LEGEND.pad + 2} y={cy - 3} width={LEGEND.icon - 4} height={6} fill={e.color} />
        }
        return (
          <g key={i}>
            {icon}
            <text x={LEGEND.pad + LEGEND.icon + 6} y={cy + 2.2} fontSize={6.2} fontFamily={FONT}>
              {e.label}
              {e.kind === 'symbol' ? <tspan fill="#666"> ({e.count} szt.)</tspan> : null}
            </text>
          </g>
        )
      })}
    </g>
  )
}
