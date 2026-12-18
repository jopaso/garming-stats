import { Area, AreaChart, ResponsiveContainer } from 'recharts'
import { Big, Card, PageHeader, Segment } from '../components/ui.tsx'
import { ScreenState } from '../components/Shell.tsx'
import { num, weekdayLetter } from '../lib/format.ts'
import { useUi } from '../lib/store.ts'
import type { HealthDay } from '../lib/types.ts'
import { useQuery } from '../lib/useQuery.ts'

const ranges = [
  { id: 7 as const, label: '7 d' },
  { id: 30 as const, label: '30 d' },
  { id: 90 as const, label: '90 d' },
  { id: 365 as const, label: '1 año' },
]

export default function Salud() {
  const days = useUi((state) => state.healthDays)
  const setDays = useUi((state) => state.setHealthDays)
  const query = useQuery<{ days: HealthDay[]; weight_goal_kg: number | null }>(`/api/v1/health/daily?from=${fromIso(days)}&to=${todayIso()}`)
  const rows = query.data?.days ?? []
  const last = rows.at(-1)
  const sleepAvg = average(rows.map((row) => row.sleep_s))
  const sleepPrev = average(rows.slice(0, Math.max(0, rows.length - 7)).map((row) => row.sleep_s))
  const rhrAvg = average(rows.map((row) => row.resting_hr))
  const rhrPrev = average(rows.slice(0, Math.max(0, rows.length - 7)).map((row) => row.resting_hr))
  const nights = rows.slice(-7)

  return (
    <ScreenState loading={query.loading} error={query.error}>
      <div className="mb-1 text-xs text-muted">Recuperación y bienestar</div>
      <PageHeader title="Salud" />
      <Segment value={days} options={ranges} onChange={setDays} />
      {rows.length === 0 ? <p className="text-sm text-muted">Sin días de salud en este periodo.</p> : (
        <>
          <div className="mb-2.5 grid grid-cols-2 gap-2.5">
            <Card title="Sueño medio">
              <Big value={sleepAvg ? sleepClock(sleepAvg) : '—'} />
              {sleepAvg && sleepPrev ? <Delta text={`${signed(Math.round((sleepAvg - sleepPrev) / 60))} min vs periodo`} up={sleepAvg >= sleepPrev} /> : null}
            </Card>
            <Card title="HRV (noche)">
              <Big value={last?.hrv_ms ? String(last.hrv_ms) : '—'} unit="ms" />
              <div className="mt-1 text-xs text-muted">
                {last?.hrv_low && last.hrv_high ? `Rango ${last.hrv_low}–${last.hrv_high}` : 'Sin rango'} {last?.hrv_status === 'BALANCED' ? <span className="text-[#4ade80]">· ok</span> : null}
              </div>
            </Card>
            <Card title="FC en reposo">
              <Big value={last?.resting_hr ? String(last.resting_hr) : '—'} unit="ppm" />
              {last?.resting_hr && rhrAvg && rhrPrev ? <Delta text={`${signed(Math.round(rhrAvg - rhrPrev))} ppm vs periodo`} up={rhrAvg <= rhrPrev} /> : null}
            </Card>
            <Card title="Peso">
              <Big value={last?.weight_kg ? num(last.weight_kg, 1) : '—'} unit="kg" />
              <div className="mt-1 text-xs text-muted">
                {query.data?.weight_goal_kg ? `Objetivo ${num(query.data.weight_goal_kg, 1)}` : 'Sin objetivo'}
                {last?.weight_kg && query.data?.weight_goal_kg ? ` · ${signed(Number((last.weight_kg - query.data.weight_goal_kg).toFixed(1)))}` : ''}
              </div>
            </Card>
          </div>
          <Card title="Fases de sueño" aside="últimas 7 noches · h" className="mb-2.5">
            <div className="flex h-32 items-end gap-2">
              {nights.map((night) => {
                const total = (night.deep_s || 0) + (night.rem_s || 0) + (night.light_s || 0) || 1
                const height = Math.min(100, (total / (9 * 3600)) * 100)
                return (
                  <div key={night.date} className="flex h-full min-w-0 flex-1 flex-col justify-end">
                    <div className="flex flex-col-reverse overflow-hidden rounded-md" style={{ height: `${height}%` }}>
                      <div style={{ flex: night.deep_s || 0, background: '#38bdf8' }} />
                      <div style={{ flex: night.rem_s || 0, background: '#a78bfa' }} />
                      <div style={{ flex: night.light_s || 0, background: '#334155' }} />
                    </div>
                    <div className="mt-1 text-center text-[10px] text-faint">{weekdayLetter(night.date)}</div>
                  </div>
                )
              })}
            </div>
            <div className="mt-2 flex gap-3 text-[11px] text-muted">
              <span><i className="mr-1 inline-block h-2 w-2 rounded-full bg-[#38bdf8]" />Profundo</span>
              <span><i className="mr-1 inline-block h-2 w-2 rounded-full bg-[#a78bfa]" />REM</span>
              <span><i className="mr-1 inline-block h-2 w-2 rounded-full bg-[#334155]" />Ligero</span>
            </div>
          </Card>
          <Card title="Body Battery" aside="hoy" className="mb-2.5">
            <div className="h-28">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={rows.map((row) => ({ date: row.date.slice(5), value: row.body_battery_wake }))}>
                  <Area type="monotone" dataKey="value" stroke="#2dd4bf" fill="#2dd4bf" fillOpacity={0.2} strokeWidth={2} dot={false} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
            <div className="mt-1 grid grid-cols-3 text-xs text-muted">
              <span>Despertar <b className="text-ink">{last?.body_battery_wake ?? '—'}</b></span>
              <span>Ahora <b className="text-ink">{last?.body_battery_now ?? '—'}</b></span>
              <span>Estrés medio <b className="text-ink">{last?.stress_avg ?? '—'}</b></span>
            </div>
          </Card>
          <Card title="Tendencias" aside={`${days} días`}>
            <div className="grid grid-cols-3 gap-2">
              <Spark title="HRV" data={rows.map((row) => ({ v: row.hrv_ms }))} color="#2dd4bf" />
              <Spark title="FC reposo" data={rows.map((row) => ({ v: row.resting_hr }))} color="#fb7185" />
              <Spark title="Peso" data={rows.map((row) => ({ v: row.weight_kg }))} color="#c6f432" />
            </div>
          </Card>
        </>
      )}
    </ScreenState>
  )
}

function Spark({ title, data, color }: { title: string; data: { v: number | null }[]; color: string }) {
  return (
    <div>
      <div className="mb-1 text-[11px] text-muted">{title}</div>
      <div className="h-14">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data}>
            <Area type="monotone" dataKey="v" stroke={color} fill={color} fillOpacity={0.15} strokeWidth={1.6} dot={false} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}

function Delta({ text, up }: { text: string; up: boolean }) {
  return <div className={`mt-1 text-xs ${up ? 'text-[#4ade80]' : 'text-[#fb7185]'}`}>{up ? '▲' : '▼'} {text}</div>
}

function average(values: (number | null)[]): number | null {
  const clean = values.filter((value): value is number => value != null)
  if (!clean.length) return null
  return clean.reduce((sum, value) => sum + value, 0) / clean.length
}

function sleepClock(seconds: number): string {
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.round((seconds % 3600) / 60)
  return `${hours} h ${String(minutes).padStart(2, '0')} min`
}

function signed(value: number): string {
  return `${value > 0 ? '+' : ''}${num(value, Number.isInteger(value) ? 0 : 1)}`
}

function todayIso(): string {
  return new Date().toISOString().slice(0, 10)
}

function fromIso(days: number): string {
  const date = new Date()
  date.setDate(date.getDate() - (days - 1))
  return date.toISOString().slice(0, 10)
}
