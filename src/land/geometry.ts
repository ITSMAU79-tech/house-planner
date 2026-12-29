// Tiny geometry helper for the land check. No imports so it can be tested
// with plain Node.

export type Pt = { x: number; y: number }

/** Ray-casting point-in-polygon test. Points exactly on an edge count as inside. */
export function pointInPolygon(p: Pt, poly: Pt[]): boolean {
  let inside = false
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const a = poly[i]
    const b = poly[j]
    const cross = (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x)
    const onSeg =
      Math.abs(cross) < 1e-6 &&
      p.x >= Math.min(a.x, b.x) - 1e-6 && p.x <= Math.max(a.x, b.x) + 1e-6 &&
      p.y >= Math.min(a.y, b.y) - 1e-6 && p.y <= Math.max(a.y, b.y) + 1e-6
    if (onSeg) return true
    if (a.y > p.y !== b.y > p.y && p.x < ((b.x - a.x) * (p.y - a.y)) / (b.y - a.y) + a.x) inside = !inside
  }
  return inside
}

/** True when every corner of the building lies inside (or on) the plot boundary. */
export function footprintInsideBoundary(footprint: Pt[], boundary: Pt[]): boolean {
  return footprint.length > 0 && boundary.length >= 3 && footprint.every((p) => pointInPolygon(p, boundary))
}
