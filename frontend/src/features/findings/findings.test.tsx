import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { INVESTIGATOR, makeDetail, meReply } from '../../test/fixtures'
import { type ApiCall, mockApi, renderRoute } from '../../test/renderWithProviders'
import type { FindingDetail, FindingSummary } from '../../types/analysis'

const CASE = makeDetail()

const SUMMARY: FindingSummary = {
  id: 'f-1',
  finding_reference: 'DF-2026-0001-F001',
  rule_id: 'R1',
  rule_version: '1.0.0',
  definition_id: 'R1.download-precedes-local-copy',
  finding_type: 'temporal_ordering_conflict',
  priority: 'high',
  title: 'Ordering conflict: file_copy (E002) before file_download (E001)',
  status: 'unresolved',
  still_detected: true,
  evidence_ids: ['ev-1', 'ev-2'],
  created_at: '2026-11-27T10:00:00Z',
  updated_at: '2026-11-27T10:00:00Z',
  reviewed_by: null,
  reviewed_at: null,
}

const DETAIL: FindingDetail = {
  ...SUMMARY,
  explanation: 'Constraint R1.download-precedes-local-copy expects file_download to precede file_copy.',
  observed: { classification: 'conflict', gap_seconds: 428 },
  event_ids: ['e-1', 'e-2'],
  hypothesis_id: null,
  limitations: ['E002 line 2: UTC time relies on an investigator-declared offset, not on the record itself.'],
  uncertainty: 'E001 record 3: true time within …',
  possible_explanations: ['Clock offset or a wrong timezone assumption for one of the sources.'],
  resolution_note: null,
  first_detected_run_id: 'run-1',
  last_detected_run_id: 'run-1',
  events: [
    {
      id: 'e-1', evidence_id: 'ev-1', evidence_reference: 'DF-2026-0001-E001', evidence_filename: 'cloud.json',
      source_record_ref: 'record 3', raw_record: '{"event_type": "file_download"}', event_type: 'file_download',
      timestamp_original: '2026-03-14T09:12:40Z', timestamp_utc: '2026-03-14T09:12:40Z', ts_earliest: '2026-03-14T09:12:39Z',
      ts_latest: '2026-03-14T09:12:42Z', timezone_basis: 'explicit_offset', timezone_assumption: null, clock_uncertainty_seconds: 1,
      actor: 'j.doe@example.test', device: null, source_ip: null, target: 'Merger-Plan.pdf', session_id: 'S-1', correlation_id: null,
    },
    {
      id: 'e-2', evidence_id: 'ev-2', evidence_reference: 'DF-2026-0001-E002', evidence_filename: 'endpoint.txt',
      source_record_ref: 'line 2', raw_record: '2026-03-14 10:05:02 file_copy target=Merger-Plan.pdf', event_type: 'file_copy',
      timestamp_original: '2026-03-14 10:05:02', timestamp_utc: '2026-03-14T09:05:02Z', ts_earliest: '2026-03-14T09:04:32Z',
      ts_latest: '2026-03-14T09:05:33Z', timezone_basis: 'declared_offset', timezone_assumption: 'declared UTC+01:00', clock_uncertainty_seconds: 30,
      actor: null, device: 'LAPTOP-17', source_ip: null, target: 'Merger-Plan.pdf', session_id: null, correlation_id: null,
    },
  ],
  evidence: [
    { id: 'ev-1', evidence_reference: 'DF-2026-0001-E001', original_filename: 'cloud.json', sha256: 'a'.repeat(64) },
    { id: 'ev-2', evidence_reference: 'DF-2026-0001-E002', original_filename: 'endpoint.txt', sha256: 'b'.repeat(64) },
  ],
  reviews: [],
  missing_event_ids: [],
  automated_notice: 'Automated finding candidate produced by a deterministic rule. It is not a conclusion and requires investigator review.',
}

function handler(extra?: (call: ApiCall) => { status: number; body?: unknown } | undefined) {
  return (call: ApiCall) => {
    const me = meReply(call, INVESTIGATOR)
    if (me) return me
    const custom = extra?.(call)
    if (custom) return custom
    if (call.path === `/api/investigations/${CASE.id}`) return { status: 200, body: CASE }
    if (call.path === `/api/investigations/${CASE.id}/findings`) return { status: 200, body: { items: [SUMMARY], total: 1 } }
    if (call.path === `/api/investigations/${CASE.id}/analysis/runs`) return { status: 200, body: [] }
    if (call.path === `/api/findings/${DETAIL.id}`) return { status: 200, body: DETAIL }
    return undefined
  }
}

describe('Findings', () => {
  it('labels findings as automated candidates with their review status', async () => {
    mockApi(handler())

    renderRoute(`/investigations/${CASE.id}/findings`)

    const link = await screen.findByRole('link', { name: SUMMARY.title })
    const item = link.closest('li') as HTMLElement
    expect(within(item).getByText('Automated · R1')).toBeVisible()
    expect(within(item).getByText('Unresolved')).toBeVisible()
    expect(within(item).getByText('Review first')).toBeVisible()
    expect(screen.getByText('No analysis has been run yet.')).toBeVisible()
  })

  it('runs the analysis', async () => {
    const { calls } = mockApi(
      handler((call) =>
        call.method === 'POST' && call.path.endsWith('/analysis')
          ? { status: 201, body: { id: 'run-1', sequence_number: 1 } }
          : undefined,
      ),
    )
    renderRoute(`/investigations/${CASE.id}/findings`)

    fireEvent.click(await screen.findByRole('button', { name: 'Run analysis' }))

    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.path.endsWith('/analysis'))).toBe(true))
  })

  it('filters by status and type through the API', async () => {
    const { calls } = mockApi(handler())
    renderRoute(`/investigations/${CASE.id}/findings?status=explained&type=attribute_conflict`)

    await screen.findByRole('link', { name: SUMMARY.title })
    const listCall = calls.find((c) => c.path.endsWith('/findings'))
    expect(listCall?.params.get('status')).toBe('explained')
    expect(listCall?.params.get('finding_type')).toBe('attribute_conflict')
  })

  it('shows explanation, limitations and the compared source records side by side', async () => {
    mockApi(handler())

    renderRoute(`/investigations/${CASE.id}/findings/${DETAIL.id}`)

    expect(await screen.findByText(/Automated candidate — Temporal ordering conflict/)).toBeVisible()
    expect(screen.getByText(DETAIL.explanation)).toBeVisible()
    expect(screen.getByText(DETAIL.limitations[0] as string)).toBeVisible()
    expect(screen.getByText(DETAIL.possible_explanations[0] as string)).toBeVisible()
    const table = screen.getByRole('table')
    expect(within(table).getByText('2026-03-14 10:05:02 file_copy target=Merger-Plan.pdf')).toBeVisible()
    expect(within(table).getByText('Declared offset')).toBeVisible()
    expect(within(table).getByRole('link', { name: 'DF-2026-0001-E002' })).toHaveAttribute(
      'href',
      `/investigations/${CASE.id}/events/e-2`,
    )
  })

  it('requires a resolution note before dismissing', async () => {
    const { calls } = mockApi(
      handler((call) =>
        call.method === 'POST' && call.path.endsWith('/reviews')
          ? { status: 200, body: { ...DETAIL, status: 'dismissed', resolution_note: 'NTP drift confirmed' } }
          : undefined,
      ),
    )
    renderRoute(`/investigations/${CASE.id}/findings/${DETAIL.id}`)

    fireEvent.change(await screen.findByLabelText('New status'), { target: { value: 'dismissed' } })
    expect(screen.getByLabelText('Resolution note (required)')).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Record review' }))
    expect(await screen.findByText('A resolution note is required for this status.')).toBeVisible()
    expect(calls.some((c) => c.path.endsWith('/reviews'))).toBe(false)

    fireEvent.change(screen.getByLabelText('Resolution note (required)'), { target: { value: 'NTP drift confirmed' } })
    fireEvent.click(screen.getByRole('button', { name: 'Record review' }))

    await waitFor(() =>
      expect(calls.find((c) => c.path.endsWith('/reviews'))?.body).toEqual({ status: 'dismissed', note: 'NTP drift confirmed' }),
    )
    expect(await screen.findByText('NTP drift confirmed')).toBeVisible()
  })

  it('does not offer review on a closed case', async () => {
    mockApi(
      handler((call) =>
        call.path === `/api/investigations/${CASE.id}`
          ? { status: 200, body: makeDetail({ status: 'closed', permissions: { ...CASE.permissions, can_edit: false } }) }
          : undefined,
      ),
    )
    renderRoute(`/investigations/${CASE.id}/findings/${DETAIL.id}`)

    expect(await screen.findByText(/cannot be recorded while the investigation is closed/)).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Record review' })).toBeNull()
  })
})
