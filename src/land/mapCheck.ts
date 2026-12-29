// Overlap test between the plot and things found on the map (houses, roads).
// No imports, so it can be tested with plain Node (scripts/land-map-test.mts).
// All coordinates are plan millimetres.

import { pointInPolygon, type Pt } from './geometry.ts'

export type MapObject = {
  kind: 'building' | 'road'
  label: string
  /** Building outline (closed) or road centre line. */
  points: Pt[]
  /** Road only: half of the road width in mm. */
  halfWidthMm?: number
}

export type Overlap = { kind: 'building' | 'road'; label: string }

/** Roads closer than this to the plot edge are treated as "touching", not overlapping (map and satellite images are rarely aligned to the metre). */
export const ROAD_TOLERANCE_MM = 1000

function cross(o: Pt, a: Pt, b: Pt) {
  return (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x)
}

export function segmentsIntersect(a: Pt, b: Pt, c: Pt, d: Pt): boolean {
  const d1 = cross(c, d, a)
  const d2 = cross(c, d, b)
  const d3 = cross(a, b, c)
  const d4 = cross(a, b, d)
  return ((d1 > 0 && d2 < 0) || (d1 < 0 && d2 > 0)) && ((d3 > 0 && d4 < 0) || (d3 < 0 && d4 > 0))
}

function pointSegDist(p: Pt, a: Pt, b: Pt) {
  const dx = b.x - a.x
  const dy = b.y - a.y
  const l2 = dx * dx + dy * dy
  const t = l2 ? Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / l2)) : 0
  return Math.hypot(p.x - (a.x + t * dx), p.y - (a.y + t * dy))
}

export function segmentDistance(a: Pt, b: Pt, c: Pt, d: Pt): number {
  if (segmentsIntersect(a, b, c, d)) return 0
  return Math.min(pointSegDist(a, c, d), pointSegDist(b, c, d), pointSegDist(c, a, b), pointSegDist(d, a, b))
}

/** Two closed outlines overlap when an edge crosses, or one lies inside the other. */
export function polygonsOverlap(a: Pt[], b: Pt[]): boolean {
  if (a.length < 3 || b.length < 3) return false
  for (let i = 0; i < a.length; i += 1) {
    for (let j = 0; j < b.length; j += 1) {
      if (segmentsIntersect(a[i], a[(i + 1) % a.length], b[j], b[(j + 1) % b.length])) return true
    }
  }
  return pointInPolygon(a[0], b) || pointInPolygon(b[0], a)
}

/** A road overlaps the plot when its surface (centre line widened by half the width) reaches into the plot by more than the tolerance. */
export function roadOverlapsPlot(plot: Pt[], line: Pt[], halfWidthMm: number): boolean {
  if (plot.length < 3 || line.length < 2) return false
  const reach = Math.max(0, halfWidthMm - ROAD_TOLERANCE_MM)
  if (line.some((p) => pointInPolygon(p, plot))) return true
  for (let i = 0; i < line.length - 1; i += 1) {
    for (let j = 0; j < plot.length; j += 1) {
      if (segmentDistance(line[i], line[i + 1], plot[j], plot[(j + 1) % plot.length]) <= reach) return true
    }
  }
  return false
}

export function findOverlaps(plot: Pt[], objects: MapObject[]): Overlap[] {
  const out: Overlap[] = []
  for (const o of objects) {
    const hit = o.kind === 'building' ? polygonsOverlap(plot, o.points) : roadOverlapsPlot(plot, o.points, o.halfWidthMm ?? 3000)
    if (hit) out.push({ kind: o.kind, label: o.label })
  }
  return out
}
