/** Shared TanStack Query keys, so mutations elsewhere can update or invalidate them. */
export function caseDetailKey(id: string) {
  return ['investigations', 'detail', id] as const
}

export function evidenceKey(id: string) {
  return ['evidence', 'detail', id] as const
}
