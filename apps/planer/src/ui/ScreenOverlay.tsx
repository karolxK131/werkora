import { apply } from '../geometry/matrix'
import { viewMatrix } from '../geometry/view'
import { currentPageData, currentView, getEditorStore, useEditor } from '../store/editor'
import { useTransient } from '../store/transient'
import { selectionGeometry } from '../tools/handles'

/** Nakładka w przestrzeni ekranu: zaznaczenie, uchwyty, ramka, punkt przyciągania (stała grubość niezależnie od zoomu). */
export function ScreenOverlay() {
  useEditor((s) => s.selection)
  useEditor(currentView)
  const page = useEditor(currentPageData)
  const project = useEditor((s) => s.project)
  const preview = useTransient((s) => s.preview)
  const marquee = useTransient((s) => s.marquee)
  const snapPoint = useTransient((s) => s.snapPoint)
  const snapWall = useTransient((s) => s.snapWall)
  if (!page) return null
  const st = getEditorStore().getState()
  const geo = selectionGeometry(st, preview ?? project)
  const m = viewMatrix(currentView(st), page)
  const mq = marquee ? [apply(m, { x: marquee.x, y: marquee.y }), apply(m, { x: marquee.x + marquee.width, y: marquee.y + marquee.height })] : null
  const sp = snapPoint ? apply(m, snapPoint) : null
  const sw = snapWall ? [apply(m, snapWall.a), apply(m, snapWall.b)] as const : null
  return (
    <svg className="screen-overlay" data-testid="screen-overlay">
      {geo.outlines.map((o, i) => (
        <polygon key={i} points={o.map((p) => `${p.x},${p.y}`).join(' ')} fill="rgba(61,139,253,0.08)" stroke="#3d8bfd" strokeWidth={1} strokeDasharray="4 2" data-testid="sel-outline" />
      ))}
      {geo.rotate && geo.outlines[0] ? (
        <>
          <line x1={(geo.outlines[0][0]!.x + geo.outlines[0][1]!.x) / 2} y1={(geo.outlines[0][0]!.y + geo.outlines[0][1]!.y) / 2} x2={geo.rotate.x} y2={geo.rotate.y} stroke="#3d8bfd" />
          <circle cx={geo.rotate.x} cy={geo.rotate.y} r={5.5} fill="#fff" stroke="#3d8bfd" strokeWidth={1.5} data-testid="handle-rotate" />
        </>
      ) : null}
      {geo.vertices?.map((v, i) => <rect key={`v${i}`} x={v.x - 3.5} y={v.y - 3.5} width={7} height={7} fill="#fff" stroke="#3d8bfd" strokeWidth={1.2} data-testid="handle-vertex" />)}
      {geo.scale ? <rect x={geo.scale.x - 4.5} y={geo.scale.y - 4.5} width={9} height={9} fill="#fff" stroke="#3d8bfd" strokeWidth={1.5} data-testid="handle-scale" /> : null}
      {mq ? (
        <rect
          x={Math.min(mq[0]!.x, mq[1]!.x)}
          y={Math.min(mq[0]!.y, mq[1]!.y)}
          width={Math.abs(mq[1]!.x - mq[0]!.x)}
          height={Math.abs(mq[1]!.y - mq[0]!.y)}
          fill={marquee!.crossing ? 'rgba(63,185,80,0.10)' : 'rgba(61,139,253,0.10)'}
          stroke={marquee!.crossing ? '#3fb950' : '#3d8bfd'}
          strokeDasharray={marquee!.crossing ? '5 3' : undefined}
          data-testid="marquee"
        />
      ) : null}
      {sw ? <line x1={sw[0].x} y1={sw[0].y} x2={sw[1].x} y2={sw[1].y} stroke="#D97706" strokeWidth={3} strokeOpacity={0.55} strokeLinecap="round" data-testid="snap-wall" /> : null}
      {sp ? <rect x={sp.x - 5} y={sp.y - 5} width={10} height={10} fill="none" stroke="#D97706" strokeWidth={1.5} /> : null}
    </svg>
  )
}
