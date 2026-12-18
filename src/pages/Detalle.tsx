import { Link, useParams } from 'react-router-dom'
import { useEffect } from 'react'
import { CircleMarker, MapContainer, Polyline, TileLayer, useMap } from 'react-leaflet'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import 'leaflet/dist/leaflet.css'
import { Card, Dot, Pill } from '../components/ui.tsx'
import { ScreenState } from '../components/Shell.tsx'
import { ZONE_COLORS, clock, dayTitle, num, paceLabel, sportColor } from '../lib/format.ts'
import type { Activity, HrZone, Lap, Planned, Sample } from '../lib/types.ts'
import { useQuery } from '../lib/useQuery.ts'

interface Detail extends Activity {
  laps: Lap[]
  hr_zones: HrZone[]
  samples: Sample[]
  route: [number, number][]
  compliance_pct: number | null
  cho_consumed_g: number | null
  fluids_ml: number | null
  planned: Planned | null
}

export default function Detalle() {
  const params = useParams()
  const query = useQuery<Detail>(params.id ? `/api/v1/activities/${params.id}` : null)
  const activity = query.data
  return (
    <ScreenState loading={query.loading} error={query.error}>
      {activity ? (
        <>
          <Link to="/entrenos" className="mb-2 inline-flex min-h-11 items-center text-sm text-muted">‹ Actividades · {dayTitle(activity.date)}</Link>
          <h1 className="mb-2 text-2xl font-extrabold tracking-tight">
            <Dot color={sportColor(activity.sport)} />
            {activity.title}
          </h1>
          <div className="mb-3 flex flex-wrap gap-2">
            {activity.compliance_pct != null ? <Pill tone="ok">Cumplido {num(activity.compliance_pct)} %</Pill> : null}
            {activity.planned ? <Pill tone="warn">Plan vinculado</Pill> : null}
          </div>
          <div className="mb-2.5 grid grid-cols-3 gap-2">
            <Stat label="Distancia" value={activity.distance_km ? `${num(activity.distance_km, 1)} km` : '—'} />
            <Stat label="Tiempo" value={clock(activity.duration_s)} />
            <Stat label={activity.sport === 'cycling' ? 'Potencia' : 'Ritmo medio'} value={activity.sport === 'cycling' ? (activity.avg_power ? `${activity.avg_power} W` : '—') : `${paceLabel(activity.avg_pace_s)} /km`} />
            <Stat label="FC media" value={activity.avg_hr ? `${activity.avg_hr} ppm` : '—'} />
            <Stat label="Efecto aeróbico" value={activity.aerobic_te ? num(activity.aerobic_te, 1) : '—'} />
            <Stat label="Calorías" value={activity.calories ? `${num(activity.calories)} kcal` : '—'} />
          </div>
          <Card title="Ruta y FC / ritmo" aside={aside(activity)} className="mb-2.5">
            <div className="grid grid-cols-[112px_minmax(0,1fr)] gap-2">
              <div className="h-36 overflow-hidden rounded-xl">
                {activity.route.length > 1 ? (
                  <MapContainer center={activity.route[0]} zoom={13} zoomControl={false} attributionControl={false} style={{ height: '100%', width: '100%' }}>
                    <TileLayer attribution="" url="https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png" />
                    <FitRoute positions={activity.route} />
                    <Polyline positions={activity.route} pathOptions={{ color: sportColor(activity.sport), weight: 3 }} />
                    <CircleMarker center={activity.route[0]} radius={5} pathOptions={{ color: '#c6f432', fillColor: '#c6f432', fillOpacity: 1 }} />
                  </MapContainer>
                ) : <div className="flex h-full items-center justify-center bg-[#0d151d] text-center text-[11px] text-muted">Sin recorrido</div>}
              </div>
              <div className="h-36 min-w-0">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={activity.samples}>
                    <CartesianGrid stroke="#1b2430" vertical={false} />
                    <XAxis dataKey="minute" hide />
                    <YAxis yAxisId="hr" hide />
                    <YAxis yAxisId="pace" orientation="right" hide reversed />
                    <Tooltip contentStyle={{ background: '#111823', border: '1px solid #1b2430', borderRadius: 12, fontSize: 12 }} />
                    <Line yAxisId="hr" type="monotone" dataKey="hr" name="FC" stroke="#fb7185" dot={false} strokeWidth={1.6} />
                    <Line yAxisId="pace" type="monotone" dataKey="pace_s" name="Ritmo" stroke="#38bdf8" dot={false} strokeWidth={1.6} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="mt-1 flex gap-3 text-[11px] text-muted">
              <span><i className="mr-1 inline-block h-2 w-2 rounded-full bg-[#fb7185]" />FC</span>
              <span><i className="mr-1 inline-block h-2 w-2 rounded-full bg-[#38bdf8]" />Ritmo</span>
            </div>
          </Card>
          {activity.laps.length > 0 ? (
            <Card title="Parciales" aside="por series" className="mb-2.5">
              <table className="w-full border-collapse text-[12.5px]">
                <thead>
                  <tr className="text-left text-[10px] tracking-wide text-faint uppercase">
                    <th className="py-1 pr-1 font-bold">#</th>
                    <th className="py-1 font-bold">Tipo</th>
                    <th className="py-1 font-bold">Dist.</th>
                    <th className="py-1 font-bold">Ritmo</th>
                    <th className="py-1 font-bold">FC</th>
                  </tr>
                </thead>
                <tbody>
                  {activity.laps.map((lap) => (
                    <tr key={lap.index} className="border-t border-line">
                      <td className="py-1.5 pr-1">{lap.index}</td>
                      <td className="py-1.5">{lap.kind || 'parcial'}</td>
                      <td className="py-1.5">{num(lap.distance, 2)} km</td>
                      <td className="py-1.5 font-semibold text-sky-300">{paceLabel(lap.avgPace)}/km</td>
                      <td className="py-1.5">{lap.avgHR ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          ) : null}
          {activity.hr_zones.length > 0 ? (
            <Card title="Tiempo en zonas FC">
              <div className="space-y-2">
                {activity.hr_zones.map((zone) => (
                  <div key={zone.zone} className="grid grid-cols-[28px_minmax(0,1fr)_36px] items-center gap-2 text-xs">
                    <span className="font-bold text-muted">Z{zone.zone}</span>
                    <div className="h-2 overflow-hidden rounded-full bg-[#1c2735]">
                      <div className="h-full rounded-full" style={{ width: `${zone.pct ?? 0}%`, background: ZONE_COLORS[(zone.zone || 1) - 1] }} />
                    </div>
                    <span className="text-right text-muted">{zone.pct ?? 0} %</span>
                  </div>
                ))}
              </div>
            </Card>
          ) : null}
          {activity.cho_consumed_g ? (
            <p className="mt-3 text-sm text-muted">
              Fueling registrado en la actividad: {num(activity.cho_consumed_g)} g de CHO
              {activity.fluids_ml ? ` y ${num(activity.fluids_ml / 1000, 1)} L de líquido` : ''}.
            </p>
          ) : null}
        </>
      ) : null}
    </ScreenState>
  )
}

function FitRoute({ positions }: { positions: [number, number][] }) {
  const map = useMap()
  useEffect(() => {
    map.fitBounds(positions, { padding: [12, 12] })
  }, [map, positions])
  return null
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-2xl border border-line bg-card px-3 py-2.5">
      <div className="text-[11px] text-muted">{label}</div>
      <div className="text-lg font-extrabold">{value}</div>
    </div>
  )
}

function aside(activity: Detail): string {
  const parts = []
  if (activity.elevation_m) parts.push(`+${num(activity.elevation_m)} m`)
  if (activity.avg_cadence) parts.push(`cadencia ${activity.avg_cadence}`)
  return parts.join(' · ')
}
