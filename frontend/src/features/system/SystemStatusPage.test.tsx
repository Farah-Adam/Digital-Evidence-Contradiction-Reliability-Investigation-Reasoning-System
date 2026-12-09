import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { renderRoute, stubFetch } from '../../test/renderWithProviders'

const LIVE = {
  status: 'ok',
  service: 'DCRIS API',
  version: '0.1.0',
  environment: 'development',
  timestamp: '2026-11-27T10:00:00Z',
}

describe('SystemStatusPage', () => {
  it('shows API online and database connected when both are healthy', async () => {
    stubFetch({
      '/api/health': { status: 200, body: LIVE },
      '/api/health/ready': {
        status: 200,
        body: { status: 'ok', checks: { database: { status: 'ok' } }, timestamp: LIVE.timestamp },
      },
    })

    renderRoute('/system')

    expect(await screen.findByText('Online')).toBeVisible()
    expect(await screen.findByText('Connected')).toBeVisible()
    expect(screen.getByText(/v0\.1\.0/)).toBeVisible()
  })

  it('shows database unavailable when readiness returns 503', async () => {
    stubFetch({
      '/api/health': { status: 200, body: LIVE },
      '/api/health/ready': {
        status: 503,
        body: {
          status: 'degraded',
          checks: { database: { status: 'unavailable' } },
          timestamp: LIVE.timestamp,
        },
      },
    })

    renderRoute('/system')

    expect(await screen.findByText('Unavailable')).toBeVisible()
  })

  it('shows API unreachable when the backend cannot be contacted', async () => {
    stubFetch({})

    renderRoute('/system')

    expect(await screen.findByText('Unreachable')).toBeVisible()
    expect(await screen.findByText('Unknown')).toBeVisible()
  })

  it('labels unimplemented modules as not available', () => {
    stubFetch({})

    renderRoute('/system')

    expect(screen.getByText('Not yet available in this build')).toBeVisible()
    expect(screen.getByRole('link', { name: 'Investigations' })).toHaveAttribute(
      'href',
      '/investigations',
    )
  })

  it('is reachable without signing in and offers a sign-in link', async () => {
    stubFetch({})

    renderRoute('/system')

    expect(await screen.findByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/login')
  })

  it('renders a not-found page for unknown routes', () => {
    stubFetch({})

    renderRoute('/no-such-page')

    expect(screen.getByText('Page not found')).toBeVisible()
  })
})
