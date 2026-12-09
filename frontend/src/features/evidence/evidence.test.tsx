import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { INVESTIGATOR, makeDetail, meReply } from '../../test/fixtures'
import { type ApiCall, mockApi, renderRoute } from '../../test/renderWithProviders'
import type { EventDetail, EventSummary, EvidenceDetail } from '../../types/evidence'

const CASE = makeDetail()

const EVIDENCE: EvidenceDetail = {
  id: 'ev-1',
  investigation_id: CASE.id,
  evidence_reference: 'DF-2026-0001-E001',
  original_filename: 'auth_log.csv',
  source_type: 'authentication_log',
  size_bytes: 2048,
  sha256: 'a'.repeat(64),
  integrity_status: 'verified',
  processing_status: 'processed_with_warnings',
  event_count: 2,
  warning_count: 1,
  uploaded_by: { id: INVESTIGATOR.id, display_name: INVESTIGATOR.display_name },
  uploaded_at: '2026-11-27T09:00:00Z',
  file_extension: '.csv',
  declared_media_type: 'text/csv',
  description: 'Okta export',
  provenance_notes: 'Exported by IT on 2026-03-15',
  declared_utc_offset: null,
  clock_uncertainty_seconds: 2,
  last_verified_at: '2026-11-27T09:00:00Z',
  parser_name: 'csv-records',
  parser_version: '1.0.0',
  processed_at: '2026-11-27T09:00:01Z',
  rejected_record_count: 0,
  parse_warnings: ['Row 4 has 3 values but the header has 5 columns.'],
  parse_error: null,
  storage_area: 'original (read-only, outside any web root)',
}

const EVENT: EventSummary = {
  id: 'evt-1',
  evidence_id: 'ev-1',
  record_index: 1,
  source_record_ref: 'row 2 (line 2)',
  event_type: 'login_success',
  timestamp_original: '2026-03-14T09:59:57+01:00',
  timestamp_utc: '2026-03-14T08:59:57Z',
  ts_earliest: '2026-03-14T08:59:55Z',
  ts_latest: '2026-03-14T09:00:00Z',
  timezone_basis: 'explicit_offset',
  precision_seconds: 1,
  clock_uncertainty_seconds: 2,
  actor: 'j.doe@example.test',
  device: null,
  source_ip: '198.51.100.23',
  target: null,
  session_id: 'S-1001',
  correlation_id: null,
  warning_count: 0,
}

const UNKNOWN_TZ_EVENT: EventSummary = {
  ...EVENT,
  id: 'evt-2',
  event_type: 'file_download',
  timestamp_original: '2026-03-14 09:13',
  timestamp_utc: null,
  ts_earliest: '2026-03-13T19:13:00Z',
  ts_latest: '2026-03-14T21:14:00Z',
  timezone_basis: 'unknown',
  clock_uncertainty_seconds: null,
  warning_count: 2,
}

function handler(extra?: (call: ApiCall) => { status: number; body?: unknown } | undefined) {
  return (call: ApiCall) => {
    const me = meReply(call, INVESTIGATOR)
    if (me) return me
    const custom = extra?.(call)
    if (custom) return custom
    if (call.path === `/api/investigations/${CASE.id}`) return { status: 200, body: CASE }
    if (call.path === `/api/investigations/${CASE.id}/evidence` && call.method === 'GET') {
      return { status: 200, body: [EVIDENCE] }
    }
    if (call.path === `/api/evidence/${EVIDENCE.id}`) return { status: 200, body: EVIDENCE }
    if (call.path === `/api/investigations/${CASE.id}/events`) {
      return { status: 200, body: { items: [EVENT, UNKNOWN_TZ_EVENT], total: 2, limit: 100, offset: 0 } }
    }
    return undefined
  }
}

describe('Evidence vault', () => {
  it('lists evidence with integrity and processing status as text', async () => {
    mockApi(handler())

    renderRoute(`/investigations/${CASE.id}/evidence`)

    const table = await screen.findByRole('table')
    expect(within(table).getByText('DF-2026-0001-E001')).toBeVisible()
    expect(within(table).getByText('SHA-256 verified')).toBeVisible()
    expect(within(table).getByText('Processed with warnings')).toBeVisible()
    expect(screen.getByRole('link', { name: 'Evidence' })).toHaveAttribute('aria-current', 'page')
  })

  it('uploads the raw file with intake metadata as query parameters', async () => {
    const { calls } = mockApi(
      handler((call) =>
        call.method === 'POST' && call.path === `/api/investigations/${CASE.id}/evidence`
          ? { status: 201, body: EVIDENCE }
          : undefined,
      ),
    )
    const { router } = renderRoute(`/investigations/${CASE.id}/evidence`)

    const file = new File(['timestamp,event_type\n'], 'auth_log.csv', { type: 'text/csv' })
    fireEvent.change(await screen.findByLabelText(/^File/), { target: { files: [file] } })
    fireEvent.change(screen.getByLabelText(/^Source type/), { target: { value: 'authentication_log' } })
    fireEvent.click(screen.getByRole('button', { name: /Advanced options/ }))
    fireEvent.change(screen.getByLabelText('UTC offset'), { target: { value: '+01:00' } })
    fireEvent.change(screen.getByLabelText(/Clock accuracy/), { target: { value: '2' } })
    fireEvent.click(screen.getByRole('button', { name: 'Upload evidence' }))

    await waitFor(() => expect(router.state.location.pathname).toBe(`/investigations/${CASE.id}/evidence/ev-1`))
    const post = calls.find((c) => c.method === 'POST')
    expect(post?.params.get('filename')).toBe('auth_log.csv')
    expect(post?.params.get('source_type')).toBe('authentication_log')
    expect(post?.params.get('utc_offset')).toBe('+01:00')
    expect(post?.params.get('clock_uncertainty_seconds')).toBe('2')
    expect(post?.params.has('description')).toBe(false)
  })

  it('rejects unsupported files before uploading', async () => {
    const { calls } = mockApi(handler())
    renderRoute(`/investigations/${CASE.id}/evidence`)

    const file = new File(['MZ'], 'tool.exe', { type: 'application/x-msdownload' })
    fireEvent.change(await screen.findByLabelText(/^File/), { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: 'Upload evidence' }))

    expect(await screen.findByText(/Unsupported file type/)).toBeVisible()
    expect(calls.some((c) => c.method === 'POST')).toBe(false)
  })

  it('hides the upload form for closed investigations', async () => {
    mockApi(
      handler((call) =>
        call.path === `/api/investigations/${CASE.id}`
          ? {
              status: 200,
              body: makeDetail({ status: 'closed', permissions: { ...CASE.permissions, can_edit: false } }),
            }
          : undefined,
      ),
    )
    renderRoute(`/investigations/${CASE.id}/evidence`)

    expect(await screen.findByText(/cannot be added while the investigation is closed/)).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Upload evidence' })).toBeNull()
  })
})

describe('Evidence detail', () => {
  it('shows hash, provenance, parser warnings, and verifies integrity on demand', async () => {
    const { calls } = mockApi(
      handler((call) =>
        call.path === `/api/evidence/${EVIDENCE.id}/verify`
          ? {
              status: 200,
              body: {
                evidence_id: EVIDENCE.id,
                status: 'mismatch',
                expected_sha256: EVIDENCE.sha256,
                computed_sha256: 'b'.repeat(64),
                checked_at: '2026-11-27T10:00:00Z',
              },
            }
          : undefined,
      ),
    )
    renderRoute(`/investigations/${CASE.id}/evidence/${EVIDENCE.id}`)

    expect(await screen.findByText(EVIDENCE.sha256)).toBeVisible()
    expect(screen.getByText('Exported by IT on 2026-03-15')).toBeVisible()
    expect(screen.getByText('Row 4 has 3 values but the header has 5 columns.')).toBeVisible()
    expect(screen.getByText('None (not established)')).toBeVisible()
    expect(screen.getByRole('link', { name: 'Download original' })).toHaveAttribute(
      'href',
      `/api/evidence/${EVIDENCE.id}/download`,
    )

    fireEvent.click(screen.getByRole('button', { name: 'Verify integrity now' }))

    expect(await screen.findByText(/does NOT match the intake hash/)).toBeVisible()
    expect(calls.some((c) => c.method === 'POST' && c.path.endsWith('/verify'))).toBe(true)
  })

  it('sends null for timing metadata cleared to unknown', async () => {
    const { calls } = mockApi(
      handler((call) => (call.method === 'PATCH' ? { status: 200, body: EVIDENCE } : undefined)),
    )
    renderRoute(`/investigations/${CASE.id}/evidence/${EVIDENCE.id}`)

    fireEvent.click(await screen.findByRole('button', { name: 'Correct metadata' }))
    fireEvent.change(screen.getByLabelText('Clock accuracy (± s)'), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save corrections' }))

    await waitFor(() => expect(calls.find((c) => c.method === 'PATCH')).toBeDefined())
    expect(calls.find((c) => c.method === 'PATCH')?.body).toMatchObject({
      clock_uncertainty_seconds: null,
      utc_offset: null,
    })
  })
})

describe('Events', () => {
  it('shows original and normalized time side by side and flags unknown timezones', async () => {
    mockApi(handler())

    renderRoute(`/investigations/${CASE.id}/events`)

    const table = await screen.findByRole('table')
    expect(within(table).getByText('2026-03-14 08:59:57 UTC')).toBeVisible()
    expect(within(table).getByText('2026-03-14T09:59:57+01:00')).toBeVisible()
    expect(within(table).getByText('not established')).toBeVisible()
    expect(within(table).getByText('Timezone unknown')).toBeVisible()
    expect(within(table).getByText(/window 26 h · clock unknown/)).toBeVisible()
    await waitFor(() => expect(within(table).getAllByText('DF-2026-0001-E001').length).toBe(2))
  })

  it('passes the evidence filter from the URL', async () => {
    const { calls } = mockApi(handler())

    renderRoute(`/investigations/${CASE.id}/events?evidence=ev-1`)

    await screen.findByRole('table')
    expect(calls.find((c) => c.path.endsWith('/events'))?.params.get('evidence_id')).toBe('ev-1')
  })

  it('event detail links back to the exact source record', async () => {
    const detail: EventDetail = {
      ...UNKNOWN_TZ_EVENT,
      investigation_id: CASE.id,
      raw_record: '2026-03-14 09:13,file_download,Confidential-Merger-Plan.pdf',
      timezone_assumption: 'No offset in the record and none declared.',
      timestamp_quality: 'uncertain',
      attributes: { browser: 'Edge' },
      warnings: ['Timezone unknown; no normalized UTC time was produced.'],
      parser_version: 'csv-records/1.0.0',
      created_at: '2026-11-27T09:00:01Z',
      evidence_reference: 'DF-2026-0001-E001',
      evidence_filename: 'browser.csv',
      evidence_source_type: 'browser_history',
    }
    vi.spyOn(console, 'error').mockImplementation(() => {})
    mockApi(
      handler((call) => (call.path === '/api/events/evt-2' ? { status: 200, body: detail } : undefined)),
    )

    renderRoute(`/investigations/${CASE.id}/events/evt-2`)

    expect(await screen.findByText(detail.raw_record)).toBeVisible()
    expect(screen.getByRole('link', { name: 'DF-2026-0001-E001' })).toHaveAttribute(
      'href',
      `/investigations/${CASE.id}/evidence/ev-1`,
    )
    expect(screen.getByText('No offset in the record and none declared.')).toBeVisible()
    expect(screen.getByText('Timezone unknown; no normalized UTC time was produced.')).toBeVisible()
    expect(screen.getByText(/"browser": "Edge"/)).toBeVisible()
  })
})
