import { Link } from 'react-router-dom'
import { format, parseISO, startOfWeek } from 'date-fns'
import { es } from 'date-fns/locale'
import { Card, Dot, PageHeader, Segment } from '../components/ui.tsx'
import { ScreenState } from '../components/Shell.tsx'
import { clock, dayTitle, hoursLabel, num, paceLabel, sportColor } from '../lib/format.ts'
import type { SportFilter } from '../lib/store.ts'
import { useUi } from '../lib/store.ts'
import type { Activity } from '../lib/types.ts'
import { useQuery } from '../lib/useQuery.ts'

const filters: { id: SportFilter; label: string }[] = [
  { id: 'all', label: 'Todas' },
  { id: 'swimming', label: 'Nadar' },
  { id: 'cycling', label: 'Bici' },
  { id: 'running', label: 'Correr' },
  { id: 'strength', label: 'Fuerza' },
]

export default function Actividades() {
  const sport = useUi((state) => state.sport)
  const setSport = useUi((state) => state.setSport)
  const query = useQuery<{ activities: Activity[] }>('/api/v1/activities?limit=400')
  const all = query.data?.activities ?? []
  const visible = sport === 'all' ? all : all.filter((item) => item.sport === sport)
  const groups = groupWeeks(visible)
  const currentWeek = weekOf(all, all[0]?.date)

  return (
    <ScreenState loading={query.loading} error={query.error}>
      <PageHeader
        title="Actividades"
        chip={all[0] ? dayTitle(all[0].date) : undefined}
      />
      <Segment value={sport} options={filters} onChange={setSport} />
      {currentWeek ? (
        <Card title={`Semana ${currentWeek.number}`} className="mb-2.5">
          <div className="grid grid-cols-3 gap-2">
            <div>
              <div className="text-lg font-extrabold">{hoursLabel(currentWeek.seconds)}</div>
              <div className="text-xs text-muted">{num(currentWeek.km, 0)} km</div>
            </div>
            <div>
              <div className="text-[11px] font-bold tracking-wide text-faint uppercase">TSS semana</div>
              <div className="text-lg font-extrabold">{num(currentWeek.tss)}</div>
            </div>
            <div className="text-right">
              <div className="text-[11px] font-bold tracking-wide text-faint uppercase">Sesiones</div>
              <div className="text-lg font-extrabold">{currentWeek.count}</div>
            </div>
          </div>
        </Card>
      ) : null}
      {groups.length === 0 ? (
        <p className="text-sm text-muted">No hay actividades. Lanza una sincronización desde Ajustes cuando Garmin esté conectado.</p>
      ) : groups.map((group) => (
        <section key={group.key} className="mb-3">
          <h2 className="mb-1 px-1 text-[11px] font-bold tracking-[0.1em] text-faint uppercase">{group.label}</h2>
          <div className="overflow-hidden rounded-2xl border border-line bg-card">
            {group.items.map((activity) => (
              <Link key={activity.id} to={`/entrenos/${activity.id}`} className="flex min-h-16 items-center justify-between gap-3 border-t border-line px-3.5 py-2.5 first:border-t-0">
                <span className="min-w-0">
                  <span className="block truncate font-semibold">
                    <Dot color={sportColor(activity.sport)} />
                    {activity.title}
                  </span>
                  <span className="text-xs text-muted">{when(activity)}</span>
                </span>
                <span className="shrink-0 text-right">
                  <span className="block font-bold">{rightTop(activity)}</span>
                  <span className="text-xs text-muted">{rightBottom(activity)} ›</span>
                </span>
              </Link>
            ))}
          </div>
        </section>
      ))}
    </ScreenState>
  )
}

function when(activity: Activity): string {
  const hour = activity.start_time.slice(11, 16)
  return `${format(parseISO(activity.date), "EEE d", { locale: es })} · ${hour}`
}

function rightTop(activity: Activity): string {
  if (activity.sport === 'strength' || !activity.distance_km) return clock(activity.duration_s)
  return `${num(activity.distance_km, 1)} km`
}

function rightBottom(activity: Activity): string {
  if (activity.sport === 'cycling') {
    return [clock(activity.duration_s), activity.avg_power ? `${activity.avg_power} W` : null].filter(Boolean).join(' · ')
  }
  if (activity.avg_pace_s && activity.sport !== 'strength') {
    const unit = activity.sport === 'swimming' ? '/100 m' : '/km'
    const pace = activity.sport === 'swimming' ? paceLabel(Math.round(activity.avg_pace_s / 10)) : paceLabel(activity.avg_pace_s)
    return `${clock(activity.duration_s)} · ${pace}${unit}`
  }
  return clock(activity.duration_s)
}

function weekStart(iso: string): string {
  return format(startOfWeek(parseISO(iso), { weekStartsOn: 1 }), 'yyyy-MM-dd')
}

function groupWeeks(items: Activity[]) {
  const map = new Map<string, Activity[]>()
  for (const item of items) {
    const key = weekStart(item.date)
    map.set(key, [...(map.get(key) ?? []), item])
  }
  const current = items[0] ? weekStart(items[0].date) : ''
  return [...map.entries()].map(([key, rows]) => ({
    key,
    label: key === current ? 'Esta semana' : `Semana ${Number(format(parseISO(key), 'I'))}`,
    items: rows,
  }))
}

function weekOf(items: Activity[], iso?: string) {
  if (!iso) return null
  const key = weekStart(iso)
  const rows = items.filter((item) => weekStart(item.date) === key)
  return {
    number: Number(format(parseISO(key), 'I')),
    seconds: rows.reduce((sum, item) => sum + item.duration_s, 0),
    km: rows.reduce((sum, item) => sum + item.distance_km, 0),
    tss: rows.reduce((sum, item) => sum + (item.tss || 0), 0),
    count: rows.length,
  }
}
