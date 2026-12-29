import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { Plan } from '../model'
import { Badge, Button, Input, Panel, Table, Td, Th, Tr } from '../ui'
import { callMl } from './api'
import { featuresFromPlan } from './features'
import MyContractors from './MyContractors'
import { useRole } from './role'
import './ai.css'

type Props = {
  plan: Plan
  onChange: (next: Plan) => void
}

type ServiceCost = { material_inr: number; labour_inr: number; total_inr: number }

type CostResult = {
  notice?: string
  by_service: Record<string, ServiceCost> & { unlisted_allowance?: { total_inr: number } }
  by_service_note: string
  result: {
    method: string
    material_cost_inr: number
    labour_cost_inr: number
    total_cost_inr: number
    cost_per_sqft_inr: number
    range_low_inr: number
    range_high_inr: number
    range_basis: string
    built_up_area_sqft: number
    is_demo: boolean
    assumptions: string[]
    warnings: string[]
  }
}

type MaterialsResult = {
  result: {
    lines: {
      category: string
      item: string
      specification: string
      quantity: number
      unit: string
      unit_price_inr: number
      line_total_inr: number
      service: string
    }[]
    total_material_cost_inr: number
    region: string
    assumptions: string[]
    warnings: string[]
  }
}

type ContractorsResult = {
  result: {
    notice: string | null
    warnings: string[]
    matches: {
      contractor_id: string
      name: string
      match_score: number
      reasons: string[]
      availability: string
      experience_years: number
      verified_rating: string
      quoted_price_range: string
      phone: string
      email: string
    }[]
  }
}

const QUALITIES = ['economy', 'standard', 'premium'] as const
const CONSTRUCTIONS = ['framed_rcc', 'load_bearing'] as const
const SERVICES = [
  'full_construction',
  'civil_work',
  'interior_finishing',
  'electrical',
  'plumbing',
  'painting',
  'flooring_tiling',
  'furniture_carpentry',
] as const

const inr = (n: number) => '₹' + Math.round(n).toLocaleString('en-IN')

export default function AiEstimatePage({ plan }: Props) {
  const { t } = useTranslation('ml')
  const features = useMemo(() => {
    try {
      return featuresFromPlan(plan)
    } catch {
      return null
    }
  }, [plan])

  const role = useRole()
  const [pin, setPin] = useState('')
  const [quality, setQuality] = useState<(typeof QUALITIES)[number]>('standard')
  const [construction, setConstruction] = useState<(typeof CONSTRUCTIONS)[number]>('framed_rcc')
  const [service, setService] = useState<(typeof SERVICES)[number]>('full_construction')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [cost, setCost] = useState<CostResult | null>(null)
  const [materials, setMaterials] = useState<MaterialsResult | null>(null)
  const [contractors, setContractors] = useState<ContractorsResult | null>(null)

  const pinOk = /^[1-9]\d{5}$/.test(pin)
  const selectedCost = cost?.by_service?.[service] as ServiceCost | undefined
  const shownLines = (materials?.result.lines ?? []).filter((l) => service === 'full_construction' || l.service === service)
  const shownLinesTotal = shownLines.reduce((s, l) => s + l.line_total_inr, 0)

  const changeService = async (next: (typeof SERVICES)[number]) => {
    setService(next)
    if (!contractors || !pinOk) return
    try {
      setContractors(await callMl<ContractorsResult>('contractors', { pin_code: pin, service: next, budget_inr_per_sqft: null }))
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const run = async () => {
    if (!features || !pinOk) return
    setBusy(true)
    setError('')
    try {
      const body = { ...features, quality, construction_type: construction, pin_code: pin }
      const [c, m, k] = await Promise.all([
        callMl<CostResult>('cost', body),
        callMl<MaterialsResult>('materials', body),
        callMl<ContractorsResult>('contractors', {
          pin_code: pin,
          service,
          budget_inr_per_sqft: null,
        }),
      ])
      setCost(c)
      setMaterials(m)
      setContractors(k)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="ai">
      <div className="ai__notice">{t('demoNotice')}</div>

      <Panel title={t('inputs.title')}>
        {!features ? (
          <p>{t('inputs.noHouse')}</p>
        ) : (
          <>
            <p className="ai__list">
              {t('inputs.fromPlan', {
                area: features.footprint_m2,
                rooms: features.rooms,
                baths: features.baths,
                doors: features.doors,
                windows: features.windows,
              })}
            </p>
            <div className="ai__form">
              <Input
                label={t('inputs.pin')}
                value={pin}
                inputMode="numeric"
                maxLength={6}
                placeholder="400001"
                invalid={pin !== '' && !pinOk}
                onChange={(e) => setPin(e.target.value.replace(/\D/g, ''))}
              />
              <label className="field">
                <span className="field__label">{t('inputs.quality')}</span>
                <select className="ai__select" value={quality} onChange={(e) => setQuality(e.target.value as typeof quality)}>
                  {QUALITIES.map((q) => (
                    <option key={q} value={q}>
                      {t(`quality.${q}`)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span className="field__label">{t('inputs.construction')}</span>
                <select
                  className="ai__select"
                  value={construction}
                  onChange={(e) => setConstruction(e.target.value as typeof construction)}
                >
                  {CONSTRUCTIONS.map((c) => (
                    <option key={c} value={c}>
                      {t(`construction.${c}`)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span className="field__label">{t('inputs.service')}</span>
                <select className="ai__select" value={service} onChange={(e) => void changeService(e.target.value as typeof service)}>
                  {SERVICES.map((s) => (
                    <option key={s} value={s}>
                      {t(`service.${s}`)}
                    </option>
                  ))}
                </select>
              </label>
              <Button variant="primary" disabled={!pinOk || busy} onClick={run}>
                {busy ? t('inputs.working') : t('inputs.calculate')}
              </Button>
            </div>
            {error && <p className="ai__error">{error}</p>}
          </>
        )}
      </Panel>

      {cost && (
        <Panel
          title={t('cost.title')}
          actions={<Badge tone="warn">{cost.result.method === 'random_forest' ? t('cost.trained') : t('cost.demo')}</Badge>}
        >
          {selectedCost && (
            <>
              <div className="ai__stat-label">{t('cost.selected', { service: t(`service.${service}`) })}</div>
              <div className="ai__grid">
                <Stat label={t('cost.total')} value={inr(selectedCost.total_inr)} />
                <Stat label={t('cost.material')} value={inr(selectedCost.material_inr)} />
                <Stat label={t('cost.labour')} value={inr(selectedCost.labour_inr)} />
              </div>
              <hr />
              <div className="ai__stat-label">{t('cost.wholeHouse')}</div>
            </>
          )}
          <div className="ai__grid">
            <Stat label={t('cost.total')} value={inr(cost.result.total_cost_inr)} />
            <Stat label={t('cost.material')} value={inr(cost.result.material_cost_inr)} />
            <Stat label={t('cost.labour')} value={inr(cost.result.labour_cost_inr)} />
            <Stat label={t('cost.perSqft')} value={inr(cost.result.cost_per_sqft_inr)} />
            <Stat label={t('cost.range')} value={`${inr(cost.result.range_low_inr)} – ${inr(cost.result.range_high_inr)}`} />
          </div>
          <p className="ai__list">{cost.result.range_basis}</p>
          <Table dense>
            <thead>
              <tr>
                <Th>{t('cost.byService')}</Th>
                <Th num>{t('cost.material')}</Th>
                <Th num>{t('cost.labour')}</Th>
                <Th num>{t('cost.total')}</Th>
              </tr>
            </thead>
            <tbody>
              {SERVICES.map((s) => {
                const row = cost.by_service[s] as ServiceCost | undefined
                if (!row) return null
                return (
                  <Tr key={s} muted={s !== service}>
                    <Td>{s === service ? <strong>{t(`service.${s}`)}</strong> : t(`service.${s}`)}</Td>
                    <Td num>{inr(row.material_inr)}</Td>
                    <Td num>{inr(row.labour_inr)}</Td>
                    <Td num>{inr(row.total_inr)}</Td>
                  </Tr>
                )
              })}
              {cost.by_service.unlisted_allowance && (
                <Tr muted>
                  <Td colSpan={3}>{t('cost.allowance')}</Td>
                  <Td num>{inr(cost.by_service.unlisted_allowance.total_inr)}</Td>
                </Tr>
              )}
            </tbody>
          </Table>
          <p className="ai__list">{cost.by_service_note}</p>
          <Notes items={[...cost.result.assumptions, ...cost.result.warnings]} />
        </Panel>
      )}

      {materials && (
        <Panel title={`${t('materials.title')} · ${t(`service.${service}`)}`} actions={<Badge tone="warn">{t('cost.demo')}</Badge>}>
          {shownLines.length === 0 && <p className="ai__list">{t('materials.none')}</p>}
          <Table dense>
            <thead>
              <tr>
                <Th>{t('materials.item')}</Th>
                <Th num>{t('materials.qty')}</Th>
                <Th>{t('materials.unit')}</Th>
                <Th num>{t('materials.price')}</Th>
                <Th num>{t('materials.total')}</Th>
              </tr>
            </thead>
            <tbody>
              {shownLines.map((l, i) => (
                <Tr key={i}>
                  <Td>
                    {l.item}
                    <div className="ai__list">{l.specification}</div>
                  </Td>
                  <Td num>{l.quantity.toLocaleString('en-IN')}</Td>
                  <Td>{l.unit}</Td>
                  <Td num>{inr(l.unit_price_inr)}</Td>
                  <Td num>{inr(l.line_total_inr)}</Td>
                </Tr>
              ))}
              <Tr>
                <Td colSpan={4}>
                  <strong>{t('materials.sum')}</strong>
                </Td>
                <Td num>
                  <strong>{inr(shownLinesTotal)}</strong>
                </Td>
              </Tr>
            </tbody>
          </Table>
          <Notes items={[...materials.result.assumptions, ...materials.result.warnings]} />
        </Panel>
      )}

      {contractors && (
        <Panel title={t('contractors.title')}>
          {contractors.result.notice && <div className="ai__notice">{contractors.result.notice}</div>}
          {contractors.result.matches.length === 0 ? (
            <p>{t('contractors.none')}</p>
          ) : (
            <Table dense>
              <thead>
                <tr>
                  <Th>{t('contractors.name')}</Th>
                  <Th num>{t('contractors.score')}</Th>
                  <Th>{t('contractors.why')}</Th>
                  <Th>{t('contractors.contact')}</Th>
                </tr>
              </thead>
              <tbody>
                {contractors.result.matches.map((m) => (
                  <Tr key={m.contractor_id}>
                    <Td>
                      {m.name}
                      <div className="ai__list">
                        {t('contractors.experience', { years: m.experience_years })} · {m.availability}
                      </div>
                    </Td>
                    <Td num>{m.match_score}</Td>
                    <Td>{m.reasons.join('; ')}</Td>
                    <Td>
                      {m.phone}
                      <div className="ai__list">{m.email}</div>
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          )}
          <Notes items={contractors.result.warnings} />
        </Panel>
      )}
      {role === 'admin' && (
      <MyContractors
        defaultPin={pin}
        onChanged={async () => {
          if (!pinOk || !contractors) return
          try {
            setContractors(await callMl<ContractorsResult>('contractors', { pin_code: pin, service, budget_inr_per_sqft: null }))
          } catch {
            setContractors(null)
          }
        }}
      />
      )}
    </div>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="ai__stat">
      <span className="ai__stat-label">{label}</span>
      <span className="ai__stat-value">{value}</span>
    </div>
  )
}

function Notes({ items }: { items: string[] }) {
  if (!items.length) return null
  return (
    <ul className="ai__list">
      {items.map((s, i) => (
        <li key={i}>{s}</li>
      ))}
    </ul>
  )
}
