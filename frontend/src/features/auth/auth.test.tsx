import { fireEvent, screen, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { INVESTIGATOR, listOf, meReply, STATS } from '../../test/fixtures'
import { mockApi, renderRoute } from '../../test/renderWithProviders'
import { safeNextPath } from './safeNextPath'

describe('authentication', () => {
  it('redirects unauthenticated users from case pages to sign-in', async () => {
    mockApi((call) => meReply(call, null) ?? undefined)

    const { router } = renderRoute('/investigations/inv-1')

    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeVisible()
    expect(router.state.location.pathname).toBe('/login')
    expect(router.state.location.search).toBe(`?next=${encodeURIComponent('/investigations/inv-1')}`)
  })

  it('signs in and returns to the requested page', async () => {
    let signedIn = false
    const { calls } = mockApi((call) => {
      const me = meReply(call, signedIn ? INVESTIGATOR : null)
      if (me) return me
      if (call.method === 'POST' && call.path === '/api/auth/login') {
        signedIn = true
        return { status: 200, body: INVESTIGATOR }
      }
      if (call.path === '/api/investigations/stats') return { status: 200, body: STATS }
      if (call.path === '/api/investigations') return { status: 200, body: listOf() }
      return undefined
    })

    const { router } = renderRoute('/login?next=%2Finvestigations')
    fireEvent.change(await screen.findByLabelText('Email'), { target: { value: INVESTIGATOR.email } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'pw-long-enough' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByRole('heading', { name: 'Investigations' })).toBeVisible()
    expect(router.state.location.pathname).toBe('/investigations')
    expect(screen.getByText('Ana Investigator')).toBeVisible()
    const login = calls.find((c) => c.path === '/api/auth/login')
    expect(login?.body).toEqual({ email: INVESTIGATOR.email, password: 'pw-long-enough' })
  })

  it('shows the generic error when sign-in fails', async () => {
    mockApi((call) => {
      const me = meReply(call, null)
      if (me) return me
      if (call.path === '/api/auth/login') {
        return { status: 401, body: { detail: 'Invalid email or password.', code: 'invalid_credentials' } }
      }
      return undefined
    })

    renderRoute('/login')
    fireEvent.change(await screen.findByLabelText('Email'), { target: { value: 'x@example.test' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'wrong' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid email or password.')
    expect(screen.getByLabelText('Password')).toHaveValue('')
  })

  it('returns to sign-in when the session expires mid-use', async () => {
    let expired = false
    mockApi((call) => {
      const me = meReply(call, expired ? null : INVESTIGATOR)
      if (me) return me
      if (call.path === '/api/investigations/stats') return { status: 200, body: STATS }
      if (call.path === '/api/investigations') {
        expired = true
        return { status: 401, body: { detail: 'Authentication required.', code: 'not_authenticated' } }
      }
      return undefined
    })

    const { router } = renderRoute('/investigations')

    await waitFor(() => expect(router.state.location.pathname).toBe('/login'))
  })

  it('signs out and clears the session', async () => {
    let signedIn = true
    const { calls } = mockApi((call) => {
      const me = meReply(call, signedIn ? INVESTIGATOR : null)
      if (me) return me
      if (call.path === '/api/auth/logout') {
        signedIn = false
        return { status: 204 }
      }
      if (call.path === '/api/investigations/stats') return { status: 200, body: STATS }
      if (call.path === '/api/investigations') return { status: 200, body: listOf() }
      return undefined
    })

    const { router } = renderRoute('/investigations')
    fireEvent.click(await screen.findByRole('button', { name: 'Sign out' }))

    await waitFor(() => expect(router.state.location.pathname).toBe('/login'))
    expect(calls.some((c) => c.method === 'POST' && c.path === '/api/auth/logout')).toBe(true)
  })
})

describe('safeNextPath', () => {
  it.each([
    [null, '/investigations'],
    ['/investigations/abc', '/investigations/abc'],
    ['https://evil.example', '/investigations'],
    ['//evil.example', '/investigations'],
    ['/\\evil.example', '/investigations'],
    ['javascript:alert(1)', '/investigations'],
  ])('%s -> %s', (input, expected) => {
    expect(safeNextPath(input)).toBe(expected)
  })
})
