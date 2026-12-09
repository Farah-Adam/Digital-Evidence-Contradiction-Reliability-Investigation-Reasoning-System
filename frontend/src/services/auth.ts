import type { CurrentUser } from '../types/auth'
import { ApiError, getJson, sendJson } from './api'

/** The signed-in user, or `null` when there is no valid session. */
export async function fetchCurrentUser(signal?: AbortSignal): Promise<CurrentUser | null> {
  try {
    return await getJson<CurrentUser>('/auth/me', { signal })
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null
    throw error
  }
}

export function login(email: string, password: string): Promise<CurrentUser> {
  return sendJson<CurrentUser>('POST', '/auth/login', { email, password })
}

export function logout(): Promise<void> {
  return sendJson<void>('POST', '/auth/logout')
}
