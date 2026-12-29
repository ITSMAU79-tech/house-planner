// Land suitability screening: compares the plot with the house project and with
// the ground and local-rule facts the user enters.
//
// This is a RULE-BASED PRELIMINARY SCREENING, not machine learning and not a
// geotechnical report. Every rule is written out below so it can be read,
// questioned and changed. The thresholds are common rules of thumb for
// low-rise houses and must be confirmed by a structural / geotechnical
// engineer and the local authority.
//
// No imports, so this file can be tested with plain Node (scripts/land-test.mts).

export type YesNoUnknown = 'unknown' | 'yes' | 'no'
export type SoilType = 'unknown' | 'rock' | 'hard_murum' | 'gravel_sand' | 'silt_clay' | 'black_cotton' | 'filled'
export type FloodRisk = 'unknown' | 'none' | 'seasonal' | 'high'
export type Slope = 'unknown' | 'flat' | 'gentle' | 'moderate' | 'steep'
export type SeismicZone = 'unknown' | 'II' | 'III' | 'IV' | 'V'

export type LandInput = {
  // Measured automatically from the house plan
  hasBuilding: boolean
  plotAreaM2: number
  builtM2: number // total building footprint on the plot
  buildingsInsidePlot: boolean
  closestToBoundaryM: number | null // smallest gap from any building to the plot edge
  // Entered by the user
  floors: number
  residentialZone: YesNoUnknown
  titleVerified: YesNoUnknown
  roadAccess: YesNoUnknown
  soil: SoilType
  bearingKnM2: number | null
  waterTableM: number | null
  flood: FloodRisk
  slope: Slope
  seismic: SeismicZone
  maxCoveragePct: number | null
  maxFsi: number | null
  minSetbackM: number | null
  // Result of the map scan (OpenStreetMap). null = not run yet.
  mapOverlap?: { roads: string[]; buildings: string[]; seen: number } | null
}

export type Severity = 'fail' | 'condition' | 'ok'
export type Finding = { id: string; severity: Severity; title: string; detail: string }
export type Missing = { id: string; label: string; key: boolean }
export type Verdict = 'suitable' | 'conditional' | 'not_suitable' | 'insufficient'

export type Assessment = {
  verdict: Verdict
  headline: string
  findings: Finding[]
  missing: Missing[]
  measured: { coveragePct: number | null; fsi: number | null }
  disclaimer: string
}

// Rules of thumb (kN/m2 = safe bearing capacity of the soil; metres for depth).
export const THRESHOLDS = {
  bearingFailBelow: 50,
  bearingOkFrom: 100,
  bearingComfortFrom: 150, // wanted when the house has 3 or more floors
  shallowWaterTableM: 1.5,
} as const

export const DISCLAIMER =
  'Preliminary screening only. It does not replace a soil investigation by a geotechnical engineer, a structural design, a legal title check or approval from the local authority.'

const SOIL_LABEL: Record<SoilType, string> = {
  unknown: 'Unknown',
  rock: 'Rock',
  hard_murum: 'Hard murum / hard soil',
  gravel_sand: 'Gravel / dense sand',
  silt_clay: 'Soft silt or clay',
  black_cotton: 'Black cotton (expansive) soil',
  filled: 'Filled / made-up ground',
}
export const SOIL_OPTIONS = SOIL_LABEL

export function assessLand(i: LandInput): Assessment {
  const findings: Finding[] = []
  const missing: Missing[] = []
  const add = (id: string, severity: Severity, title: string, detail: string) =>
    findings.push({ id, severity, title, detail })
  const need = (id: string, label: string, key: boolean) => missing.push({ id, label, key })

  const plot = i.plotAreaM2 > 0 ? i.plotAreaM2 : null
  const coveragePct = plot && i.hasBuilding ? (i.builtM2 / plot) * 100 : null
  const fsi = plot && i.hasBuilding ? (i.builtM2 * i.floors) / plot : null
  const fmt = (n: number, d = 1) => n.toFixed(d)

  // ---- 1. The house on the plot (measured from the plan) -----------------
  if (!i.hasBuilding) {
    need('building', 'Draw a closed building (walls forming rooms) in the Plan tab', true)
  } else if (!i.buildingsInsidePlot) {
    add('fit', 'fail', 'Building is outside the plot',
      'Part of a building lies outside the plot boundary. Move or resize the house, or correct the boundary.')
  } else if (i.minSetbackM !== null && i.closestToBoundaryM !== null) {
    if (i.closestToBoundaryM < i.minSetbackM) {
      add('setback', 'fail', 'Setback too small',
        `The closest building is ${fmt(i.closestToBoundaryM, 2)} m from the plot edge; the required minimum is ${fmt(i.minSetbackM, 2)} m.`)
    } else {
      add('setback', 'ok', 'Setback satisfied',
        `Closest building is ${fmt(i.closestToBoundaryM, 2)} m from the plot edge (minimum ${fmt(i.minSetbackM, 2)} m).`)
    }
  } else {
    need('setback', 'Minimum setback from the plot boundary (from local bylaws)', false)
  }

  // ---- 1b. Plot against the map (roads and houses) ------------------------
  if (i.mapOverlap) {
    const hits = [...i.mapOverlap.roads, ...i.mapOverlap.buildings]
    if (hits.length > 0) {
      add('map', 'fail', 'Plot overlaps something on the map',
        `The drawn plot overlaps: ${hits.slice(0, 5).join('; ')}${hits.length > 5 ? ` and ${hits.length - 5} more` : ''}. Move or reshape the boundary, or check the survey.`)
    } else {
      add('map', 'ok', 'No overlap with mapped roads or houses',
        `${i.mapOverlap.seen} mapped road/house object(s) were checked nearby. OpenStreetMap can be incomplete, so confirm on site.`)
    }
  } else {
    need('map', 'Run the map check (needs the plot placed on the Map tab)', false)
  }

  // ---- 2. Local development rules ---------------------------------------
  if (coveragePct !== null && i.maxCoveragePct !== null) {
    if (coveragePct > i.maxCoveragePct) {
      add('coverage', 'fail', 'Plot coverage above the limit',
        `The house covers ${fmt(coveragePct)}% of the plot; the allowed maximum is ${fmt(i.maxCoveragePct)}%.`)
    } else {
      add('coverage', 'ok', 'Plot coverage within the limit',
        `The house covers ${fmt(coveragePct)}% of the plot (maximum ${fmt(i.maxCoveragePct)}%).`)
    }
  } else if (i.hasBuilding) {
    need('coverage', 'Maximum ground coverage % (from local bylaws)', false)
  }

  if (fsi !== null && i.maxFsi !== null) {
    if (fsi > i.maxFsi) {
      add('fsi', 'fail', 'Floor area ratio (FSI) above the limit',
        `Built-up area is ${fmt(fsi, 2)} times the plot area with ${i.floors} floor(s); the allowed maximum is ${fmt(i.maxFsi, 2)}.`)
    } else {
      add('fsi', 'ok', 'Floor area ratio (FSI) within the limit',
        `Built-up area is ${fmt(fsi, 2)} times the plot area (maximum ${fmt(i.maxFsi, 2)}).`)
    }
  } else if (i.hasBuilding) {
    need('fsi', 'Maximum FSI / FAR (from local bylaws)', false)
  }

  // ---- 3. Legal and access ----------------------------------------------
  if (i.residentialZone === 'no') {
    add('zoning', 'fail', 'Land is not zoned for residential use',
      'Building a house is not permitted unless the land use is changed by the authority.')
  } else if (i.residentialZone === 'yes') {
    add('zoning', 'ok', 'Residential land use', 'Plot is in a residential zone.')
  } else {
    need('zoning', 'Is the plot in a residential zone? (check the development plan)', true)
  }

  if (i.titleVerified === 'no') {
    add('title', 'condition', 'Land title not verified',
      'Complete legal due diligence (title, encumbrance, approvals) before spending on construction.')
  } else if (i.titleVerified === 'yes') {
    add('title', 'ok', 'Title verified', 'Legal title has been verified.')
  } else {
    need('title', 'Has the legal title been verified?', false)
  }

  if (i.roadAccess === 'no') {
    add('road', 'condition', 'No road access',
      'Materials and emergency vehicles need access. Secure a legal right of way first.')
  } else if (i.roadAccess === 'yes') {
    add('road', 'ok', 'Road access available', 'The plot has road access.')
  } else {
    need('road', 'Does the plot have road access?', false)
  }

  // ---- 4. Ground conditions ---------------------------------------------
  switch (i.soil) {
    case 'rock':
    case 'hard_murum':
    case 'gravel_sand':
      add('soil', 'ok', `Soil: ${SOIL_LABEL[i.soil]}`, 'Generally good for the foundations of a low-rise house.')
      break
    case 'silt_clay':
      add('soil', 'condition', 'Soil: soft silt or clay',
        'Soft soils settle. A structural engineer must design the foundation; a raft or pile foundation may be needed.')
      break
    case 'black_cotton':
      add('soil', 'condition', 'Soil: black cotton (expansive)',
        'This soil swells and shrinks with moisture and cracks buildings. Avoid shallow footings; use an engineered foundation.')
      break
    case 'filled':
      add('soil', 'fail', 'Soil: filled / made-up ground',
        'Not suitable as it is. The fill must be investigated and engineered (compaction or piles) before building.')
      break
    default:
      need('soil', 'Soil type (from a soil test or local geology)', true)
  }

  if (i.bearingKnM2 !== null) {
    const b = i.bearingKnM2
    const needComfort = i.floors >= 3
    if (b < THRESHOLDS.bearingFailBelow) {
      add('bearing', 'fail', 'Bearing capacity too low',
        `${fmt(b, 0)} kN/m2 is below ${THRESHOLDS.bearingFailBelow} kN/m2, which is too weak for ordinary foundations.`)
    } else if (b < THRESHOLDS.bearingOkFrom || (needComfort && b < THRESHOLDS.bearingComfortFrom)) {
      const want = needComfort ? THRESHOLDS.bearingComfortFrom : THRESHOLDS.bearingOkFrom
      add('bearing', 'condition', 'Bearing capacity is marginal',
        `${fmt(b, 0)} kN/m2 is below the ${want} kN/m2 rule of thumb for ${i.floors} floor(s). Foundation design needs special care.`)
    } else {
      add('bearing', 'ok', 'Bearing capacity adequate',
        `${fmt(b, 0)} kN/m2 meets the rule of thumb for ${i.floors} floor(s).`)
    }
  } else {
    need('bearing', 'Safe bearing capacity in kN/m2 (from a soil test report)', false)
  }

  if (i.waterTableM !== null) {
    if (i.waterTableM < THRESHOLDS.shallowWaterTableM) {
      add('water', 'condition', 'High water table',
        `Water at ${fmt(i.waterTableM, 1)} m depth. Plan for waterproofing and drainage; avoid a basement.`)
    } else {
      add('water', 'ok', 'Water table is deep enough', `Water table at ${fmt(i.waterTableM, 1)} m depth.`)
    }
  } else {
    need('water', 'Depth of the water table in metres', false)
  }

  if (i.flood === 'high') {
    add('flood', 'fail', 'High flood risk',
      'Not recommended. A flood-prone plot needs expert advice on plinth height and drainage before any design.')
  } else if (i.flood === 'seasonal') {
    add('flood', 'condition', 'Seasonal flooding',
      'Raise the plinth above the known flood level and provide surface drainage.')
  } else if (i.flood === 'none') {
    add('flood', 'ok', 'No known flood risk', 'No flooding reported for this plot.')
  } else {
    need('flood', 'Flood risk (ask neighbours, local authority or flood maps)', true)
  }

  if (i.slope === 'steep') {
    add('slope', 'fail', 'Steep slope',
      'Needs retaining walls or terracing designed by an engineer. Not suitable for a standard plan.')
  } else if (i.slope === 'moderate') {
    add('slope', 'condition', 'Moderate slope', 'Expect extra cutting, filling and retaining work.')
  } else if (i.slope === 'flat' || i.slope === 'gentle') {
    add('slope', 'ok', 'Ground is nearly level', 'Slope is not a concern.')
  } else {
    need('slope', 'Slope of the land', false)
  }

  if (i.seismic === 'IV' || i.seismic === 'V') {
    add('seismic', 'condition', `Seismic zone ${i.seismic}`,
      'High seismic zone: earthquake-resistant design is essential (IS 1893 and IS 13920 detailing).')
  } else if (i.seismic === 'II' || i.seismic === 'III') {
    add('seismic', 'ok', `Seismic zone ${i.seismic}`,
      'Moderate seismic zone. Earthquake-resistant design is still required under IS 1893.')
  } else {
    need('seismic', 'Seismic zone of the location', false)
  }

  // ---- Verdict -----------------------------------------------------------
  const fails = findings.filter((f) => f.severity === 'fail').length
  const conditions = findings.filter((f) => f.severity === 'condition').length
  const keyMissing = missing.filter((m) => m.key).length

  let verdict: Verdict
  let headline: string
  if (fails > 0) {
    verdict = 'not_suitable'
    headline = `Not suitable as designed: ${fails} blocking issue${fails > 1 ? 's' : ''}`
  } else if (keyMissing > 0) {
    verdict = 'insufficient'
    headline = 'Cannot confirm yet: key information is missing'
  } else if (conditions > 0) {
    verdict = 'conditional'
    headline = `Suitable with conditions: ${conditions} point${conditions > 1 ? 's' : ''} to resolve`
  } else {
    verdict = 'suitable'
    headline = 'Preliminary screening passed'
  }

  return { verdict, headline, findings, missing, measured: { coveragePct, fsi }, disclaimer: DISCLAIMER }
}
