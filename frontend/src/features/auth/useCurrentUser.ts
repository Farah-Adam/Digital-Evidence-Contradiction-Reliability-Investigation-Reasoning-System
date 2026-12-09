import { useQuery } from '@tanstack/react-query'

import { fetchCurrentUser } from '../../services/auth'

export const CURRENT_USER_KEY = ['auth', 'me'] as const

/** `data` is the user, `null` when signed out, or undefined while loading. */
export function useCurrentUser() {
  return useQuery({
    queryKey: CURRENT_USER_KEY,
    queryFn: ({ signal }) => fetchCurrentUser(signal),
    staleTime: 60_000,
    retry: false,
  })
}
