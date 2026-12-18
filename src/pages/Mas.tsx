import { Link } from 'react-router-dom'
import { PageHeader } from '../components/ui.tsx'

const links = [
  { to: '/rendimiento', title: 'Rendimiento', text: 'CTL, ATL, TSB, FTP y zonas' },
  { to: '/camino', title: 'Camino al Vihalf', text: 'Fases, objetivos y sesiones clave' },
  { to: '/analisis', title: 'Análisis', text: 'Carga, zonas y mejores ritmos' },
  { to: '/ajustes', title: 'Ajustes', text: 'FTP, FC, zonas, peso y objetivo' },
]

export default function Mas() {
  return (
    <>
      <PageHeader title="Más" />
      <div className="overflow-hidden rounded-2xl border border-line bg-card">
        {links.map((link) => (
          <Link key={link.to} to={link.to} className="flex min-h-16 items-center justify-between border-t border-line px-4 first:border-t-0">
            <span>
              <span className="block font-semibold">{link.title}</span>
              <span className="text-sm text-muted">{link.text}</span>
            </span>
            <span className="text-muted">›</span>
          </Link>
        ))}
      </div>
    </>
  )
}
