import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { Link, useSearchParams } from 'react-router'

import { ErrorNotice } from '../../components/ErrorNotice'
import { Panel } from '../../components/Panel'
import { StatusBadge } from '../../components/StatusBadge'
import { buttonSecondary, inputBase, labelBase } from '../../components/styles'
import { errorMessage } from '../../services/api'
import { listEvents, listEvidence } from '../../services/evidence'
import type { EventQuery, TimezoneBasis } from '../../types/evidence'
import { useCase } from '../investigations/caseTabs'
import { BASIS_META, formatDuration, formatUtcSeconds, intervalWidth } from './evidenceLabels'

const PAGE_SIZE = 100

export function EventsPage() {
  const investigation = useCase()
  const [params, setParams] = useSearchParams()
  const query: EventQuery = {
    evidence_id: params.get('evidence') || undefined,
    event_type: params.get('type') || undefined,
    timezone_basis: params.get('basis') || undefined,
    q: params.get('q') || undefined,
    offset: Math.max(0, Number(params.get('offset')) || 0),
    limit: PAGE_SIZE,
  }
  const [search, setSearch] = useState(query.q ?? '')

  const evidence = useQuery({
    queryKey: ['evidence', 'list', investigation.id],
    queryFn: ({ signal }) => listEvidence(investigation.id, signal),
  })
  const events = useQuery({
    queryKey: ['events', 'list', investigation.id, query],
    queryFn: ({ signal }) => listEvents(investigation.id, query, signal),
    placeholderData: keepPreviousData,
  })
  const evidenceRef = new Map(evidence.data?.map((e) => [e.id, e.evidence_reference]) ?? [])

  function update(changes: Record<string, string | undefined>) {
    setParams((current) => {
      const next = new URLSearchParams(current)
      for (const [key, value] of Object.entries(changes)) {
        if (value) next.set(key, value)
        else next.delete(key)
      }
      if (!('offset' in changes)) next.delete('offset')
      return next
    })
  }

  function onSearch(event: FormEvent) {
    event.preventDefault()
    update({ q: search.trim() || undefined })
  }

  const offset = query.offset ?? 0
  const total = events.data?.total ?? 0
  return (
    <Panel
      title="Normalized events"
      description="Derived from the evidence originals. Each row links to its source record. Events without a normalized UTC time are listed last."
    >
      <div className="space-y-4">
        <div className="grid gap-3 md:grid-cols-[minmax(0,2fr)_repeat(3,minmax(0,1fr))]">
          <form role="search" onSubmit={onSearch} className="space-y-1">
            <label htmlFor="event-q" className={labelBase}>Search</label>
            <div className="flex gap-2">
              <input id="event-q" type="search" className={inputBase} value={search} maxLength={200} placeholder="Actor, device, target, IP, session, raw text" onChange={(e) => setSearch(e.target.value)} />
              <button type="submit" className={buttonSecondary}>Search</button>
            </div>
          </form>
          <div className="space-y-1">
            <label htmlFor="event-evidence" className={labelBase}>Evidence</label>
            <select id="event-evidence" className={inputBase} value={query.evidence_id ?? ''} onChange={(e) => update({ evidence: e.target.value || undefined })}>
              <option value="">All evidence</option>
              {evidence.data?.map((e) => (
                <option key={e.id} value={e.id}>{e.evidence_reference} · {e.original_filename}</option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <label htmlFor="event-type" className={labelBase}>Event type</label>
            <input id="event-type" className={inputBase} defaultValue={query.event_type ?? ''} placeholder="e.g. file_download" onBlur={(e) => update({ type: e.target.value.trim() || undefined })} />
          </div>
          <div className="space-y-1">
            <label htmlFor="event-basis" className={labelBase}>Timezone basis</label>
            <select id="event-basis" className={inputBase} value={query.timezone_basis ?? ''} onChange={(e) => update({ basis: e.target.value || undefined })}>
              <option value="">Any</option>
              {(Object.keys(BASIS_META) as TimezoneBasis[]).map((basis) => (
                <option key={basis} value={basis}>{BASIS_META[basis].label}</option>
              ))}
            </select>
          </div>
        </div>

        {events.isError ? (
          <ErrorNotice title="Could not load events" message={errorMessage(events.error)} />
        ) : events.isPending ? (
          <p className="text-sm text-ink-muted">Loading events…</p>
        ) : events.data.items.length === 0 ? (
          <p className="py-6 text-center text-sm text-ink-muted">No events match.</p>
        ) : (
          <div className="-mx-4 overflow-x-auto">
            <table className="w-full min-w-[56rem] text-sm">
              <thead>
                <tr className="border-b border-line text-left text-xs uppercase tracking-wide text-ink-faint">
                  <th scope="col" className="px-4 py-3 font-semibold">Normalized (UTC)</th>
                  <th scope="col" className="px-2 py-3 font-semibold">Original timestamp</th>
                  <th scope="col" className="px-2 py-3 font-semibold">Time basis / uncertainty</th>
                  <th scope="col" className="px-2 py-3 font-semibold">Event</th>
                  <th scope="col" className="px-2 py-3 font-semibold">Actor / device</th>
                  <th scope="col" className="px-2 py-3 font-semibold">Target</th>
                  <th scope="col" className="px-4 py-3 font-semibold">Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {events.data.items.map((event) => {
                  const width = intervalWidth(event.ts_earliest, event.ts_latest)
                  return (
                    <tr key={event.id} className="align-top hover:bg-surface-2/60">
                      <td className="whitespace-nowrap px-4 py-2 font-mono text-xs text-ink">
                        <Link to={`/investigations/${investigation.id}/events/${event.id}`} className="hover:text-primary hover:underline">
                          {event.timestamp_utc ? formatUtcSeconds(event.timestamp_utc) : 'not established'}
                        </Link>
                      </td>
                      <td className="whitespace-nowrap px-2 py-2 font-mono text-xs text-ink-muted">{event.timestamp_original ?? '—'}</td>
                      <td className="px-2 py-2">
                        <StatusBadge tone={BASIS_META[event.timezone_basis].tone} label={BASIS_META[event.timezone_basis].label} />
                        <span className="mt-1 block text-[11px] text-ink-faint">
                          {width === null ? 'no interval' : `window ${formatDuration(width)}`}
                          {event.clock_uncertainty_seconds === null && event.ts_earliest ? ' · clock unknown' : ''}
                        </span>
                      </td>
                      <td className="px-2 py-2 font-mono text-xs text-ink">
                        {event.event_type ?? '—'}
                        {event.warning_count ? (
                          <span className="ml-1 text-warning" title="Normalization warnings">⚠ {event.warning_count}</span>
                        ) : null}
                      </td>
                      <td className="px-2 py-2 text-xs text-ink-muted">
                        <span className="block break-all">{event.actor ?? '—'}</span>
                        <span className="block break-all text-ink-faint">{event.device ?? ''}</span>
                      </td>
                      <td className="max-w-56 break-all px-2 py-2 text-xs text-ink-muted">{event.target ?? '—'}</td>
                      <td className="whitespace-nowrap px-4 py-2 font-mono text-[11px] text-kind-evidence">
                        {evidenceRef.get(event.evidence_id) ?? '…'}
                        <span className="block text-ink-faint">{event.source_record_ref}</span>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}

        {total > 0 ? (
          <nav aria-label="Pagination" className="flex items-center justify-between text-xs text-ink-muted">
            <p>Showing {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total}</p>
            <div className="flex gap-2">
              <button type="button" className={buttonSecondary} disabled={offset === 0} onClick={() => update({ offset: String(Math.max(0, offset - PAGE_SIZE)) })}>Previous</button>
              <button type="button" className={buttonSecondary} disabled={offset + PAGE_SIZE >= total} onClick={() => update({ offset: String(offset + PAGE_SIZE) })}>Next</button>
            </div>
          </nav>
        ) : null}
      </div>
    </Panel>
  )
}
