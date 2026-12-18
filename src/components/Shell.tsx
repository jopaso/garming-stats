import type { ReactNode } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useQuery } from '../lib/useQuery.ts'

const tabs = [
  { to: '/', label: 'Hoy', end: true },
  { to: '/entrenos', label: 'Entrenos', end: false },
  { to: '/salud', label: 'Salud', end: false },
  { to: '/nutricion', label: 'Nutrición', end: false },
  { to: '/mas', label: 'Más', end: false },
]

const side = [
  { to: '/', label: 'Hoy', end: true },
  { to: '/entrenos', label: 'Entrenos', end: false },
  { to: '/salud', label: 'Salud', end: false },
  { to: '/rendimiento', label: 'Rendimiento', end: false },
  { to: '/nutricion', label: 'Nutrición', end: false },
  { to: '/camino', label: 'Camino al Vihalf', end: false },
]

function Icon({ name }: { name: string }) {
  const common = { viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, className: 'h-5 w-5' }
  if (name === 'Hoy') return <svg {...common}><path d="M4 10.5 12 4l8 6.5V20a1 1 0 0 1-1 1h-5v-6H10v6H5a1 1 0 0 1-1-1z" /></svg>
  if (name === 'Entrenos') return <svg {...common}><path d="M4 15c2-4 4-6 8-6s6 2 8 6" /><path d="M8 19c1.2-2 2.4-3 4-3s2.8 1 4 3" /></svg>
  if (name === 'Salud') return <svg {...common}><path d="M12 20s-7-4.4-7-9a4 4 0 0 1 7-2 4 4 0 0 1 7 2c0 4.6-7 9-7 9z" /></svg>
  if (name === 'Nutrición') return <svg {...common}><path d="M12 3c2 4 2 7 0 10 3 0 6 2 6 5H6c0-3 3-5 6-5-2-3-2-6 0-10z" /></svg>
  return <svg {...common}><circle cx="6" cy="12" r="1.2" fill="currentColor" /><circle cx="12" cy="12" r="1.2" fill="currentColor" /><circle cx="18" cy="12" r="1.2" fill="currentColor" /></svg>
}

function Item({ to, label, end }: { to: string; label: string; end: boolean }) {
  return (
    <NavLink
      to={to}
      end={end}
      className={({ isActive }) =>
        `flex min-h-11 items-center gap-2.5 rounded-lg px-2.5 text-sm font-medium ${isActive ? 'bg-[#18222e] text-white' : 'text-[#8b98a9]'}`
      }
    >
      {({ isActive }) => (
        <>
          <i className={`h-2 w-2 rounded-[3px] ${isActive ? 'bg-lime' : 'bg-[#2a3544]'}`} />
          {label}
        </>
      )}
    </NavLink>
  )
}

export default function Shell() {
  const location = useLocation()
  const health = useQuery<{ demo: boolean }>('/api/v1/health')
  const sync = useQuery<{ message?: string; status?: string }>('/api/v1/sync/status')
  const masPaths = ['/mas', '/rendimiento', '/camino', '/analisis', '/ajustes']
  const masActive = masPaths.some((path) => location.pathname.startsWith(path))

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[220px_minmax(0,1fr)]">
      <aside className="hidden border-r border-line bg-nav lg:flex lg:min-h-dvh lg:flex-col lg:px-3.5 lg:py-5">
        <div className="mb-5 flex items-center gap-2.5 px-1.5 text-base font-extrabold">
          <i className="h-7 w-7 rounded-lg bg-gradient-to-br from-lime to-teal-300" />
          Endurance HQ
        </div>
        <nav className="flex flex-col gap-0.5">
          {side.map((link) => <Item key={link.to} {...link} />)}
          <div className="mt-4 mb-1 px-2.5 text-[10px] font-bold tracking-[0.12em] text-faint">MÁS</div>
          <Item to="/analisis" label="Análisis" end={false} />
          <Item to="/ajustes" label="Ajustes" end={false} />
        </nav>
        <div className="mt-auto rounded-xl border border-line p-2.5 text-[11px] leading-relaxed text-[#6b7a8d]">
          {sync.data?.message || 'Sin sincronización reciente'}
        </div>
      </aside>
      <div className="min-w-0">
        {health.data?.demo ? (
          <div className="bg-[#17240f] px-4 py-1.5 text-center text-[11px] font-semibold text-lime">
            Datos de demostración · atleta ficticio Casey
          </div>
        ) : null}
        <main className="mx-auto w-full max-w-6xl px-4 pt-4 pb-28 lg:px-7 lg:pt-6 lg:pb-10">
          <Outlet />
        </main>
      </div>
      <nav className="fixed inset-x-0 bottom-0 z-20 flex border-t border-line bg-nav px-1 pt-2 pb-[max(8px,env(safe-area-inset-bottom))] lg:hidden">
        {tabs.map((tab) => (
          <NavLink
            key={tab.to}
            to={tab.to}
            end={tab.end}
            className={({ isActive }) => {
              const on = tab.to === '/mas' ? masActive : isActive
              return `flex min-h-14 flex-1 flex-col items-center justify-center gap-1 text-[11px] ${on ? 'text-lime' : 'text-[#6b7a8d]'}`
            }}
          >
            {({ isActive }) => {
              const on = tab.to === '/mas' ? masActive : isActive
              return (
                <>
                  <span className={`flex h-6 w-6 items-center justify-center rounded-md ${on ? 'bg-lime text-[#102000]' : 'bg-[#223042]'}`}>
                    <Icon name={tab.label} />
                  </span>
                  {tab.label}
                </>
              )
            }}
          </NavLink>
        ))}
      </nav>
    </div>
  )
}

export function ScreenState({ loading, error, children }: { loading: boolean; error: string | null; children: ReactNode }) {
  if (loading) return <p className="py-10 text-sm text-muted">Cargando…</p>
  if (error) return <p className="py-10 text-sm text-[#fb7185]">{error}</p>
  return children
}
