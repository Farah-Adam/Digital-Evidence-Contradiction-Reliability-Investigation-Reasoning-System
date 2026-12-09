import { Navigate, Outlet, useLocation } from 'react-router'

import { ErrorNotice } from '../../components/ErrorNotice'
import { errorMessage } from '../../services/api'
import { useCurrentUser } from './useCurrentUser'

/** Route guard for the UI only; the backend enforces authorization on every endpoint. */
export function RequireAuth() {
  const location = useLocation()
  const { data: user, isPending, isError, error } = useCurrentUser()

  if (isPending) {
    return <p className="text-sm text-ink-muted">Checking session…</p>
  }
  if (isError) {
    return <ErrorNotice title="Session check failed" message={errorMessage(error)} />
  }
  if (!user) {
    const next = `${location.pathname}${location.search}`
    return <Navigate to={`/login?next=${encodeURIComponent(next)}`} replace />
  }
  return <Outlet />
}
