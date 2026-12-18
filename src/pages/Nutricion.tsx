import { addDays, format, parseISO } from 'date-fns'
import { useEffect, useState } from 'react'
import { Big, Card, PageHeader, Segment } from '../components/ui.tsx'
import { ScreenState } from '../components/Shell.tsx'
import { ApiError, api } from '../lib/api.ts'
import { PLAN_SPORT, dayTitle, num } from '../lib/format.ts'
import type { Activity, HealthDay, NutritionPlan } from '../lib/types.ts'

type Offset = '-1' | '0' | '1'

export default function Nutricion() {
  const [offset, setOffset] = useState<Offset>('0')
  const [plan, setPlan] = useState<NutritionPlan | null>(null)
  const [missing, setMissing] = useState(false)
  const [activities, setActivities] = useState<Activity[]>([])
  const [sweat, setSweat] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const day = addDays(new Date(), Number(offset))
  const iso = format(day, 'yyyy-MM-dd')

  useEffect(() => {
    let live = true
    setLoading(true)
    setError(null)
    setMissing(false)
    const from = format(addDays(parseISO(iso), -7), 'yyyy-MM-dd')
    Promise.all([
      api<NutritionPlan>(`/api/v1/nutrition/plans/${iso}`).catch((reason: unknown) => {
        if (reason instanceof ApiError && reason.status === 404) return null
        throw reason
      }),
      api<{ activities: Activity[] }>(`/api/v1/activities?from=${from}&to=${iso}&limit=40`),
      api<{ days: HealthDay[] }>(`/api/v1/health/daily?from=${iso}&to=${iso}`),
    ]).then(([nutrition, list, health]) => {
      if (!live) return
      setPlan(nutrition)
      setMissing(nutrition == null)
      setActivities(list.activities)
      setSweat(health.days[0]?.sweat_ml ?? null)
    }).catch((reason: unknown) => {
      if (live) setError(reason instanceof Error ? reason.message : 'No se pudo cargar')
    }).finally(() => {
      if (live) setLoading(false)
    })
    return () => {
      live = false
    }
  }, [iso])

  return (
    <ScreenState loading={loading} error={error}>
      <div className="mb-1 text-xs text-muted">Plan del Nutricionista{plan ? ` · peso ${num(plan.body_weight_kg, 1)} kg` : ''}</div>
      <PageHeader title="Nutrición" />
      <Segment
        value={offset}
        options={[{ id: '-1', label: 'Ayer' }, { id: '0', label: 'Hoy' }, { id: '1', label: 'Mañana' }]}
        onChange={setOffset}
      />
      <div className="mb-2 text-right text-xs text-muted">{dayTitle(iso)}</div>
      {missing || !plan ? (
        <p className="rounded-2xl border border-dashed border-line px-4 py-6 text-sm text-muted">Aún no hay plan del Nutricionista para este día.</p>
      ) : (
        <>
          <Card title="Objetivos del día" className="mb-2.5">
            <div className="grid grid-cols-4 gap-1">
              <Macro value={num(plan.totals.cho_g)} unit="g" label={`CHO · ${num(plan.totals.cho_g_per_kg, 1)} g/kg`} color="#c6f432" />
              <Macro value={num(plan.totals.protein_g)} unit="g" label="Proteína" color="#38bdf8" />
              <Macro value={num(plan.totals.fat_g)} unit="g" label="Grasa" color="#f59e0b" />
              <Macro value={num(plan.totals.kcal)} label="kcal" />
            </div>
          </Card>
          <Card title="Reparto por horas" aside={`${plan.meals.length} tomas`} className="mb-2.5">
            {plan.meals.map((meal) => (
              <div key={`${meal.time}-${meal.name}`} className="flex items-start justify-between gap-3 border-t border-line py-2.5 first:border-t-0">
                <div className="min-w-0">
                  <div className="text-xs text-muted">{meal.time}</div>
                  <div className="font-semibold">{meal.name}</div>
                  {meal.foods ? <div className="text-sm text-muted">{meal.foods}</div> : null}
                </div>
                <div className="shrink-0 text-right text-sm text-muted">
                  {meal.cho_g > 0 ? `${num(meal.cho_g)} g CHO · ${num(meal.protein_g)} g P` : 'Sin CHO intra'}
                </div>
              </div>
            ))}
          </Card>
          <Card title="Fueling e hidratación">
            {(plan.sessions ?? []).map((session) => {
              const actual = actualPerHour(session.sport, iso, activities)
              return (
                <div key={`${session.sport}-${session.title}`} className="flex items-start justify-between gap-3 border-t border-line py-2.5 first:border-t-0">
                  <div>
                    <div className="font-semibold">{session.title || session.sport}</div>
                    <div className="text-sm text-muted">
                      {session.notes || `${session.duration_min} min`}
                      {actual != null ? ` · real ${num(actual, 0)} g/h (Garmin)` : ''}
                    </div>
                  </div>
                  <div className="font-bold">{num(session.cho_per_hour_g, 0)} g/h</div>
                </div>
              )
            })}
            <div className="flex items-center justify-between border-t border-line py-2.5">
              <div>
                <div className="font-semibold">Hidratación del día</div>
                {sweat != null ? <div className="text-sm text-muted">Sudor estimado (Garmin): {num(sweat / 1000, 1)} L</div> : null}
              </div>
              <div className="font-bold">{plan.hydration?.daily_target_l != null ? `${num(plan.hydration.daily_target_l, 1)} L` : '—'}</div>
            </div>
          </Card>
          {plan.updated_at ? <p className="mt-2 text-xs text-muted">Actualizado {plan.updated_at.replace('T', ' ').slice(0, 16)}</p> : null}
          {plan.notes ? <p className="mt-1 text-sm text-muted">{plan.notes}</p> : null}
        </>
      )}
    </ScreenState>
  )
}

function Macro({ value, unit, label, color }: { value: string; unit?: string; label: string; color?: string }) {
  return (
    <div className="min-w-0">
      <Big value={value} unit={unit} color={color} className="text-xl" />
      <div className="mt-1 text-[11px] text-muted">{label}</div>
    </div>
  )
}

function actualPerHour(sport: string, iso: string, activities: Activity[]): number | null {
  const internal = PLAN_SPORT[sport] || sport
  const matches = activities.filter((item) => item.sport === internal && item.cho_consumed_g && item.duration_s)
  const chosen = matches.find((item) => item.date === iso) || matches[0]
  if (!chosen?.cho_consumed_g || !chosen.duration_s) return null
  return chosen.cho_consumed_g / (chosen.duration_s / 3600)
}
