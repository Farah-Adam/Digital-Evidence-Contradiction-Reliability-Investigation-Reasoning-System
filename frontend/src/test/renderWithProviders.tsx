import { QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { vi } from 'vitest'

import { createQueryClient } from '../app/queryClient'
import { routes } from '../app/routes'

export function renderRoute(path = '/') {
  const queryClient = createQueryClient({ retry: false })
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  const result = render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  return { ...result, router, queryClient }
}

/** Stub global fetch with per-path JSON responses. Unlisted paths reject (network error). */
export function stubFetch(responses: Record<string, { status: number; body: unknown }>) {
  const fetchMock = async (input: RequestInfo | URL) => {
    const url = typeof input === 'string' ? input : input.toString()
    const match = responses[url]
    if (!match) {
      throw new TypeError('Failed to fetch')
    }
    return new Response(JSON.stringify(match.body), {
      status: match.status,
      headers: { 'Content-Type': 'application/json' },
    })
  }
  vi.stubGlobal('fetch', fetchMock)
}

export interface ApiCall {
  method: string
  path: string
  params: URLSearchParams
  body: unknown
}

export type ApiReply = { status: number; body?: unknown } | undefined
export type ApiHandler = (call: ApiCall) => ApiReply

/**
 * Method-aware fetch mock. The handler returns a reply, or `undefined` for a network
 * error. Every call is recorded so tests can assert exactly what was sent.
 */
export function mockApi(handler: ApiHandler): { calls: ApiCall[] } {
  const calls: ApiCall[] = []
  const fetchMock = async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(typeof input === 'string' ? input : input.toString(), 'http://localhost')
    const call: ApiCall = {
      method: (init?.method ?? 'GET').toUpperCase(),
      path: url.pathname,
      params: url.searchParams,
      body: typeof init?.body === 'string' ? JSON.parse(init.body) : undefined,
    }
    calls.push(call)
    const reply = handler(call)
    if (!reply) throw new TypeError('Failed to fetch')
    if (reply.status === 204) return new Response(null, { status: 204 })
    return new Response(JSON.stringify(reply.body ?? {}), {
      status: reply.status,
      headers: { 'Content-Type': 'application/json' },
    })
  }
  vi.stubGlobal('fetch', fetchMock)
  return { calls }
}
