const buttonBase =
  'inline-flex items-center justify-center gap-1.5 rounded-lg px-4 py-2.5 text-sm font-medium transition-all duration-150 disabled:cursor-not-allowed disabled:opacity-50'

export const buttonPrimary = `${buttonBase} bg-primary text-white hover:bg-primary-strong active:scale-[0.97] shadow-sm hover:shadow-md`
export const buttonSecondary = `${buttonBase} border border-line-strong bg-surface-1 text-ink hover:bg-surface-2 hover:border-ink-faint/30 active:scale-[0.97] shadow-sm`
export const buttonDanger = `${buttonBase} border border-critical/30 bg-critical/5 text-critical hover:bg-critical/10 hover:border-critical/50 active:scale-[0.97]`

export const inputBase =
  'w-full rounded-lg border border-line-strong bg-surface-1 px-3 py-2.5 text-sm text-ink placeholder:text-ink-faint focus:border-primary focus:ring-2 focus:ring-primary/20 focus:bg-white transition-all duration-150'

export const labelBase = 'block text-xs font-semibold uppercase tracking-wide text-ink-muted'
