import type { ReactNode } from 'react'

export function Card({
  title,
  aside,
  children,
  tone,
  className = '',
}: {
  title: string
  aside?: ReactNode
  children: ReactNode
  tone?: 'plan'
  className?: string
}) {
  const skin = tone === 'plan'
    ? 'border-[#2a3f17] bg-gradient-to-br from-[#17240f] to-card'
    : 'border-line bg-card'
  return (
    <section className={`rounded-2xl border px-3.5 py-3 ${skin} ${className}`}>
      {title || aside ? (
        <h2 className="mb-2 flex items-center justify-between gap-3 text-[11px] font-bold tracking-[0.1em] text-muted uppercase">
          <span>{title}</span>
          {aside ? <span className="text-[11px] font-medium tracking-normal text-faint normal-case">{aside}</span> : null}
        </h2>
      ) : null}
      {children}
    </section>
  )
}

export function Big({
  value,
  unit,
  color,
  className = '',
}: {
  value: string
  unit?: string
  color?: string
  className?: string
}) {
  return (
    <div className={`text-[26px] leading-none font-extrabold tracking-tight ${className}`} style={{ color }}>
      {value}
      {unit ? <small className="ml-0.5 text-[13px] font-semibold text-muted">{unit}</small> : null}
    </div>
  )
}

export function Dot({ color }: { color: string }) {
  return <i className="mr-1.5 inline-block h-2.5 w-2.5 shrink-0 rounded-[3px]" style={{ background: color }} />
}

export function Pill({ children, tone = 'neutral' }: { children: ReactNode; tone?: 'neutral' | 'ok' | 'warn' }) {
  const skin = tone === 'ok' ? 'bg-[#12301f] text-[#4ade80]' : tone === 'warn' ? 'bg-[#33290d] text-[#fbbf24]' : 'bg-[#1c2735] text-[#aab6c5]'
  return <span className={`inline-flex items-center rounded-full px-2.5 py-1 text-[11.5px] font-bold whitespace-nowrap ${skin}`}>{children}</span>
}

export function Bar({ value }: { value: number }) {
  const width = Math.max(0, Math.min(100, value))
  return (
    <div className="h-2.5 overflow-hidden rounded-full bg-[#1c2735]">
      <div className="h-full rounded-full bg-lime" style={{ width: `${width}%` }} />
    </div>
  )
}

export function PageHeader({
  kicker,
  title,
  chip,
}: {
  kicker?: string
  title: string
  chip?: string
}) {
  return (
    <header className="mb-3 flex items-start justify-between gap-3">
      <div className="min-w-0">
        {kicker ? <div className="text-xs text-muted">{kicker}</div> : null}
        <h1 className="text-2xl font-extrabold tracking-tight lg:text-[28px]">{title}</h1>
      </div>
      {chip ? <span className="shrink-0 rounded-full bg-[#17240f] px-2.5 py-1.5 text-xs font-bold text-lime">{chip}</span> : null}
    </header>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="rounded-2xl border border-dashed border-line px-4 py-6 text-sm text-muted">{children}</p>
}

export function Segment<T extends string | number>({
  value,
  options,
  onChange,
}: {
  value: T
  options: { id: T; label: string }[]
  onChange: (id: T) => void
}) {
  return (
    <div className="mb-2.5 grid gap-1 rounded-xl border border-line bg-card p-1" style={{ gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))` }}>
      {options.map((option) => (
        <button
          key={option.id}
          type="button"
          onClick={() => onChange(option.id)}
          className={`min-h-11 rounded-lg px-1 text-[12.5px] font-semibold ${value === option.id ? 'bg-[#223042] text-white' : 'text-[#8b98a9]'}`}
        >
          {option.label}
        </button>
      ))}
    </div>
  )
}
