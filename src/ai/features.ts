import type { Plan } from '../model'
import { computePlanSummary } from '../stats'

export type MlFeatures = {
  footprint_m2: number
  floors: number
  rooms: number
  baths: number
  bedrooms: number
  exterior_perimeter_m: number
  partitions_length_m: number
  wall_height_m: number
  doors: number
  windows: number
  glazing_m2: number
  room_floor_area_m2: number
}

const round = (n: number, digits = 2) => {
  const k = 10 ** digits
  return Math.round(n * k) / k
}

// Reads the main house from the plan. Returns null if the plan has no closed house outline yet.
export function featuresFromPlan(plan: Plan): MlFeatures | null {
  const summary = computePlanSummary(plan)
  const houses = summary.buildings.filter((b) => b.kind === 'house')
  const pool = houses.length ? houses : summary.buildings
  const b = pool.reduce<(typeof pool)[number] | null>((m, x) => (!m || x.footprintM2 > m.footprintM2 ? x : m), null)
  if (!b || b.footprintM2 <= 0) return null
  const roomArea = b.rooms.reduce((s, r) => s + r.areaM2, 0)
  return {
    footprint_m2: round(b.footprintM2),
    floors: 1,
    rooms: Math.max(1, b.rooms.length),
    baths: b.baths,
    bedrooms: b.bedrooms,
    exterior_perimeter_m: round(b.exteriorPerimeterM),
    partitions_length_m: round(b.partitionsLengthM),
    wall_height_m: Math.min(6, Math.max(2, round(b.heightM))),
    doors: b.doors,
    windows: b.windows,
    glazing_m2: round(b.glazingM2),
    room_floor_area_m2: round(Math.min(Math.max(roomArea, 5), b.footprintM2)),
  }
}
