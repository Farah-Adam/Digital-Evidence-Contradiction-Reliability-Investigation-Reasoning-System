interface ErrorNoticeProps {
  message: string
  title?: string
}

/** Inline error, announced to assistive technology. */
export function ErrorNotice({ message, title = 'Error' }: ErrorNoticeProps) {
  return (
    <div
      role="alert"
      className="flex items-start gap-2.5 rounded-lg border border-critical/25 bg-critical/5 px-4 py-3 text-sm"
    >
      <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-critical/15 text-xs text-critical">
        ✕
      </span>
      <div>
        <span className="font-semibold text-critical">{title}</span>
        <p className="mt-0.5 text-ink-muted">{message}</p>
      </div>
    </div>
  )
}
