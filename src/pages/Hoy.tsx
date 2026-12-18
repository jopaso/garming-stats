import { Link } from 'react-router-dom'
import { Area, AreaChart, ResponsiveContainer } from 'recharts'
import { Bar, Big, Card, Dot, PageHeader, Pill } from '../components/ui.tsx'
import { ScreenState } from '../components/Shell.tsx'
import { clock, dayTitle, hoursLabel, num, paceLabel, shortDay, sleepLabel, sportColor } from '../lib/format.ts'
import type { Dashboard } from '../lib/types.ts'
import { useQuery } from '../lib/useQuery.ts'

export default function Hoy() {
  const query = useQuery<Dashboard>('/api/v1/dashboard')
  const data = query.data
  return (
    <ScreenState loading={query.loading} error={query.error}>
      {data ? <Home data={data} /> : null}
    </ScreenState>
  )
}

function Home({ data }: { data: Dashboard }) {
  const goalChip = data.goal ? `${data.goal.name} · ${data.goal.days_left} d` : undefined
  const phase = data.goal?.phase ? `bloque de ${data.goal.phase.toLowerCase()}` : null
  const kicker = [dayTitle(data.date), `Semana ${data.week.iso_week}`, phase].filter(Boolean).join(' · ')
  const tsb = data.fitness.tsb
  const tsbClass = tsb == null ? '' : tsb < -10 ? 'text-[#fb7185]' : tsb > 15 ? 'text-[#4ade80]' : 'text-[#fbbf24]'

  return (
    <>
      <PageHeader kicker={kicker} title="Hoy" chip={goalChip} />
      <div className="flex flex-col gap-2.5 lg:grid lg:grid-cols-3 lg:items-start lg:gap-4">
        <div className="contents lg:flex lg:flex-col lg:gap-4">
          <Card title="Plan de hoy" aside="Garmin" tone="plan" className="order-1">
            {data.planned.length === 0 ? (
              <p className="text-sm text-muted">No hay sesiones planificadas para hoy.</p>
            ) : data.planned.map((item) => (
              <div key={item.id} className="flex min-h-8 items-center justify-between gap-2 py-1">
                <span className="min-w-0 truncate text-sm">
                  <Dot color={sportColor(item.sport)} />
                  <b>{item.title}</b>
                  {item.duration_s ? <span className="text-muted"> · {clock(item.duration_s)}</span> : null}
                </span>
                {item.matched_activity ? (
                  <Pill tone="ok">Hecho · {num(item.matched_activity.distance_km, 1)} km</Pill>
                ) : (
                  <Pill>{item.start_time || 'Pendiente'}</Pill>
                )}
              </div>
            ))}
          </Card>
          <Card title="Recuperación" aside="hoy" className="order-3">
            {data.health ? (
              <div className="grid grid-cols-4 gap-2">
                <Metric value={String(data.health.body_battery_wake ?? '—')} label="Body Battery" />
                <Metric value={sleepLabel(data.health.sleep_s)} label="Sueño" />
                <Metric value={String(data.health.hrv_ms ?? '—')} label="HRV ms" />
                <Metric value={String(data.health.resting_hr ?? '—')} label="FC reposo" />
              </div>
            ) : <p className="text-sm text-muted">Aún no hay métricas de salud. Se cargan con el sync de Garmin.</p>}
          </Card>
          {data.goal ? (
            <Card title={`Camino al ${data.goal.name}`} aside={shortDay(data.goal.date)} className="order-6 hidden lg:block">
              <div className="flex items-end justify-between">
                <Big value={String(data.goal.days_left)} unit="días" color="#c6f432" />
                <span className="text-xs text-muted">Fase {data.goal.phase} · {data.goal.progress_pct} %</span>
              </div>
              <div className="my-3"><Bar value={data.goal.progress_pct} /></div>
              <Link to="/camino" className="text-sm font-bold text-lime">Ver el camino →</Link>
            </Card>
          ) : null}
        </div>
        <div className="contents lg:flex lg:flex-col lg:gap-4">
          <Card title="Nutrición de hoy" aside="plan del Nutricionista" className="order-2">
            {data.nutrition ? (
              <>
                <div className="mb-2.5 grid grid-cols-3 gap-2">
                  <div>
                    <Big value={num(data.nutrition.totals.cho_g)} unit="g" color="#c6f432" />
                    <div className="mt-1 text-xs text-muted">Carbohidratos · {num(data.nutrition.totals.cho_g_per_kg, 1)} g/kg</div>
                  </div>
                  <div>
                    <Big value={num(data.nutrition.totals.protein_g)} unit="g" color="#38bdf8" />
                    <div className="mt-1 text-xs text-muted">Proteína</div>
                  </div>
                  <div>
                    <Big value={num(data.nutrition.totals.fat_g)} unit="g" color="#f59e0b" />
                    <div className="mt-1 text-xs text-muted">Grasa</div>
                  </div>
                </div>
                {data.next_meal ? (
                  <div className="rounded-xl border border-line bg-[#0d151d] px-3 py-2.5">
                    <div className="text-[11px] text-muted">PRÓXIMA TOMA · {data.next_meal.time}</div>
                    <div className="font-bold">{data.next_meal.name}</div>
                    <div className="text-sm text-muted">
                      {num(data.next_meal.cho_g)} g CHO · {num(data.next_meal.protein_g)} g P
                      {data.next_meal.foods ? ` — ${data.next_meal.foods}` : ''}
                    </div>
                  </div>
                ) : <p className="text-sm text-muted">No quedan tomas para hoy.</p>}
                <div className="mt-2.5 flex items-center justify-between gap-2 text-xs text-muted">
                  <span>{num(data.nutrition.totals.kcal)} kcal</span>
                  <span>Hidratación {data.nutrition.hydration?.daily_target_l ? `${num(data.nutrition.hydration.daily_target_l, 1)} L` : '—'}</span>
                  <Link to="/nutricion" className="font-bold text-lime">Ver plan →</Link>
                </div>
              </>
            ) : <p className="text-sm text-muted">Aún no hay plan del Nutricionista para hoy.</p>}
          </Card>
          <Card title="Esta semana" aside="horas" className="order-5">
            <div className="mb-2 flex items-center justify-between">
              <b>
                {hoursLabel(data.week.seconds)}
                {data.week.target_hours ? <span className="font-medium text-muted"> / plan {num(data.week.target_hours, 1)} h</span> : null}
              </b>
              <span className="text-xs text-muted">{data.week.pct != null ? `${data.week.pct} %` : ''}</span>
            </div>
            <Bar value={data.week.pct ?? 0} />
            <div className="mt-2.5 flex justify-between text-xs text-muted">
              <span>{data.week.sessions} {data.week.sessions === 1 ? 'sesión' : 'sesiones'}</span>
              <span>{num(data.week.distance_km, 1)} km</span>
              <span>TSS {num(data.week.tss)}</span>
            </div>
          </Card>
        </div>
        <div className="contents lg:flex lg:flex-col lg:gap-4">
          <Card title="Forma" aside="últimos 60 días" className="order-4">
            <div className="mb-1 text-lg">
              <b>{data.fitness.ctl ?? '—'}</b> <span className="text-xs text-muted">CTL</span>
              {'  '}
              <b>{data.fitness.atl ?? '—'}</b> <span className="text-xs text-muted">ATL</span>
              {'  '}
              <b className={tsbClass}>{tsb == null ? '—' : num(tsb, 0)}</b> <span className="text-xs text-muted">TSB</span>
            </div>
            <div className="h-[58px] lg:h-[110px]">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={data.fitness.series} margin={{ top: 6, right: 0, left: 0, bottom: 0 }}>
                  <Area type="monotone" dataKey="ctl" stroke="#c6f432" fill="#c6f432" fillOpacity={0.15} strokeWidth={2} dot={false} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </Card>
          <Card title="Últimas actividades" aside={<Link to="/entrenos">ver todas →</Link>} className="order-7 hidden lg:block">
            {data.recent_activities.slice(0, 3).map((activity) => (
              <Link key={activity.id} to={`/entrenos/${activity.id}`} className="flex min-h-10 items-center justify-between gap-3 border-t border-line py-2 text-sm first:border-t-0">
                <span className="min-w-0 truncate"><Dot color={sportColor(activity.sport)} />{activity.title}</span>
                <span className="shrink-0 text-xs text-muted">
                  {activity.distance_km ? `${num(activity.distance_km, 1)} km` : clock(activity.duration_s)}
                  {activity.avg_pace_s ? ` · ${paceLabel(activity.avg_pace_s)}/km` : ''}
                </span>
              </Link>
            ))}
          </Card>
        </div>
      </div>
    </>
  )
}

function Metric({ value, label }: { value: string; label: string }) {
  return (
    <div>
      <div className="text-[22px] leading-none font-extrabold">{value}</div>
      <div className="mt-1 text-[11px] text-muted">{label}</div>
    </div>
  )
}
