import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { INVESTIGATOR, listOf, makeDetail, meReply, STATS } from '../../test/fixtures'
import { type ApiCall, mockApi, renderRoute } from '../../test/renderWithProviders'

const CASES = [
  makeDetail(),
  makeDetail({
    id: 'inv-2',
    case_reference: 'DF-2026-0002',
    title: 'Ransomware on <b>file</b> server',
    investigation_type: 'malware',
    priority: 'critical',
    status: 'in_progress',
  }),
]

function setup(list = listOf(...CASES)) {
  return mockApi((call) => {
    const me = meReply(call, INVESTIGATOR)
    if (me) return me
    if (call.path === '/api/investigations/stats') return { status: 200, body: STATS }
    if (call.path === '/api/investigations') return { status: 200, body: list }
    return undefined
  })
}

const listCalls = (calls: ApiCall[]) => calls.filter((c) => c.path === '/api/investigations')

describe('InvestigationsPage', () => {
  it('lists investigations with reference, labelled status and priority', async () => {
    setup()

    renderRoute('/investigations')

    const table = await screen.findByRole('table')
    expect(within(table).getByText('DF-2026-0001')).toBeVisible()
    expect(within(table).getByRole('link', { name: 'Suspected confidential file download' })).toHaveAttribute(
      'href',
      '/investigations/inv-1',
    )
    expect(within(table).getByText('In progress')).toBeVisible()
    expect(within(table).getByText('Critical priority')).toBeVisible()
    // Titles are rendered as text, never as HTML.
    expect(within(table).getByText('Ransomware on <b>file</b> server')).toBeVisible()
    expect(screen.getByText('Showing 1–2 of 2')).toBeVisible()
  })

  it('shows summary counts', async () => {
    setup()

    renderRoute('/investigations')

    const summary = await screen.findByRole('list', { name: 'Investigation summary' })
    await waitFor(() => expect(within(summary).getByText('3')).toBeVisible())
    expect(within(summary).getByText('Active investigations')).toBeVisible()
  })

  it('sends status, priority and type filters to the API and keeps them in the URL', async () => {
    const { calls } = setup()
    const { router } = renderRoute('/investigations')
    await screen.findByRole('table')

    fireEvent.change(screen.getByLabelText('Status'), { target: { value: 'on_hold' } })
    fireEvent.change(screen.getByLabelText('Priority'), { target: { value: 'critical' } })
    fireEvent.change(screen.getByLabelText('Type'), { target: { value: 'malware' } })

    await waitFor(() => {
      const last = listCalls(calls).at(-1)
      expect(last?.params.get('status')).toBe('on_hold')
      expect(last?.params.get('priority')).toBe('critical')
      expect(last?.params.get('investigation_type')).toBe('malware')
    })
    expect(router.state.location.search).toContain('status=on_hold')
  })

  it('searches on submit', async () => {
    const { calls } = setup()
    renderRoute('/investigations')
    await screen.findByRole('table')

    fireEvent.change(screen.getByLabelText('Search'), { target: { value: '  ransomware ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))

    await waitFor(() => expect(listCalls(calls).at(-1)?.params.get('q')).toBe('ransomware'))
  })

  it('ignores invalid filter values in the URL', async () => {
    const { calls } = setup()

    renderRoute('/investigations?status=deleted&priority=urgent')

    await screen.findByRole('table')
    const first = listCalls(calls)[0]
    expect(first?.params.has('status')).toBe(false)
    expect(first?.params.has('priority')).toBe(false)
  })

  it('shows an empty state with a create link', async () => {
    setup(listOf())

    renderRoute('/investigations')

    expect(await screen.findByText('No investigations yet.')).toBeVisible()
    expect(screen.getByRole('link', { name: 'Create the first investigation' })).toBeVisible()
  })

  it('shows an error when the list cannot be loaded', async () => {
    mockApi((call) => meReply(call, INVESTIGATOR) ?? undefined)

    renderRoute('/investigations')

    expect(await screen.findByText(/The API could not be reached/)).toBeVisible()
  })
})
