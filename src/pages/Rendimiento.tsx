import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Big, Card, PageHeader, Pill, Segment } from '../components/ui.tsx'
import { ScreenState } from '../components/Shell.tsx'
import { num } from '../lib/format.ts'
import type { PerfSport } from '../lib/store.ts'
import { useUi } from '../lib/store.ts'
import type { Performance } from '../lib/types.ts'
import { useQuery } from '../lib/useQuery.ts'

const sports: { id: PerfSport; label: string }[] = [
  { id: 'all', label: 'Todo' },
  { id: 'cycling', label: 'Bici' },
  { id: 'running', label: 'Correr' },
  { id: 'swimming', label: 'Nadar' },
]

export default function Rendimiento() {
  const sport = useUi((state) => state.perfSport)
  const setSport = useUi((state) => state.setPerfSport)
  const query = useQuery<Performance>(`/api/v1/performance?sport=${sport}&days=180`)
  const data = query.data
  const tsb = data?.tsb
  return (
    <ScreenState loading={query.loading} error={query.error}>
      <div className="mb-1 text-xs text-muted">Carga, forma y umbrales</div>
      <PageHeader title="Rendimiento" />
      <Segment value={sport} options={sports} onChange={setSport} />
      {data ? (
        <>
          <Card title="Fitness · fatiga · forma" aside="6 meses" className="mb-2.5">
            <div className="mb-2 flex items-start justify-between gap-2">
              <div className="text-lg">
                <LegendDot color="#c6f432" /> <b>{fmt(data.ctl)}</b> <span className="text-xs text-muted">CTL</span>
                {'  '}<LegendDot color="#fb7185" /> <b>{fmt(data.atl)}</b> <span className="text-xs text-muted">ATL</span>
                {'  '}<b className={tsb != null && tsb < 0 ? 'text-[#fbbf24]' : ''}>{fmt(data.tsb)}</b> <span className="text-xs text-muted">TSB</span>
              </div>
              <Pill tone="ok">{data.status}</Pill>
            </div>
            <div className="h-32">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data.series}>
                  <CartesianGrid stroke="#1b2430" vertical={false} />
                  <XAxis dataKey="date" tick={{ fill: '#566377', fontSize: 10 }} tickFormatter={(value) => String(value).slice(5)} minTickGap={28} />
                  <YAxis hide />
                  <Tooltip contentStyle={{ background: '#111823', border: '1px solid #1b2430', borderRadius: 12, fontSize: 12 }} />
                  <Line type="monotone" dataKey="ctl" name="CTL" stroke="#c6f432" dot={false} strokeWidth={2} />
                  <Line type="monotone" dataKey="atl" name="ATL" stroke="#fb7185" dot={false} strokeWidth={1.6} />
                  <Line type="monotone" dataKey="tsb" name="TSB" stroke="#38bdf8" dot={false} strokeWidth={1.6} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </Card>
          <div className="mb-2.5 grid grid-cols-2 gap-2.5">
            <Card title="FTP">
              <Big value={data.ftp_w ? String(data.ftp_w) : '—'} unit="W" color="#f59e0b" />
              <div className="mt-1 text-xs text-muted">
                {data.w_per_kg ? `${num(data.w_per_kg, 2)} W/kg` : 'Configura el FTP en Ajustes'}
                {data.ftp_delta_w ? ` · ${data.ftp_delta_w > 0 ? '+' : ''}${data.ftp_delta_w} W` : ''}
              </div>
              <div className="mt-2 h-12">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.ftp_history}>
                    <Line type="monotone" dataKey="ftp_w" stroke="#f59e0b" strokeWidth={2} dot={{ r: 3 }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Card>
            <Card title="VO2max">
              <div className="flex gap-4">
                <div><Big value={data.vo2max_run ? String(Math.round(data.vo2max_run)) : '—'} /><div className="text-xs text-muted">carrera</div></div>
                <div><Big value={data.vo2max_bike ? String(Math.round(data.vo2max_bike)) : '—'} /><div className="text-xs text-muted">bici</div></div>
              </div>
              <p className="mt-3 text-xs text-muted">El valor llega con el sync de Garmin. Aquí se muestra el último que hay en la base.</p>
            </Card>
          </div>
          <Card title="Zonas de potencia" aside={data.ftp_w ? `FTP ${data.ftp_w} W` : undefined}>
            {data.power_zones.length === 0 ? <p className="text-sm text-muted">Guarda tu FTP en Ajustes para calcular las zonas.</p> : (
              <ul className="space-y-2">
                {data.power_zones.map((zone) => (
                  <li key={zone.zone} className="flex items-center justify-between gap-3 text-sm">
                    <span><i className="mr-2 inline-block h-2.5 w-2.5 rounded-sm" style={{ background: ['#64748b', '#a3e635', '#eab308', '#f97316', '#fb7185', '#a78bfa'][zone.zone - 1] }} />Z{zone.zone} {zone.name}</span>
                    <span className="text-muted">{zone.zone === 1 ? `< ${zone.max_w} W` : `${zone.min_w}–${zone.max_w} W`}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </>
      ) : null}
    </ScreenState>
  )
}

function fmt(value: number | null): string {
  if (value == null) return '—'
  return num(value, 0)
}

function LegendDot({ color }: { color: string }) {
  return <i className="inline-block h-2 w-2 rounded-full" style={{ background: color }} />
}
