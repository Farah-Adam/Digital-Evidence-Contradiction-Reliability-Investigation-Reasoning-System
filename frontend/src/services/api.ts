/**
 * Minimal API client. All requests go to the same origin under `/api`; in development
 * the Vite dev server proxies them to the FastAPI backend, so no API URL is baked into
 * the bundle and no CORS is needed for the dev workflow.
 *
 * Authentication uses an HttpOnly session cookie set by the backend; the frontend never
 * sees or stores the token.
 */

export const API_BASE = '/api'

export class ApiError extends Error {
  readonly status: number
  /** Machine-readable code from the backend (e.g. `not_found`, `invalid_status_transition`). */
  readonly code: string | undefined
  /** Field-level messages from a 422 validation response, keyed by field name. */
  readonly fieldErrors: Record<string, string>

  constructor(
    status: number,
    message: string,
    code?: string,
    fieldErrors: Record<string, string> = {},
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.fieldErrors = fieldErrors
  }
}

export interface RequestOptions {
  /** HTTP statuses (besides 2xx) whose JSON body is a valid, expected response. */
  acceptStatuses?: number[]
  signal?: AbortSignal
}

interface ValidationIssue {
  loc?: unknown[]
  msg?: string
}

async function toApiError(response: Response): Promise<ApiError> {
  let body: unknown
  try {
    body = await response.json()
  } catch {
    return new ApiError(response.status, `Request failed with status ${response.status}.`)
  }
  const detail = (body as { detail?: unknown; code?: unknown } | null)?.detail
  const code = (body as { code?: unknown } | null)?.code

  if (typeof detail === 'string') {
    return new ApiError(response.status, detail, typeof code === 'string' ? code : undefined)
  }
  if (Array.isArray(detail)) {
    const fieldErrors: Record<string, string> = {}
    for (const issue of detail as ValidationIssue[]) {
      const field = issue.loc?.filter((part) => part !== 'body' && part !== 'query').join('.')
      if (field && issue.msg && !(field in fieldErrors)) {
        fieldErrors[field] = issue.msg.replace(/^Value error, /, '')
      }
    }
    return new ApiError(response.status, 'Some fields are invalid.', 'validation_error', fieldErrors)
  }
  return new ApiError(response.status, `Request failed with status ${response.status}.`)
}

async function request<T>(
  method: string,
  path: string,
  body: unknown,
  options: RequestOptions,
): Promise<T> {
  let response: Response
  const isBlob = typeof Blob !== 'undefined' && body instanceof Blob
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (isBlob) headers['Content-Type'] = (body as Blob).type || 'application/octet-stream'
  else if (body !== undefined) headers['Content-Type'] = 'application/json'
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: isBlob ? (body as Blob) : body === undefined ? undefined : JSON.stringify(body),
      credentials: 'same-origin',
      signal: options.signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw error
    }
    throw new ApiError(0, 'The API could not be reached.')
  }

  if (!response.ok && !options.acceptStatuses?.includes(response.status)) {
    throw await toApiError(response)
  }
  if (response.status === 204) {
    return undefined as T
  }

  try {
    return (await response.json()) as T
  } catch {
    throw new ApiError(response.status, 'The API returned an invalid response.')
  }
}

export function getJson<T>(path: string, options: RequestOptions = {}): Promise<T> {
  return request<T>('GET', path, undefined, options)
}

export function sendJson<T>(
  method: 'POST' | 'PATCH' | 'DELETE',
  path: string,
  body?: unknown,
  options: RequestOptions = {},
): Promise<T> {
  return request<T>(method, path, body, options)
}

/** Send a file's raw bytes as the request body (used for evidence uploads). */
export function sendFile<T>(path: string, file: Blob, options: RequestOptions = {}): Promise<T> {
  return request<T>('POST', path, file, options)
}

/** A readable message for any error thrown by the client. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message
  return 'An unexpected error occurred.'
}
