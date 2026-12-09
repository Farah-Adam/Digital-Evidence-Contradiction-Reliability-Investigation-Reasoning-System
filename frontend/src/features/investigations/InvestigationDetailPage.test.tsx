import { fireEvent, screen, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { CurrentUser } from '../../types/auth'
import type { AuditEntry, InvestigationDetail } from '../../types/investigation'
import { ADMIN, INVESTIGATOR, listOf, makeDetail, meReply, STATS } from '../../test/fixtures'
import { mockApi, renderRoute } from '../../test/renderWithProviders'

const AUDIT: AuditEntry[] = [
  {
    id: 'a-2',
    occurred_at: '2026-11-27T10:00:00Z',
    action: 'investigation.updated',
    actor: { id: 'u-1', display_name: 'Ana Investigator' },
    details: { changes: { priority: { from: 'medium', to: 'high' } } },
  },
  {
    id: 'a-1',
    occurred_at: '2026-11-27T09:00:00Z',
    action: 'investigation.created',
    actor: { id: 'u-1', display_name: 'Ana Investigator' },
    details: {},
  },
]

function setup(detail: InvestigationDetail, user: CurrentUser = INVESTIGATOR) {
  let current = detail
  return mockApi((call) => {
    const me = meReply(call, user)
    if (me) return me
    if (call.path === `/api/investigations/${detail.id}/audit`) return { status: 200, body: AUDIT }
    if (call.path === `/api/investigations/${detail.id}`) {
      if (call.method === 'PATCH') {
        const status = (call.body as { status: InvestigationDetail['status'] }).status
        current = { ...current, status, allowed_status_transitions: ['on_hold', 'closed'] }
        return { status: 200, body: current }
      }
      if (call.method === 'DELETE') return { status: 204 }
      return { status: 200, body: current }
    }
    if (call.path === '/api/investigations/stats') return { status: 200, body: STATS }
    if (call.path === '/api/investigations') return { status: 200, body: listOf() }
    return undefined
  })
}

describe('InvestigationDetailPage', () => {
  it('shows the case overview and activity history', async () => {
    setup(makeDetail({ description: 'Line one\n<script>alert(1)</script>' }))

    renderRoute('/investigations/inv-1')

    expect(await screen.findByRole('heading', { name: 'Suspected confidential file download' })).toBeVisible()
    expect(screen.getAllByText('DF-2026-0001').length).toBeGreaterThan(0)
    expect(screen.getByText(/<script>alert\(1\)<\/script>/)).toBeVisible()
    expect(document.querySelector('script')).toBeNull()
    expect(screen.getByText('Ana Investigator (you)')).toBeVisible()
    expect(screen.getByText('2026-11-27 09:00 UTC')).toBeVisible()
    expect(await screen.findByText('Priority: Medium → High')).toBeVisible()
    expect(screen.getByText('Created the investigation')).toBeVisible()
    expect(screen.getByRole('link', { name: 'Edit details' })).toHaveAttribute(
      'href',
      '/investigations/inv-1/edit',
    )
  })

  it('offers only the allowed status transitions and applies one', async () => {
    const { calls } = setup(makeDetail())
    renderRoute('/investigations/inv-1')

    expect(await screen.findByRole('button', { name: 'Start work' })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Put on hold' })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Close investigation' })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Reopen' })).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Start work' }))

    await waitFor(() =>
      expect(calls.find((c) => c.method === 'PATCH')?.body).toEqual({ status: 'in_progress' }),
    )
    expect(await screen.findByRole('button', { name: 'Put on hold' })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Start work' })).toBeNull()
  })

  it('shows a rejected transition as an error', async () => {
    mockApi((call) => {
      const me = meReply(call, INVESTIGATOR)
      if (me) return me
      if (call.path === '/api/investigations/inv-1/audit') return { status: 200, body: [] }
      if (call.method === 'PATCH') {
        return {
          status: 409,
          body: { detail: "Cannot change status from 'open' to 'closed'.", code: 'invalid_status_transition' },
        }
      }
      if (call.path === '/api/investigations/inv-1') return { status: 200, body: makeDetail() }
      return undefined
    })
    renderRoute('/investigations/inv-1')

    fireEvent.click(await screen.findByRole('button', { name: 'Close investigation' }))

    expect(await screen.findByRole('alert')).toHaveTextContent("Cannot change status from 'open' to 'closed'.")
  })

  it('tells investigators that only an administrator can delete', async () => {
    setup(
      makeDetail({
        status: 'closed',
        is_archived: true,
        archived_at: '2026-11-27T11:00:00Z',
        allowed_status_transitions: [],
        permissions: {
          can_edit: false,
          can_change_status: false,
          can_archive: false,
          can_restore: true,
          can_delete: false,
        },
      }),
    )

    renderRoute('/investigations/inv-1')

    expect(await screen.findByRole('button', { name: 'Restore from archive' })).toBeVisible()
    expect(screen.getByText('Only an administrator can permanently delete an investigation.')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Delete permanently' })).toBeNull()
    expect(screen.queryByRole('link', { name: 'Edit details' })).toBeNull()
  })

  it('requires the admin to type the case reference before deleting', async () => {
    const archived = makeDetail({
      status: 'closed',
      is_archived: true,
      archived_at: '2026-11-27T11:00:00Z',
      allowed_status_transitions: [],
      permissions: {
        can_edit: false,
        can_change_status: false,
        can_archive: false,
        can_restore: true,
        can_delete: true,
      },
    })
    const { calls } = setup(archived, ADMIN)
    const { router } = renderRoute('/investigations/inv-1')

    const button = await screen.findByRole('button', { name: 'Delete permanently' })
    expect(button).toBeDisabled()
    fireEvent.change(screen.getByLabelText(/to confirm/), { target: { value: 'DF-2026-9999' } })
    expect(button).toBeDisabled()
    fireEvent.change(screen.getByLabelText(/to confirm/), { target: { value: 'DF-2026-0001' } })
    expect(button).toBeEnabled()
    fireEvent.click(button)

    await waitFor(() => expect(router.state.location.pathname).toBe('/investigations'))
    const del = calls.find((c) => c.method === 'DELETE')
    expect(del?.params.get('confirm_reference')).toBe('DF-2026-0001')
  })

  it('shows not found without revealing whether the case exists', async () => {
    mockApi((call) => {
      const me = meReply(call, INVESTIGATOR)
      if (me) return me
      return { status: 404, body: { detail: 'Investigation not found.', code: 'not_found' } }
    })

    renderRoute('/investigations/someone-elses-case')

    expect(await screen.findByText('Investigation not found')).toBeVisible()
    expect(screen.getByText(/or you do not have access to it/)).toBeVisible()
  })
})
