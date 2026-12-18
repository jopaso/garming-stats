import { useEffect, useState } from 'react'
import { Card, PageHeader } from '../components/ui.tsx'
import { api } from '../lib/api.ts'
import { paceInput, parsePace } from '../lib/format.ts'
import type { GoalView, Settings } from '../lib/types.ts'

interface PhaseDraft {
  name: string
  start: string
  end: string
  color: string
}

const emptyPhases: PhaseDraft[] = [
  { name: 'Base', start: '', end: '', color: '#38bdf8' },
  { name: 'Construcción', start: '', end: '', color: '#c6f432' },
  { name: 'Específica', start: '', end: '', color: '#f59e0b' },
  { name: 'Puesta a punto', start: '', end: '', color: '#fb7185' },
]

export default function Ajustes() {
  const [ftp, setFtp] = useState('')
  const [hrMax, setHrMax] = useState('')
  const [lthr, setLthr] = useState('')
  const [runPace, setRunPace] = useState('')
  const [swimPace, setSwimPace] = useState('')
  const [weight, setWeight] = useState('')
  const [zones, setZones] = useState<{ zone: number; name: string; min_bpm: number; max_bpm: number }[]>([])
  const [race, setRace] = useState('')
  const [raceDate, setRaceDate] = useState('')
  const [location, setLocation] = useState('')
  const [hoursLow, setHoursLow] = useState('')
  const [hoursHigh, setHoursHigh] = useState('')
  const [ctl, setCtl] = useState('')
  const [ftpTarget, setFtpTarget] = useState('')
  const [keys, setKeys] = useState('3')
  const [phases, setPhases] = useState<PhaseDraft[]>(emptyPhases)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [syncing, setSyncing] = useState(false)

  useEffect(() => {
    Promise.all([api<Settings>('/api/v1/settings'), api<GoalView>('/api/v1/goals/vihalf')]).then(([settings, goal]) => {
      setFtp(settings.ftp_w ? String(settings.ftp_w) : '')
      setHrMax(settings.hr_max ? String(settings.hr_max) : '')
      setLthr(settings.lthr ? String(settings.lthr) : '')
      setRunPace(paceInput(settings.run_threshold_pace_s))
      setSwimPace(paceInput(settings.swim_threshold_pace_s))
      setWeight(settings.weight_kg ? String(settings.weight_kg) : '')
      setZones(settings.hr_zones ?? [])
      if (goal.configured) {
        setRace(goal.race_name || '')
        setRaceDate(goal.race_date || '')
        setLocation(goal.location || '')
        setHoursLow(goal.targets?.weekly_hours_low != null ? String(goal.targets.weekly_hours_low) : '')
        setHoursHigh(goal.targets?.weekly_hours_high != null ? String(goal.targets.weekly_hours_high) : '')
        setCtl(goal.targets?.ctl_target != null ? String(goal.targets.ctl_target) : '')
        setFtpTarget(goal.targets?.ftp_target != null ? String(goal.targets.ftp_target) : '')
        setKeys(goal.targets?.key_sessions_target != null ? String(goal.targets.key_sessions_target) : '3')
        if (goal.phases?.length) {
          const next = emptyPhases.map((phase, index) => goal.phases?.[index] ? { name: goal.phases[index].name, start: goal.phases[index].start, end: goal.phases[index].end, color: goal.phases[index].color || phase.color } : phase)
          setPhases(next)
        }
      }
    }).catch((reason: unknown) => setError(reason instanceof Error ? reason.message : 'No se pudieron leer los ajustes'))
  }, [])

  async function save() {
    setError(null)
    setMessage(null)
    const run = parsePace(runPace)
    const swim = parsePace(swimPace)
    if (runPace && run == null) {
      setError('El ritmo de carrera se escribe como 4:40')
      return
    }
    if (swimPace && swim == null) {
      setError('El ritmo de natación se escribe como 1:45')
      return
    }
    try {
      const saved = await api<Settings>('/api/v1/settings', {
        method: 'PUT',
        body: JSON.stringify({
          ftp_w: ftp ? Number(ftp) : null,
          hr_max: hrMax ? Number(hrMax) : null,
          lthr: lthr ? Number(lthr) : null,
          run_threshold_pace_s: run,
          swim_threshold_pace_s: swim,
          weight_kg: weight ? Number(weight) : null,
          ...(zones.length ? { hr_zones: zones } : {}),
        }),
      })
      setZones(saved.hr_zones ?? [])
      if (race && raceDate) {
        await api('/api/v1/goals/vihalf', {
          method: 'PUT',
          body: JSON.stringify({
            race_name: race,
            race_date: raceDate,
            location,
            phases: phases.filter((phase) => phase.name && phase.start && phase.end),
            targets: {
              weekly_hours_low: hoursLow ? Number(hoursLow) : null,
              weekly_hours_high: hoursHigh ? Number(hoursHigh) : null,
              ctl: ctl ? Number(ctl) : null,
              ftp_w: ftpTarget ? Number(ftpTarget) : null,
              key_sessions_per_week: keys ? Number(keys) : null,
            },
          }),
        })
      }
      setMessage('Guardado en la base de datos de este despliegue.')
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : 'No se pudo guardar')
    }
  }

  async function sync() {
    setSyncing(true)
    setError(null)
    try {
      await api('/api/v1/sync', { method: 'POST' })
      setMessage('Sincronización lanzada. Revisa el estado en unos minutos.')
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : 'No se pudo lanzar el sync')
    } finally {
      setSyncing(false)
    }
  }

  return (
    <>
      <PageHeader title="Ajustes" kicker="Se guardan en la base, no en el navegador" />
      <Card title="Umbrales" className="mb-2.5">
        <div className="grid gap-3">
          <Field label="FTP (W)" value={ftp} onChange={setFtp} inputMode="numeric" />
          <Field label="FC máxima" value={hrMax} onChange={setHrMax} inputMode="numeric" />
          <Field label="FC umbral" value={lthr} onChange={setLthr} inputMode="numeric" />
          <Field label="Ritmo umbral de carrera (min/km)" value={runPace} onChange={setRunPace} placeholder="4:40" />
          <Field label="Ritmo umbral de natación (min/100 m)" value={swimPace} onChange={setSwimPace} placeholder="1:45" />
          <Field label="Peso (kg)" value={weight} onChange={setWeight} inputMode="decimal" />
        </div>
      </Card>
      {zones.length > 0 ? (
        <Card title="Zonas de FC" aside="bpm" className="mb-2.5">
          {zones.map((zone, index) => (
            <div key={zone.zone} className="mb-2 grid grid-cols-[72px_1fr_1fr] items-center gap-2">
              <span className="text-sm">Z{zone.zone}</span>
              <input className="field" inputMode="numeric" aria-label={`Mínimo zona ${zone.zone}`} value={zone.min_bpm} onChange={(event) => updateZone(index, 'min_bpm', event.target.value)} />
              <input className="field" inputMode="numeric" aria-label={`Máximo zona ${zone.zone}`} value={zone.max_bpm} onChange={(event) => updateZone(index, 'max_bpm', event.target.value)} />
            </div>
          ))}
        </Card>
      ) : null}
      <Card title="Objetivo" className="mb-2.5">
        <div className="grid gap-3">
          <Field label="Carrera" value={race} onChange={setRace} />
          <label className="block text-sm">
            <span className="mb-1 block text-muted">Fecha</span>
            <input className="field" type="date" value={raceDate} onChange={(event) => setRaceDate(event.target.value)} />
          </label>
          <Field label="Lugar" value={location} onChange={setLocation} />
          <div className="grid grid-cols-2 gap-2">
            <Field label="Horas / semana, mín." value={hoursLow} onChange={setHoursLow} inputMode="decimal" />
            <Field label="Horas / semana, máx." value={hoursHigh} onChange={setHoursHigh} inputMode="decimal" />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <Field label="CTL objetivo" value={ctl} onChange={setCtl} inputMode="numeric" />
            <Field label="FTP objetivo" value={ftpTarget} onChange={setFtpTarget} inputMode="numeric" />
          </div>
          <Field label="Sesiones clave por semana" value={keys} onChange={setKeys} inputMode="numeric" />
          {phases.map((phase, index) => (
            <div key={phase.name + index} className="grid grid-cols-2 gap-2">
              <Field label={`Fase ${index + 1}`} value={phase.name} onChange={(value) => setPhases((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, name: value } : item))} />
              <label className="block text-sm">
                <span className="mb-1 block text-muted">Inicio</span>
                <input className="field" type="date" value={phase.start} onChange={(event) => setPhases((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, start: event.target.value } : item))} />
              </label>
              <label className="col-span-2 block text-sm">
                <span className="mb-1 block text-muted">Fin</span>
                <input className="field" type="date" value={phase.end} onChange={(event) => setPhases((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, end: event.target.value } : item))} />
              </label>
            </div>
          ))}
        </div>
      </Card>
      {error ? <p className="mb-2 text-sm text-[#fb7185]">{error}</p> : null}
      {message ? <p className="mb-2 text-sm text-[#4ade80]">{message}</p> : null}
      <button type="button" onClick={save} className="mb-2 min-h-12 w-full rounded-xl bg-lime font-bold text-[#102000]">Guardar</button>
      <button type="button" onClick={sync} disabled={syncing} className="min-h-12 w-full rounded-xl border border-line font-semibold">
        {syncing ? 'Lanzando…' : 'Sincronizar Garmin ahora'}
      </button>
      <p className="mt-3 text-xs leading-relaxed text-muted">
        FTP, zonas, peso y el objetivo viven en la base SQLite del volumen. El repositorio no guarda esos valores ni las actividades.
      </p>
    </>
  )

  function updateZone(index: number, key: 'min_bpm' | 'max_bpm', value: string) {
    setZones((current) => current.map((zone, zoneIndex) => zoneIndex === index ? { ...zone, [key]: Number(value) } : zone))
  }
}

function Field({
  label,
  value,
  onChange,
  inputMode,
  placeholder,
}: {
  label: string
  value: string
  onChange: (value: string) => void
  inputMode?: 'numeric' | 'decimal'
  placeholder?: string
}) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block text-muted">{label}</span>
      <input className="field" value={value} inputMode={inputMode} placeholder={placeholder} onChange={(event) => onChange(event.target.value)} />
    </label>
  )
}
