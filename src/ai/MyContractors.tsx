import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Button, Checkbox, Input, Panel, Table, Td, Th, Tr } from '../ui'
import { callMl } from './api'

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
const AVAILABILITY = ['available', 'limited', 'unavailable', 'unknown'] as const

type Row = {
  contractor_id: string
  name: string
  services: string[]
  base_pin: string
  phone: string
  email: string
  experience_years: string
}

type Props = {
  defaultPin: string
  onChanged: () => void | Promise<void>
}

export default function MyContractors({ defaultPin, onChanged }: Props) {
  const { t } = useTranslation('ml')
  const [rows, setRows] = useState<Row[]>([])
  const [name, setName] = useState('')
  const [phone, setPhone] = useState('')
  const [email, setEmail] = useState('')
  const [pin, setPin] = useState('')
  const [chosen, setChosen] = useState<string[]>([])
  const [years, setYears] = useState('')
  const [availability, setAvailability] = useState<(typeof AVAILABILITY)[number]>('available')
  const [how, setHow] = useState('')
  const [agreed, setAgreed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [done, setDone] = useState('')

  const load = useCallback(async () => {
    try {
      const r = await callMl<{ result: Row[] }>('my_contractors', {})
      setRows(r.result)
    } catch {
      setRows([])
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const toggle = (s: string) => setChosen((c) => (c.includes(s) ? c.filter((x) => x !== s) : [...c, s]))
  const pinValue = pin || defaultPin

  const add = async () => {
    setError('')
    setDone('')
    if (chosen.length === 0) {
      setError(t('mine.needService'))
      return
    }
    setBusy(true)
    try {
      await callMl('add_contractor', {
        name,
        phone,
        email,
        base_pin: pinValue,
        services: chosen,
        experience_years: years === '' ? 0 : Number(years),
        availability,
        how_you_know: how,
        agreed_to_be_listed: agreed,
      })
      setDone(t('mine.saved'))
      setName('')
      setPhone('')
      setEmail('')
      setHow('')
      setAgreed(false)
      setChosen([])
      await load()
      await onChanged()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  const remove = async (id: string) => {
    setError('')
    try {
      await callMl('remove_contractor', { contractor_id: id })
      await load()
      await onChanged()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  return (
    <Panel title={t('mine.title')}>
      <p className="ai__list">{t('mine.hint')}</p>
      <div className="ai__form">
        <Input label={t('mine.name')} value={name} onChange={(e) => setName(e.target.value)} />
        <Input label={t('mine.phone')} value={phone} inputMode="tel" onChange={(e) => setPhone(e.target.value)} />
        <Input label={t('mine.email')} value={email} onChange={(e) => setEmail(e.target.value)} />
        <Input
          label={t('mine.pin')}
          value={pinValue}
          inputMode="numeric"
          maxLength={6}
          onChange={(e) => setPin(e.target.value.replace(/\D/g, ''))}
        />
        <Input label={t('mine.years')} value={years} inputMode="numeric" maxLength={2} onChange={(e) => setYears(e.target.value.replace(/\D/g, ''))} />
        <label className="field">
          <span className="field__label">{t('mine.availability')}</span>
          <select className="ai__select" value={availability} onChange={(e) => setAvailability(e.target.value as typeof availability)}>
            {AVAILABILITY.map((a) => (
              <option key={a} value={a}>
                {t(`mine.avail.${a}`)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="ai__form">
        {SERVICES.map((s) => (
          <Checkbox key={s} checked={chosen.includes(s)} onChange={() => toggle(s)} label={t(`service.${s}`)} />
        ))}
      </div>
      <div className="ai__form">
        <Input label={t('mine.how')} value={how} onChange={(e) => setHow(e.target.value)} />
      </div>
      <div className="ai__form">
        <Checkbox checked={agreed} onChange={setAgreed} label={t('mine.agree')} />
        <Button variant="primary" disabled={busy || !agreed || !name.trim() || pinValue.length !== 6} onClick={() => void add()}>
          {busy ? t('inputs.working') : t('mine.add')}
        </Button>
      </div>
      {error && <p className="ai__error">{error}</p>}
      {done && <p className="ai__list">{done}</p>}
      {rows.length > 0 && (
        <>
          <div className="ai__stat-label">{t('mine.yourList')}</div>
          <Table dense>
            <thead>
              <tr>
                <Th>{t('contractors.name')}</Th>
                <Th>{t('mine.pin')}</Th>
                <Th>{t('mine.servicesCol')}</Th>
                <Th>{t('contractors.contact')}</Th>
                <Th>{' '}</Th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <Tr key={r.contractor_id}>
                  <Td>{r.name}</Td>
                  <Td>{r.base_pin}</Td>
                  <Td>{r.services.map((s) => t(`service.${s}`)).join(', ')}</Td>
                  <Td>
                    {r.phone}
                    <div className="ai__list">{r.email}</div>
                  </Td>
                  <Td>
                    <Button size="sm" variant="ghost" onClick={() => void remove(r.contractor_id)}>
                      {t('mine.remove')}
                    </Button>
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        </>
      )}
    </Panel>
  )
}
