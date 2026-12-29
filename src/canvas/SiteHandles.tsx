import { Circle, Line } from 'react-konva'
import type { KonvaEventObject } from 'konva/lib/Node'
import { distanceToSegment, type Point } from '../model'
import { canvasTheme } from './theme'

type Props = {
  ring: Point[]
  scale: number
  onVertexDown: (index: number) => void
  onVertexDblClick: (index: number) => void
  onSideDblClick: (index: number, at: Point) => void
  worldPointer: () => Point | null
}

/** Drag handles for the site (land) outline: drag a corner, double-click an edge to add one, double-click a corner to remove it. */
export function SiteHandles({ ring, scale, onVertexDown, onVertexDblClick, onSideDblClick, worldPointer }: Props) {
  const px = 1 / scale
  const cursor = (value: string) => (e: KonvaEventObject<MouseEvent>) => {
    const st = e.target.getStage()
    if (st) st.container().style.cursor = value
  }
  return (
    <>
      <Line
        points={ring.flatMap((p) => [p.x, p.y])}
        closed
        stroke="rgba(0,0,0,0.001)"
        strokeWidth={12 * px}
        fillEnabled={false}
        onDblClick={(e) => {
          e.cancelBubble = true
          const p = worldPointer()
          if (!p) return
          let best = -1
          let bestD = Infinity
          ring.forEach((a, i) => {
            const d = distanceToSegment(p, a, ring[(i + 1) % ring.length])
            if (d < bestD) {
              bestD = d
              best = i
            }
          })
          if (best >= 0 && bestD < 14 * px) onSideDblClick(best, p)
        }}
      />
      {ring.map((p, i) => (
        <Circle
          key={i}
          x={p.x}
          y={p.y}
          radius={7 * px}
          fill="#ffffff"
          stroke={canvasTheme.accent}
          strokeWidth={2.5 * px}
          hitStrokeWidth={12 * px}
          onMouseDown={(e) => {
            if (e.evt.button !== 0) return
            e.cancelBubble = true
            onVertexDown(i)
          }}
          onDblClick={(e) => {
            e.cancelBubble = true
            onVertexDblClick(i)
          }}
          onMouseEnter={cursor('move')}
          onMouseLeave={cursor('')}
        />
      ))}
    </>
  )
}
