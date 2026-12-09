import { MutationCache, QueryCache, QueryClient } from '@tanstack/react-query'

import { CURRENT_USER_KEY } from '../features/auth/useCurrentUser'
import { ApiError } from '../services/api'

interface Options {
  retry?: number | false
}

export function createQueryClient({ retry = 1 }: Options = {}): QueryClient {
  // A 401 from any request means the session expired or was revoked: mark the user as
  // signed out, which makes the route guard send them to the sign-in page.
  const onError = (error: unknown) => {
    if (error instanceof ApiError && error.status === 401) {
      queryClient.setQueryData(CURRENT_USER_KEY, null)
    }
  }

  const queryClient: QueryClient = new QueryClient({
    queryCache: new QueryCache({ onError }),
    mutationCache: new MutationCache({ onError }),
    defaultOptions: {
      queries: {
        retry: (failureCount, error) =>
          !(error instanceof ApiError && error.status >= 400 && error.status < 500) &&
          retry !== false &&
          failureCount < retry,
        refetchOnWindowFocus: false,
        staleTime: 10_000,
      },
    },
  })
  return queryClient
}
