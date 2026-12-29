// Loads houses and roads around the plot from OpenStreetMap (Overpass API)
// and converts them to plan coordinates. OpenStreetMap is volunteer-made:
// many Indian plots have missing houses or roads, so "nothing found" never
// proves that the land is free.

import { lngLatToPlan, planToLngLat, type Geo } from '../map/geo'
import type { Point } from '../model'
import type { MapObject } from './mapCheck'

// Half road width in mm by OpenStreetMap "highway" value. Types not listed (footways, paths, steps) are ignored.
const HALF_WIDTH_MM: Record<string, number> = {
  motorway: 12000, trunk: 10000, primary: 8000, secondary: 7000, tertiary: 6000,
  unclassified: 4000, residential: 4000, living_street: 3000, service: 2500, track: 2000,
  motorway_link: 6000, trunk_link: 5000, primary_link: 5000, secondary_link: 4000, tertiary_link: 4000,
}

type OsmWay = { id: number; tags?: Record<string, string>; geometry?: { lat: number; lon: number }[] }

export type MapScan = { objects: MapObject[]; buildingsSeen: number; roadsSeen: number }

export function scanBox(ring: Point[], geo: Geo, marginM = 30): [number, number, number, number] {
  const ll = ring.map((p) => planToLngLat(p, geo))
  const lats = ll.map((p) => p[1])
  const lngs = ll.map((p) => p[0])
  const pad = marginM / 111000
  return [Math.min(...lats) - pad, Math.min(...lngs) - pad, Math.max(...lats) + pad, Math.max(...lngs) + pad]
}

export function parseWays(ways: OsmWay[], geo: Geo): MapScan {
  const objects: MapObject[] = []
  let buildingsSeen = 0
  let roadsSeen = 0
  for (const w of ways) {
    const pts = (w.geometry ?? []).map((g) => lngLatToPlan([g.lon, g.lat], geo))
    const tags = w.tags ?? {}
    if (tags.building && pts.length >= 4) {
      buildingsSeen += 1
      objects.push({ kind: 'building', label: tags.name ? `Building "${tags.name}"` : 'Mapped building', points: pts.slice(0, -1) })
    } else if (tags.highway && HALF_WIDTH_MM[tags.highway] && pts.length >= 2) {
      roadsSeen += 1
      objects.push({ kind: 'road', label: tags.name ? `Road "${tags.name}"` : `Road (${tags.highway})`, points: pts, halfWidthMm: HALF_WIDTH_MM[tags.highway] })
    }
  }
  return { objects, buildingsSeen, roadsSeen }
}

async function askServer(query: string, signal?: AbortSignal): Promise<OsmWay[]> {
  let res: Response
  try {
    res = await fetch('/api/osm.php', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query }),
      signal,
    })
  } catch (err) {
    if (signal?.aborted) throw err
    throw new Error('Could not reach your planner server. Check that the PHP window (npm run dev:api) is running.')
  }
  const text = await res.text()
  let json: { elements?: OsmWay[]; remark?: string; message?: string }
  try {
    json = JSON.parse(text)
  } catch {
    throw new Error(`Unexpected answer from your planner server (status ${res.status})`)
  }
  if (!res.ok) throw new Error(json.message || `The map check failed (status ${res.status})`)
  if (json.remark && !json.elements?.length) {
    throw new Error(`The map data server reported a problem: ${json.remark.slice(0, 160)}`)
  }
  return json.elements ?? []
}

export async function scanMap(ring: Point[], geo: Geo, signal?: AbortSignal): Promise<MapScan> {
  const box = scanBox(ring, geo)
  if (box.some((v) => !Number.isFinite(v)) || box[0] < -85 || box[2] > 85 || box[1] < -180 || box[3] > 180) {
    throw new Error('The plot location is not valid. Place the plot on the Map tab again.')
  }
  const [s, w, n, e] = box.map((v) => v.toFixed(6))
  const query = `[out:json][timeout:25];(way["building"](${s},${w},${n},${e});way["highway"](${s},${w},${n},${e}););out geom;`
  return parseWays(await askServer(query, signal), geo)
}
