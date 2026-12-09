import type { ReactNode } from 'react'

interface PanelProps {
  title: string
  description?: string
  actions?: ReactNode
  children: ReactNode
}

export function Panel({ title, description, actions, children }: PanelProps) {
  return (
    <section className="rounded-xl border border-line bg-surface-1 shadow-sm transition-shadow hover:shadow-md">
      <header className="flex items-start justify-between gap-4 border-b border-line bg-surface-2/40 px-5 py-4">
        <div>
          <h2 className="text-sm font-semibold text-ink">{title}</h2>
          {description ? <p className="mt-0.5 text-xs text-ink-muted">{description}</p> : null}
        </div>
        {actions}
      </header>
      <div className="px-5 py-4">{children}</div>
    </section>
  )
}
