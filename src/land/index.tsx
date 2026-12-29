import { useEffect, useMemo, useState } from 'react'
import { sitePolygon, type Plan } from '../model'
import { computePlanSummary } from '../stats'
import { Button, Card } from '../ui'
import {
  assessLand,
  SOIL_OPTIONS,
  type FloodRisk,
  type Slope,
  type SoilType,
  type SeismicZone,
  type Verdict,
  type YesNoUnknown,
} from './assess'
import { footprintInsideBoundary } from './geometry'
import { findOverlaps } from './mapCheck'
import { scanMap } from './osm'
import './land.css'

type Form = {
  floors: string
  maxCoveragePct: string
  maxFsi: string
  minSetbackM: string
  residentialZone: YesNoUnknown
  titleVerified: YesNoUnknown
  roadAccess: YesNoUnknown
  soil: SoilType
  bearing: string
  waterTable: string
  flood: FloodRisk
  slope: Slope
  seismic: SeismicZone
}

const DEFAULTS: Form = {
  floors: '1',
  maxCoveragePct: '',
  maxFsi: '',
  minSetbackM: '',
  residentialZone: 'unknown',
  titleVerified: 'unknown',
  roadAccess: 'unknown',
  soil: 'unknown',
  bearing: '',
  waterTable: '',
  flood: 'unknown',
  slope: 'unknown',
  seismic: 'unknown',
}

const STORE_KEY = 'house-land-check-v1'

function loadForm(): Form {
  try {
    const raw = localStorage.getItem(STORE_KEY)
    return raw ? { ...DEFAULTS, ...(JSON.parse(raw) as Partial<Form>) } : DEFAULTS
  } catch {
    return DEFAULTS
  }
}

const toNum = (s: string): number | null => {
  const v = Number(s.trim().replace(',', '.'))
  return s.trim() !== '' && Number.isFinite(v) && v >= 0 ? v : null
}

const YES_NO: [YesNoUnknown, string][] = [
  ['unknown', 'Not sure'],
  ['yes', 'Yes'],
  ['no', 'No'],
]

const VERDICT: Record<Verdict, { tone: string; label: string }> = {
  suitable: { tone: 'ok', label: 'Suitable (preliminary)' },
  conditional: { tone: 'warn', label: 'Suitable with conditions' },
  not_suitable: { tone: 'fail', label: 'Not suitable as designed' },
  insufficient: { tone: 'unknown', label: 'Needs more information' },
}

function Select<T extends string>(props: {
  label: string
  hint?: string
  value: T
  onChange: (v: T) => void
  options: [T, string][]
}) {
  return (
    <label className="land-field">
      <span className="land-field__label">{props.label}</span>
      <select className="land-control" value={props.value} onChange={(e) => props.onChange(e.target.value as T)}>
        {props.options.map(([v, l]) => (
          <option key={v} value={v}>
            {l}
          </option>
        ))}
      </select>
      {props.hint && <span className="land-field__hint">{props.hint}</span>}
    </label>
  )
}

function NumberField(props: { label: string; hint?: string; unit?: string; value: string; onChange: (v: string) => void }) {
  return (
    <label className="land-field">
      <span className="land-field__label">
        {props.label}
        {props.unit ? ` (${props.unit})` : ''}
      </span>
      <input
        className="land-control"
        inputMode="decimal"
        placeholder="leave blank if unknown"
        value={props.value}
        onChange={(e) => props.onChange(e.target.value)}
      />
      {props.hint && <span className="land-field__hint">{props.hint}</span>}
    </label>
  )
}

export default function LandPage({ plan }: { plan: Plan }) {
  const [form, setForm] = useState<Form>(loadForm)
  const set = <K extends keyof Form>(key: K, value: Form[K]) => setForm((f) => ({ ...f, [key]: value }))

  useEffect(() => {
    try {
      localStorage.setItem(STORE_KEY, JSON.stringify(form))
    } catch {
      return
    }
  }, [form])

  const [scan, setScan] = useState<{ roads: string[]; buildings: string[]; seen: number; key: string } | null>(null)
  const [scanState, setScanState] = useState<'idle' | 'busy' | string>('idle')
  const geo = plan.site.geo
  const plotKey = JSON.stringify([plan.site.boundary, plan.site.width, plan.site.depth, geo])
  const scanFresh = scan !== null && scan.key === plotKey

  const runScan = async () => {
    if (!geo) return
    setScanState('busy')
    try {
      const ring = sitePolygon(plan.site)
      const found = await scanMap(ring, { lat: geo.lat, lng: geo.lng, rotationDeg: geo.rotationDeg ?? 0 })
      const hits = findOverlaps(ring, found.objects)
      setScan({
        roads: hits.filter((h) => h.kind === 'road').map((h) => h.label),
        buildings: hits.filter((h) => h.kind === 'building').map((h) => h.label),
        seen: found.objects.length,
        key: plotKey,
      })
      setScanState('idle')
    } catch (err) {
      setScanState(err instanceof Error ? err.message : 'Map check failed')
    }
  }

  const summary = useMemo(() => computePlanSummary(plan), [plan])
  const boundary = useMemo(() => sitePolygon(plan.site), [plan.site])

  const measured = useMemo(() => {
    const b = summary.buildings
    const gaps = b.flatMap((x) => x.clearances.filter((c) => c.target !== 'building').map((c) => c.distanceM))
    return {
      hasBuilding: b.length > 0,
      inside: b.every((x) => footprintInsideBoundary(x.footprint, boundary)),
      closestM: gaps.length ? Math.min(...gaps) : null,
      plotAreaM2: summary.site.areaM2,
      builtM2: summary.site.builtM2,
    }
  }, [summary, boundary])

  const floors = Math.min(10, Math.max(1, Math.round(toNum(form.floors) ?? 1)))

  const result = useMemo(
    () =>
      assessLand({
        hasBuilding: measured.hasBuilding,
        plotAreaM2: measured.plotAreaM2,
        builtM2: measured.builtM2,
        buildingsInsidePlot: measured.inside,
        closestToBoundaryM: measured.closestM,
        floors,
        residentialZone: form.residentialZone,
        titleVerified: form.titleVerified,
        roadAccess: form.roadAccess,
        soil: form.soil,
        bearingKnM2: toNum(form.bearing),
        waterTableM: toNum(form.waterTable),
        flood: form.flood,
        slope: form.slope,
        seismic: form.seismic,
        maxCoveragePct: toNum(form.maxCoveragePct),
        maxFsi: toNum(form.maxFsi),
        minSetbackM: toNum(form.minSetbackM),
        mapOverlap: scanFresh ? scan : null,
      }),
    [measured, floors, form, scan, scanFresh],
  )

  const v = VERDICT[result.verdict]
  const fails = result.findings.filter((f) => f.severity === 'fail')
  const conditions = result.findings.filter((f) => f.severity === 'condition')
  const passed = result.findings.filter((f) => f.severity === 'ok')

  return (
    <div className="land">
      <Card className="land__form">
        <h2 className="land__title">Land check</h2>
        <p className="muted land__intro">
          Compares your plot with the house you drew, plus the ground and local-rule facts you enter. Leave anything you do not know blank.
        </p>

        <h3 className="land__group">Plot against the map</h3>
        {geo ? (
          <>
            <p className="muted land__intro">
              Looks up houses and roads from OpenStreetMap around your plot and checks that the plot outline does not overlap them. Needs internet.
            </p>
            <Button variant="primary" onClick={() => void runScan()} disabled={scanState === 'busy'}>
              {scanState === 'busy' ? 'Checking…' : scan && !scanFresh ? 'Plot changed - check again' : 'Check plot against map'}
            </Button>
            {scanState !== 'idle' && scanState !== 'busy' && <p className="land__intro">{scanState}</p>}
          </>
        ) : (
          <p className="muted land__intro">Place the plot on the Map tab first (use the map to set where your land is). Then come back and run this check.</p>
        )}

        <h3 className="land__group">Your project</h3>
        <NumberField label="Number of floors" value={form.floors} onChange={(x) => set('floors', x)} hint="The planner draws one floor; upper floors are assumed to repeat it." />

        <h3 className="land__group">Local rules (from your municipal bylaws)</h3>
        <NumberField label="Maximum ground coverage" unit="%" value={form.maxCoveragePct} onChange={(x) => set('maxCoveragePct', x)} />
        <NumberField label="Maximum FSI / FAR" value={form.maxFsi} onChange={(x) => set('maxFsi', x)} hint="Built-up area divided by plot area." />
        <NumberField label="Minimum setback from plot edge" unit="m" value={form.minSetbackM} onChange={(x) => set('minSetbackM', x)} />

        <h3 className="land__group">Site facts</h3>
        <Select label="Is the plot in a residential zone?" value={form.residentialZone} onChange={(x) => set('residentialZone', x)} options={YES_NO} />
        <Select label="Is the legal title verified?" value={form.titleVerified} onChange={(x) => set('titleVerified', x)} options={YES_NO} />
        <Select label="Does the plot have road access?" value={form.roadAccess} onChange={(x) => set('roadAccess', x)} options={YES_NO} />

        <h3 className="land__group">Ground conditions (soil test or site survey)</h3>
        <Select
          label="Soil type"
          value={form.soil}
          onChange={(x) => set('soil', x)}
          options={Object.entries(SOIL_OPTIONS) as [SoilType, string][]}
        />
        <NumberField label="Safe bearing capacity" unit="kN/m²" value={form.bearing} onChange={(x) => set('bearing', x)} hint="From a soil test report." />
        <NumberField label="Water table depth" unit="m" value={form.waterTable} onChange={(x) => set('waterTable', x)} />
        <Select
          label="Flood risk"
          value={form.flood}
          onChange={(x) => set('flood', x)}
          options={[
            ['unknown', 'Not sure'],
            ['none', 'No known flooding'],
            ['seasonal', 'Floods in some seasons'],
            ['high', 'High risk / frequent'],
          ]}
        />
        <Select
          label="Slope of the land"
          value={form.slope}
          onChange={(x) => set('slope', x)}
          options={[
            ['unknown', 'Not sure'],
            ['flat', 'Flat'],
            ['gentle', 'Gentle'],
            ['moderate', 'Moderate'],
            ['steep', 'Steep'],
          ]}
        />
        <Select
          label="Seismic zone"
          value={form.seismic}
          onChange={(x) => set('seismic', x)}
          options={[
            ['unknown', 'Not sure'],
            ['II', 'Zone II'],
            ['III', 'Zone III'],
            ['IV', 'Zone IV'],
            ['V', 'Zone V'],
          ]}
        />
      </Card>

      <div className="land__result">
        <Card className={`land-verdict land-verdict--${v.tone}`}>
          <div className="land-verdict__label">{v.label}</div>
          <div className="land-verdict__headline">{result.headline}</div>
        </Card>

        <Card>
          <h3 className="land__group">Measured from your plan</h3>
          {measured.hasBuilding ? (
            <dl className="land-facts">
              <dt>Plot area</dt>
              <dd>{measured.plotAreaM2.toFixed(0)} m²</dd>
              <dt>Building footprint</dt>
              <dd>{measured.builtM2.toFixed(1)} m²</dd>
              <dt>Plot coverage</dt>
              <dd>{result.measured.coveragePct === null ? '—' : `${result.measured.coveragePct.toFixed(1)} %`}</dd>
              <dt>FSI with {floors} floor(s)</dt>
              <dd>{result.measured.fsi === null ? '—' : result.measured.fsi.toFixed(2)}</dd>
              <dt>Closest building to plot edge</dt>
              <dd>{measured.closestM === null ? '—' : `${measured.closestM.toFixed(2)} m`}</dd>
            </dl>
          ) : (
            <p className="muted">No closed building found. Draw walls that form rooms in the Plan tab.</p>
          )}
        </Card>

        {fails.length > 0 && (
          <Card>
            <h3 className="land__group land__group--fail">Blocking issues</h3>
            <ul className="land-list">
              {fails.map((f) => (
                <li key={f.id}>
                  <strong>{f.title}.</strong> {f.detail}
                </li>
              ))}
            </ul>
          </Card>
        )}

        {conditions.length > 0 && (
          <Card>
            <h3 className="land__group land__group--warn">Conditions to resolve</h3>
            <ul className="land-list">
              {conditions.map((f) => (
                <li key={f.id}>
                  <strong>{f.title}.</strong> {f.detail}
                </li>
              ))}
            </ul>
          </Card>
        )}

        {result.missing.length > 0 && (
          <Card>
            <h3 className="land__group">Still to find out</h3>
            <ul className="land-list">
              {result.missing.map((m) => (
                <li key={m.id}>
                  {m.label}
                  {m.key ? <strong> (required for a verdict)</strong> : null}
                </li>
              ))}
            </ul>
          </Card>
        )}

        {passed.length > 0 && (
          <Card>
            <h3 className="land__group land__group--ok">Checks passed</h3>
            <ul className="land-list">
              {passed.map((f) => (
                <li key={f.id}>
                  <strong>{f.title}.</strong> {f.detail}
                </li>
              ))}
            </ul>
          </Card>
        )}

        <p className="muted land__disclaimer">{result.disclaimer}</p>
      </div>
    </div>
  )
}
