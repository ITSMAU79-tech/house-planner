// Run: node scripts/land-test.mts
import assert from 'node:assert/strict'
import { assessLand, THRESHOLDS, type LandInput } from '../src/land/assess.ts'
import { footprintInsideBoundary, pointInPolygon } from '../src/land/geometry.ts'

// A complete, healthy plot. Every test changes one thing from this.
const GOOD: LandInput = {
  hasBuilding: true, plotAreaM2: 400, builtM2: 120, buildingsInsidePlot: true, closestToBoundaryM: 3.5,
  floors: 2, residentialZone: 'yes', titleVerified: 'yes', roadAccess: 'yes', soil: 'hard_murum',
  bearingKnM2: 180, waterTableM: 5, flood: 'none', slope: 'flat', seismic: 'III',
  maxCoveragePct: 60, maxFsi: 1.5, minSetbackM: 3,
}
const run = (change: Partial<LandInput>) => assessLand({ ...GOOD, ...change })
const find = (a: ReturnType<typeof assessLand>, id: string) => a.findings.find((f) => f.id === id)

// --- verdicts
assert.equal(assessLand(GOOD).verdict, 'suitable')
assert.equal(run({ soil: 'black_cotton' }).verdict, 'conditional')
assert.equal(run({ soil: 'filled' }).verdict, 'not_suitable')
assert.equal(run({ flood: 'high' }).verdict, 'not_suitable')
assert.equal(run({ flood: 'seasonal' }).verdict, 'conditional')
assert.equal(run({ residentialZone: 'no' }).verdict, 'not_suitable')
assert.equal(run({ slope: 'steep' }).verdict, 'not_suitable')
assert.equal(run({ slope: 'moderate' }).verdict, 'conditional')
assert.equal(run({ seismic: 'V' }).verdict, 'conditional')
assert.equal(run({ titleVerified: 'no' }).verdict, 'conditional')
assert.equal(run({ roadAccess: 'no' }).verdict, 'conditional')

// --- missing key information gives "insufficient", never a false "suitable"
for (const key of [{ soil: 'unknown' }, { flood: 'unknown' }, { residentialZone: 'unknown' }] as Partial<LandInput>[]) {
  assert.equal(run(key).verdict, 'insufficient', JSON.stringify(key))
}
assert.equal(run({ hasBuilding: false }).verdict, 'insufficient')
// optional unknowns are listed but do not block
const optional = run({ seismic: 'unknown', slope: 'unknown', bearingKnM2: null, waterTableM: null })
assert.equal(optional.verdict, 'suitable')
assert.ok(optional.missing.length >= 4 && optional.missing.every((m) => !m.key))
// a blocking issue wins over missing information
assert.equal(run({ soil: 'unknown', flood: 'high' }).verdict, 'not_suitable')

// --- plan comparison rules
assert.equal(run({ buildingsInsidePlot: false }).verdict, 'not_suitable')
assert.equal(run({ closestToBoundaryM: 2.9 }).verdict, 'not_suitable')
assert.equal(find(run({ closestToBoundaryM: 3 }), 'setback')?.severity, 'ok')
assert.equal(run({ builtM2: 260 }).verdict, 'not_suitable') // 65% > 60%
assert.equal(find(run({ builtM2: 240 }), 'coverage')?.severity, 'ok') // exactly 60%
assert.equal(run({ floors: 4, builtM2: 160 }).verdict, 'not_suitable') // FSI 1.6 > 1.5
assert.equal(find(run({ floors: 3, builtM2: 200 }), 'fsi')?.severity, 'ok') // FSI 1.5
assert.equal(run({ maxCoveragePct: null, maxFsi: null, minSetbackM: null }).measured.coveragePct, 30)
assert.equal(assessLand({ ...GOOD, plotAreaM2: 0 }).measured.coveragePct, null)

// --- bearing capacity thresholds
assert.equal(find(run({ bearingKnM2: THRESHOLDS.bearingFailBelow - 1 }), 'bearing')?.severity, 'fail')
assert.equal(find(run({ bearingKnM2: THRESHOLDS.bearingFailBelow }), 'bearing')?.severity, 'condition')
assert.equal(find(run({ bearingKnM2: 99 }), 'bearing')?.severity, 'condition')
assert.equal(find(run({ bearingKnM2: 100, floors: 2 }), 'bearing')?.severity, 'ok')
assert.equal(find(run({ bearingKnM2: 120, floors: 3 }), 'bearing')?.severity, 'condition')
assert.equal(find(run({ bearingKnM2: 150, floors: 3 }), 'bearing')?.severity, 'ok')
assert.equal(find(run({ waterTableM: 1.4 }), 'water')?.severity, 'condition')
assert.equal(find(run({ waterTableM: 1.5 }), 'water')?.severity, 'ok')

// --- wording stays honest
assert.match(assessLand(GOOD).disclaimer, /does not replace/)
assert.match(assessLand(GOOD).headline, /Preliminary/)

// --- geometry
const plot = [{ x: 0, y: 0 }, { x: 20000, y: 0 }, { x: 20000, y: 20000 }, { x: 0, y: 20000 }]
const house = (x: number, y: number, s: number) => [{ x, y }, { x: x + s, y }, { x: x + s, y: y + s }, { x, y: y + s }]
assert.ok(pointInPolygon({ x: 10000, y: 10000 }, plot))
assert.ok(pointInPolygon({ x: 0, y: 5000 }, plot)) // on the edge
assert.ok(!pointInPolygon({ x: -1, y: 5000 }, plot))
assert.ok(footprintInsideBoundary(house(5000, 5000, 8000), plot))
assert.ok(!footprintInsideBoundary(house(15000, 5000, 8000), plot)) // sticks out on the right
assert.ok(!footprintInsideBoundary([], plot))
const lShape = [{ x: 0, y: 0 }, { x: 20000, y: 0 }, { x: 20000, y: 8000 }, { x: 8000, y: 8000 }, { x: 8000, y: 20000 }, { x: 0, y: 20000 }]
assert.ok(footprintInsideBoundary(house(1000, 1000, 5000), lShape))
assert.ok(!footprintInsideBoundary(house(12000, 12000, 3000), lShape)) // in the missing corner

console.log('land-test: all checks passed')
