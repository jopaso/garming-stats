import { format, parseISO } from 'date-fns'
import { es } from 'date-fns/locale'
import { Bar, Big, Card, Dot, PageHeader, Pill } from '../components/ui.tsx'
import { ScreenState } from '../components/Shell.tsx'
import { num, sportColor } from '../lib/format.ts'
import type { GoalView } from '../lib/types.ts'
import { useQuery } from '../lib/useQuery.ts'

export default function Camino() {
  const query = useQuery<GoalView>('/api/v1/goals/vihalf')
  const goal = query.data
  return (
    <ScreenState loading={query.loading} error={query.error}>
      {goal && !goal.configured ? (
        <>
          <PageHeader title="Camino" />
          <p className="text-sm text-muted">Todavía no hay un objetivo. Puedes crearlo en Ajustes: nombre, fecha y fases.</p>
        </>
      ) : goal?.configured ? <Goal goal={goal} /> : null}
    </ScreenState>
  )
}

function Goal({ goal }: { goal: GoalView }) {
  const targets = goal.targets
  const phases = goal.phases ?? []
  const start = phases[0]?.start
  const end = goal.race_date
  return (
    <>
      <div className="mb-1 text-xs text-muted">{goal.location ? `${goal.location} · ` : ''}{goal.race_date ? format(parseISO(goal.race_date), "EEEE d MMM yyyy", { locale: es }) : ''}</div>
      <PageHeader title={`Camino al ${goal.race_name}`} />
      <Card tone="plan" className="mb-2.5" title="">
        <div className="flex items-end justify-between">
          <Big value={String(goal.days_left ?? '—')} unit="días" color="#c6f432" className="text-4xl" />
          <div className="text-right text-sm text-muted">{goal.progress_pct ?? 0} %<div>del plan</div></div>
        </div>
        <div className="mt-1 text-sm text-muted">Semana {goal.week_index} de {goal.week_count} · fase {goal.phase?.name}</div>
        <div className="my-3"><Bar value={goal.progress_pct ?? 0} /></div>
        <div className="flex flex-wrap gap-1.5">
          <Pill tone="warn">{num(goal.volume_km?.swimming ?? 0, 1)} km natación</Pill>
          <Pill tone="warn">{num(goal.volume_km?.cycling ?? 0, 1)} km bici</Pill>
          <Pill>{num(goal.volume_km?.running ?? 0, 1)} km carrera</Pill>
        </div>
      </Card>
      <Card title="Fases del plan" aside={start && end ? `${format(parseISO(start), 'd MMM', { locale: es })} → ${format(parseISO(end), 'd MMM', { locale: es })}` : undefined} className="mb-2.5">
        <PhaseBar phases={phases} />
        <ul className="mt-3 space-y-1 text-xs text-muted">
          {phases.map((phase) => (
            <li key={phase.name}><i className="mr-1.5 inline-block h-2 w-2 rounded-sm" style={{ background: phase.color || '#38bdf8' }} />{phase.name} <span className="text-faint">{phase.start.slice(5)} – {phase.end.slice(5)}</span>{phase.active ? ' · ahora' : ''}</li>
          ))}
        </ul>
        <p className="mt-2 text-[11px] text-faint">La fase activa es la que contiene la fecha de hoy.</p>
      </Card>
      <Card title={`Objetivos de la fase ${goal.phase?.name ?? ''}`} className="mb-2.5">
        <Target label="Volumen semanal" current={`${num(targets?.weekly_hours_done ?? 0, 1)} h`} goal={targets?.weekly_hours_low != null ? `${num(targets.weekly_hours_low, 0)}–${num(targets.weekly_hours_high ?? targets.weekly_hours_low, 0)} h` : '—'} pct={percent(targets?.weekly_hours_done, targets?.weekly_hours_high)} />
        <Target label="CTL" current={num(targets?.ctl_current ?? 0, 0)} goal={targets?.ctl_target != null ? String(targets.ctl_target) : '—'} pct={percent(targets?.ctl_current, targets?.ctl_target)} />
        <Target label="FTP" current={targets?.ftp_current ? `${targets.ftp_current} W` : '—'} goal={targets?.ftp_target ? `${targets.ftp_target} W` : '—'} pct={percent(targets?.ftp_current, targets?.ftp_target)} />
        <Target label="Sesiones clave" current={`${targets?.key_sessions_done ?? 0} de ${targets?.key_sessions_target ?? 0}`} goal="por semana" pct={percent(targets?.key_sessions_done, targets?.key_sessions_target)} />
      </Card>
      <Card title="Próximas sesiones clave">
        {(goal.upcoming_key ?? []).length === 0 ? <p className="text-sm text-muted">No hay sesiones clave en las próximas tres semanas.</p> : (goal.upcoming_key ?? []).map((item) => (
          <div key={item.id} className="flex min-h-11 items-center justify-between gap-3 border-t border-line py-2 first:border-t-0">
            <span className="min-w-0">
              <span className="text-xs text-muted">{format(parseISO(item.date), "EEE d", { locale: es })}</span>
              <div className="truncate font-semibold"><Dot color={sportColor(item.sport)} />{item.title}</div>
            </span>
            <span className="text-xs text-muted">{item.sport === 'running' ? 'Carrera' : item.sport === 'cycling' ? 'Bici' : item.sport === 'swimming' ? 'Natación' : 'Fuerza'}</span>
          </div>
        ))}
      </Card>
    </>
  )
}

function PhaseBar({ phases }: { phases: NonNullable<GoalView['phases']> }) {
  if (!phases.length) return null
  const start = parseISO(phases[0].start).getTime()
  const end = parseISO(phases[phases.length - 1].end).getTime()
  const span = Math.max(1, end - start)
  return (
    <div className="flex h-3 overflow-hidden rounded-full bg-[#1c2735]">
      {phases.map((phase) => {
        const width = ((parseISO(phase.end).getTime() - parseISO(phase.start).getTime()) / span) * 100
        return <div key={phase.name} style={{ width: `${width}%`, background: phase.color || '#38bdf8' }} />
      })}
    </div>
  )
}

function Target({ label, current, goal, pct }: { label: string; current: string; goal: string; pct: number }) {
  return (
    <div className="mb-3">
      <div className="mb-1 flex items-center justify-between text-sm">
        <span>{label}</span>
        <span className="font-bold">{current} <span className="font-medium text-muted">/ {goal}</span></span>
      </div>
      <Bar value={pct} />
    </div>
  )
}

function percent(current?: number | null, goal?: number | null): number {
  if (!current || !goal) return 0
  return Math.round((100 * current) / goal)
}
