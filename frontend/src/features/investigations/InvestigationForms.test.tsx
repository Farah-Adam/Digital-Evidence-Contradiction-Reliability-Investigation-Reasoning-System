import { fireEvent, screen, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { INVESTIGATOR, makeDetail, meReply } from '../../test/fixtures'
import { mockApi, renderRoute } from '../../test/renderWithProviders'

describe('NewInvestigationPage', () => {
  it('validates the title before sending anything', async () => {
    const { calls } = mockApi((call) => meReply(call, INVESTIGATOR) ?? undefined)
    renderRoute('/investigations/new')

    fireEvent.change(await screen.findByLabelText(/^Title/), { target: { value: ' ab ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create investigation' }))

    expect(await screen.findByText('Title must be at least 3 characters.')).toBeVisible()
    expect(screen.getByLabelText(/^Title/)).toHaveAttribute('aria-invalid', 'true')
    expect(calls.some((c) => c.method === 'POST')).toBe(false)
  })

  it('creates an investigation without sending owner or status, then opens it', async () => {
    const created = makeDetail({ id: 'new-1', title: 'USB copy of payroll file' })
    const { calls } = mockApi((call) => {
      const me = meReply(call, INVESTIGATOR)
      if (me) return me
      if (call.method === 'POST' && call.path === '/api/investigations') {
        return { status: 201, body: created }
      }
      if (call.path === '/api/investigations/new-1') return { status: 200, body: created }
      if (call.path === '/api/investigations/new-1/audit') return { status: 200, body: [] }
      return undefined
    })
    const { router } = renderRoute('/investigations/new')

    expect(await screen.findByText('Ana Investigator (you)')).toBeVisible()
    fireEvent.change(screen.getByLabelText(/^Title/), { target: { value: '  USB copy of payroll file ' } })
    fireEvent.change(screen.getByLabelText(/^Investigation type/), {
      target: { value: 'insider_threat' },
    })
    fireEvent.click(screen.getByLabelText('Critical'))
    fireEvent.change(screen.getByLabelText('Description / case context'), {
      target: { value: 'Context' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Create investigation' }))

    await waitFor(() => expect(router.state.location.pathname).toBe('/investigations/new-1'))
    const post = calls.find((c) => c.method === 'POST')
    expect(post?.body).toEqual({
      title: 'USB copy of payroll file',
      description: 'Context',
      investigation_type: 'insider_threat',
      priority: 'critical',
    })
  })

  it('shows server-side field errors', async () => {
    mockApi((call) => {
      const me = meReply(call, INVESTIGATOR)
      if (me) return me
      if (call.method === 'POST') {
        return {
          status: 422,
          body: {
            detail: [
              { loc: ['body', 'title'], msg: 'Value error, must not contain control characters' },
            ],
          },
        }
      }
      return undefined
    })
    renderRoute('/investigations/new')

    fireEvent.change(await screen.findByLabelText(/^Title/), { target: { value: 'Valid looking' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create investigation' }))

    expect(await screen.findByText('must not contain control characters')).toBeVisible()
    expect(screen.getByRole('alert')).toHaveTextContent('Some fields are invalid.')
  })
})

describe('EditInvestigationPage', () => {
  it('sends only the fields that changed', async () => {
    const original = makeDetail()
    const { calls } = mockApi((call) => {
      const me = meReply(call, INVESTIGATOR)
      if (me) return me
      if (call.path === '/api/investigations/inv-1' && call.method === 'GET') {
        return { status: 200, body: original }
      }
      if (call.method === 'PATCH') return { status: 200, body: { ...original, priority: 'low' } }
      if (call.path === '/api/investigations/inv-1/audit') return { status: 200, body: [] }
      return undefined
    })
    const { router } = renderRoute('/investigations/inv-1/edit')

    expect(await screen.findByLabelText(/^Title/)).toHaveValue(original.title)
    fireEvent.click(screen.getByLabelText('Low'))
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }))

    await waitFor(() => expect(router.state.location.pathname).toBe('/investigations/inv-1'))
    expect(calls.find((c) => c.method === 'PATCH')?.body).toEqual({ priority: 'low' })
  })

  it('explains why a closed investigation cannot be edited', async () => {
    mockApi((call) => {
      const me = meReply(call, INVESTIGATOR)
      if (me) return me
      if (call.path === '/api/investigations/inv-1') {
        return {
          status: 200,
          body: makeDetail({
            status: 'closed',
            permissions: { ...makeDetail().permissions, can_edit: false, can_archive: true },
          }),
        }
      }
      return undefined
    })

    renderRoute('/investigations/inv-1/edit')

    expect(await screen.findByText(/This investigation is closed/)).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Save changes' })).toBeNull()
  })
})
