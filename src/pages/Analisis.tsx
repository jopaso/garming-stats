import { Link } from 'react-router-dom'
import { Card, PageHeader } from '../components/ui.tsx'
import { ScreenState } from '../components/Shell.tsx'
import { SPORT, num, paceLabel } from '../lib/format.ts'
import { useQuery } from '../lib/useQuery.ts'

interface Analysis {
  by_sport: { sport: string; hours: number; distance_km: number; tss: number; count: number }[]
  hr_zones: { zone: number; seconds: number; pct: number }[]
  records: Record<string, { label: string; activity_id: number; date: string; title: string; pace_s: number }[]>
  pending: string[]
}

export default function Analisis() {
  const query = useQuery<Analysis>('/api/v1/analysis')
  const data = query.data
  return (
    <ScreenState loading={query.loading} error={query.error}>
      <PageHeader title="Análisis" kicker="Últimos 28 días" />
      {data ? (
        <>
          <Card title="Carga por deporte" className="mb-2.5">
            {data.by_sport.length === 0 ? <p className="text-sm text-muted">Sin actividades en el periodo.</p> : data.by_sport.map((row) => (
              <div key={row.sport} className="flex items-center justify-between border-t border-line py-2 text-sm first:border-t-0">
                <span>{SPORT[row.sport]?.label || row.sport}</span>
                <span className="text-muted">{num(row.hours, 1)} h · {num(row.distance_km, 0)} km · TSS {num(row.tss)}</span>
              </div>
            ))}
          </Card>
          <Card title="Zonas de FC" className="mb-2.5">
            {data.hr_zones.map((zone) => (
              <div key={zone.zone} className="mb-2 grid grid-cols-[28px_minmax(0,1fr)_40px] items-center gap-2 text-xs">
                <span>Z{zone.zone}</span>
                <div className="h-2 overflow-hidden rounded-full bg-[#1c2735]"><div className="h-full bg-lime" style={{ width: `${zone.pct}%` }} /></div>
                <span className="text-right text-muted">{zone.pct} %</span>
              </div>
            ))}
          </Card>
          <Card title="Mejores ritmos aproximados" className="mb-2.5">
            {Object.entries(data.records).flatMap(([sport, rows]) => rows.map((row) => (
              <Link key={`${sport}-${row.label}`} to={`/entrenos/${row.activity_id}`} className="flex min-h-11 items-center justify-between border-t border-line py-2 text-sm first:border-t-0">
                <span>{SPORT[sport]?.label} · {row.label}</span>
                <span className="text-muted">{paceLabel(sport === 'swimming' ? Math.round(row.pace_s / 10) : row.pace_s)}{sport === 'swimming' ? '/100 m' : '/km'}</span>
              </Link>
            )))}
          </Card>
          <Card title="Más adelante">
            <ul className="list-disc space-y-1 pl-4 text-sm text-muted">
              {data.pending.map((item) => <li key={item}>{item}</li>)}
            </ul>
          </Card>
        </>
      ) : null}
    </ScreenState>
  )
}
