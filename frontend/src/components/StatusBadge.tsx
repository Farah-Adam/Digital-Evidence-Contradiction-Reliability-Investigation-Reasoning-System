export type StatusTone = 'ok' | 'warning' | 'critical' | 'neutral' | 'pending' | 'primary'

const TONE_STYLES: Record<StatusTone, { classes: string; dot: string; icon: string }> = {
  ok: { classes: 'border-success/25 bg-success/8 text-success', dot: 'bg-success', icon: '✓' },
  warning: { classes: 'border-warning/25 bg-warning/8 text-warning', dot: 'bg-warning', icon: '!' },
  critical: { classes: 'border-critical/25 bg-critical/8 text-critical', dot: 'bg-critical', icon: '✕' },
  neutral: { classes: 'border-line-strong bg-surface-2 text-ink-muted', dot: 'bg-ink-faint', icon: '•' },
  pending: { classes: 'border-line-strong bg-surface-2 text-ink-muted', dot: 'bg-ink-faint', icon: '…' },
  primary: { classes: 'border-primary/25 bg-primary/8 text-primary', dot: 'bg-primary', icon: '▸' },
}

interface StatusBadgeProps {
  tone: StatusTone
  /** Always required: status must never be conveyed by colour alone. */
  label: string
  /** Optional icon override (decorative; the label carries the meaning). */
  icon?: string
}

export function StatusBadge({ tone, label, icon }: StatusBadgeProps) {
  const style = TONE_STYLES[tone]
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-medium ${style.classes}`}
    >
      {icon ? (
        <span aria-hidden="true" className="font-mono text-[10px]">
          {icon}
        </span>
      ) : (
        <span aria-hidden="true" className={`inline-block h-1.5 w-1.5 rounded-full ${style.dot}`} />
      )}
      {label}
    </span>
  )
}
