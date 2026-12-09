import { fireEvent, screen, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { INVESTIGATOR, makeDetail, meReply } from '../../test/fixtures'
import { type ApiCall, mockApi, renderRoute } from '../../test/renderWithProviders'
import type { HypothesisDetail, HypothesisListItem, Note, Report } from '../../types/casework'

const CASE = makeDetail()
const USER = { id: INVESTIGATOR.id, display_name: INVESTIGATOR.display_name }

const LIST: HypothesisListItem[] = [
  {
    id: 'h-1', hypothesis_reference: 'DF-2026-0001-H01', title: 'The account downloaded the file',
    status: 'under_evaluation', updated_at: '2026-11-27T10:00:00Z', updated_by: USER,
    support_status: 'multiple_independent_sources', supporting_links: 3, contradicting_links: 0,
  },
  {
    id: 'h-3', hypothesis_reference: 'DF-2026-0001-H03', title: 'The file was emailed externally',
    status: 'open', updated_at: '2026-11-27T10:00:00Z', updated_by: USER,
    support_status: 'needs_evidence', supporting_links: 0, contradicting_links: 0,
  },
]

const DETAIL: HypothesisDetail = {
  id: 'h-1', hypothesis_reference: 'DF-2026-0001-H01', title: 'The account downloaded the file', status: 'under_evaluation',
  updated_at: '2026-11-27T10:00:00Z', updated_by: USER, description: 'Cloud and proxy record a download.',
  alternative_explanations: 'Another person used the session.', assessment: '', created_by: USER, created_at: '2026-11-27T09:00:00Z',
  links: [
    { id: 'l-1', role: 'supporting', target_type: 'event', target_id: 'e-1', target_label: 'DF-2026-0001-E001 record 3', target_detail: 'file_download at 2026-03-14T09:12:40Z', evidence_ids: ['ev-1'], rationale: 'Cloud audit download', created_by: USER, created_at: '2026-11-27T09:10:00Z' },
    { id: 'l-2', role: 'limiting', target_type: 'event', target_id: 'e-2', target_label: 'DF-2026-0001-E003 line 4', target_detail: 'file_copy', evidence_ids: ['ev-3'], rationale: 'Copy recorded before download', created_by: USER, created_at: '2026-11-27T09:11:00Z' },
  ],
  support: {
    status: 'dependent_sources_only', supporting_links: 2, contradicting_links: 0, limiting_links: 1, contextual_links: 0,
    supporting_evidence_items: 2, independent_supporting_sources: 1,
    dependency_warnings: ['Supporting evidence items are linked as dependent; they count as one source.'],
    explanation: '2 supporting items are linked, but they are mutually dependent.',
  },
  revisions: [],
  notice: 'Hypotheses, links and assessments are investigator-authored. DCRIS does not decide whether a hypothesis is true.',
}

function handler(extra?: (call: ApiCall) => { status: number; body?: unknown } | undefined) {
  return (call: ApiCall) => {
    const me = meReply(call, INVESTIGATOR)
    if (me) return me
    const custom = extra?.(call)
    if (custom) return custom
    if (call.path === `/api/investigations/${CASE.id}`) return { status: 200, body: CASE }
    if (call.path === `/api/investigations/${CASE.id}/hypotheses` && call.method === 'GET') return { status: 200, body: LIST }
    if (call.path === '/api/hypotheses/h-1') return { status: 200, body: DETAIL }
    if (call.path === `/api/investigations/${CASE.id}/evidence`) return { status: 200, body: [] }
    if (call.path === `/api/investigations/${CASE.id}/events`) {
      return { status: 200, body: { items: [{ id: 'e-9', evidence_id: 'ev-1', source_record_ref: 'record 5', event_type: 'logout', timestamp_original: 'x' }], total: 1, limit: 500, offset: 0 } }
    }
    return undefined
  }
}

describe('Hypotheses', () => {
  it('lists hypotheses with investigator status and support structure, never a verdict', async () => {
    mockApi(handler())

    renderRoute(`/investigations/${CASE.id}/hypotheses`)

    expect(await screen.findByText('The account downloaded the file')).toBeVisible()
    expect(screen.getByText('Independent sources')).toBeVisible()
    expect(screen.getByText('Needs evidence')).toBeVisible()
    expect(screen.getByText(/never decides whether a hypothesis is true/)).toBeVisible()
  })

  it('creates a hypothesis', async () => {
    const { calls } = mockApi(
      handler((call) => (call.method === 'POST' && call.path.endsWith('/hypotheses') ? { status: 201, body: DETAIL } : undefined)),
    )
    const { router } = renderRoute(`/investigations/${CASE.id}/hypotheses`)

    fireEvent.change(await screen.findByLabelText(/^Hypothesis/), { target: { value: 'New idea to test' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create hypothesis' }))

    await waitFor(() => expect(router.state.location.pathname).toBe(`/investigations/${CASE.id}/hypotheses/h-1`))
    expect(calls.find((c) => c.method === 'POST')?.body).toMatchObject({ title: 'New idea to test' })
  })

  it('shows links by role, dependency warnings and the support explanation', async () => {
    mockApi(handler())

    renderRoute(`/investigations/${CASE.id}/hypotheses/h-1`)

    expect(await screen.findByText('Cloud audit download')).toBeVisible()
    expect(screen.getByText('Copy recorded before download')).toBeVisible()
    expect(screen.getByText('Dependent sources only')).toBeVisible()
    expect(screen.getByText(/Supporting evidence items are linked as dependent/)).toBeVisible()
    expect(screen.getByRole('link', { name: 'DF-2026-0001-E001 record 3' })).toHaveAttribute('href', `/investigations/${CASE.id}/events/e-1`)
  })

  it('adds a link with a required rationale', async () => {
    const { calls } = mockApi(
      handler((call) => (call.method === 'POST' && call.path.endsWith('/links') ? { status: 201, body: DETAIL } : undefined)),
    )
    renderRoute(`/investigations/${CASE.id}/hypotheses/h-1`)

    fireEvent.change(await screen.findByLabelText('Role'), { target: { value: 'contradicting' } })
    await screen.findByRole('option', { name: /record 5/ })
    fireEvent.change(screen.getByLabelText('Item'), { target: { value: 'e-9' } })
    const button = screen.getByRole('button', { name: 'Add link' })
    expect(button).toBeDisabled()
    fireEvent.change(screen.getByLabelText('Rationale (required)'), { target: { value: 'Logout precedes activity' } })
    fireEvent.click(button)

    await waitFor(() =>
      expect(calls.find((c) => c.path.endsWith('/links'))?.body).toEqual({
        role: 'contradicting', target_type: 'event', target_id: 'e-9', rationale: 'Logout precedes activity',
      }),
    )
  })
})

describe('Notes', () => {
  it('adds notes and distinguishes investigator conclusions', async () => {
    const notes: Note[] = [{ id: 'n-1', kind: 'conclusion', body: 'Insufficient to attribute.', hypothesis_id: null, author: USER, created_at: '2026-11-27T11:00:00Z' }]
    const { calls } = mockApi(
      handler((call) => {
        if (call.path !== `/api/investigations/${CASE.id}/notes`) return undefined
        return call.method === 'POST' ? { status: 201, body: notes[0] } : { status: 200, body: notes }
      }),
    )
    renderRoute(`/investigations/${CASE.id}/notes`)

    expect(await screen.findByText('Insufficient to attribute.')).toBeVisible()
    expect(screen.getAllByText('Investigator conclusion').length).toBeGreaterThan(0)
    fireEvent.change(screen.getByLabelText('Kind'), { target: { value: 'question' } })
    fireEvent.change(screen.getByLabelText('Note'), { target: { value: 'Who else used the laptop?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add note' }))

    await waitFor(() => expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ kind: 'question', body: 'Who else used the laptop?' }))
  })
})

describe('Reports', () => {
  it('generates versions and links to the sandboxed view and download', async () => {
    const report: Report = {
      id: 'r-1', version: 1, report_reference: 'DF-2026-0001-R01', generator_version: '1.0.0', sha256: 'c'.repeat(64), size_bytes: 20480,
      contents_summary: { findings: 9, hypotheses: 3, audit_chain_valid: true }, generated_by: USER, generated_at: '2026-11-27T12:00:00Z',
    }
    const { calls } = mockApi(
      handler((call) => {
        if (call.path !== `/api/investigations/${CASE.id}/reports`) return undefined
        return call.method === 'POST' ? { status: 201, body: report } : { status: 200, body: [report] }
      }),
    )
    renderRoute(`/investigations/${CASE.id}/reports`)

    expect(await screen.findByText('DF-2026-0001-R01')).toBeVisible()
    expect(screen.getByText(`SHA-256 ${'c'.repeat(64)}`)).toBeVisible()
    expect(screen.getByText('Audit chain verified at generation')).toBeVisible()
    const open = screen.getByRole('link', { name: 'Open report' })
    expect(open).toHaveAttribute('href', '/api/reports/r-1/html')
    expect(open).toHaveAttribute('rel', 'noopener noreferrer')
    expect(screen.getByRole('link', { name: 'Download' })).toHaveAttribute('href', '/api/reports/r-1/html?download=true')

    fireEvent.click(screen.getByRole('button', { name: 'Generate new version' }))
    await waitFor(() => expect(calls.some((c) => c.method === 'POST')).toBe(true))
  })
})
