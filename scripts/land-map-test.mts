import assert from 'node:assert/strict'
import { findOverlaps, polygonsOverlap, roadOverlapsPlot } from '../src/land/mapCheck.ts'
import { assessLand } from '../src/land/assess.ts'

const sq = (x: number, y: number, s: number) => [
  { x, y }, { x: x + s, y }, { x: x + s, y: y + s }, { x, y: y + s },
]
const plot = sq(0, 0, 20000) // 20 m x 20 m

// houses
assert.equal(polygonsOverlap(plot, sq(15000, 15000, 10000)), true, 'partial overlap')
assert.equal(polygonsOverlap(plot, sq(5000, 5000, 3000)), true, 'house inside plot')
assert.equal(polygonsOverlap(plot, sq(-5000, 5000, 30000)), true, 'plot inside house')
assert.equal(polygonsOverlap(plot, sq(25000, 0, 5000)), false, 'separate house')

// roads (residential: half width 4 m)
const through = [{ x: -5000, y: 10000 }, { x: 25000, y: 10000 }]
assert.equal(roadOverlapsPlot(plot, through, 4000), true, 'road crossing plot')
const beside = [{ x: -10000, y: -5000 }, { x: 30000, y: -5000 }] // 5 m outside the edge, reach 3 m
assert.equal(roadOverlapsPlot(plot, beside, 4000), false, 'road beside plot')
const touching = [{ x: -10000, y: -3500 }, { x: 30000, y: -3500 }] // 3.5 m outside: inside 4 m half width but within tolerance reach 3 m? 3.5 > 3
assert.equal(roadOverlapsPlot(plot, touching, 4000), false, 'road surface just touches the edge')
const biting = [{ x: -10000, y: -2000 }, { x: 30000, y: -2000 }]
assert.equal(roadOverlapsPlot(plot, biting, 4000), true, 'road surface bites into plot')

const hits = findOverlaps(plot, [
  { kind: 'building', label: 'B1', points: sq(15000, 15000, 10000) },
  { kind: 'road', label: 'R1', points: through, halfWidthMm: 4000 },
  { kind: 'road', label: 'R2', points: beside, halfWidthMm: 4000 },
])
assert.deepEqual(hits.map((h) => h.label), ['B1', 'R1'])

// assessment wiring
const base = {
  hasBuilding: true, plotAreaM2: 400, builtM2: 100, buildingsInsidePlot: true, closestToBoundaryM: 3,
  floors: 1, residentialZone: 'yes', titleVerified: 'yes', roadAccess: 'yes', soil: 'hard_murum',
  bearingKnM2: 200, waterTableM: 5, flood: 'none', slope: 'flat', seismic: 'III',
  maxCoveragePct: 60, maxFsi: 1.5, minSetbackM: 1.5,
} as const
const bad = assessLand({ ...base, mapOverlap: { roads: ['R1'], buildings: [], seen: 3 } })
assert.equal(bad.verdict, 'not_suitable')
assert.ok(bad.findings.some((f) => f.id === 'map' && f.severity === 'fail'))
const good = assessLand({ ...base, mapOverlap: { roads: [], buildings: [], seen: 3 } })
assert.ok(good.findings.some((f) => f.id === 'map' && f.severity === 'ok'))
const none = assessLand({ ...base })
assert.ok(none.missing.some((m) => m.id === 'map'))
console.log('land-map-test: all checks passed')
