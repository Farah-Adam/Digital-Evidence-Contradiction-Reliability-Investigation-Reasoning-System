/** Only same-app paths are accepted, so `?next=` cannot be used as an open redirect. */
export function safeNextPath(next: string | null): string {
  if (!next || !next.startsWith('/') || next.startsWith('//') || next.startsWith('/\\')) {
    return '/investigations'
  }
  return next
}
