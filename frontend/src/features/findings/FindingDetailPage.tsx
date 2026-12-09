import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { Link, useParams } from 'react-router'

import { ErrorNotice } from '../../components/ErrorNotice'
import { Panel } from '../../components/Panel'
import { StatusBadge } from '../../components/StatusBadge'
import { buttonPrimary, inputBase, labelBase } from '../../components/styles'
import { errorMessage } from '../../services/api'
import { fetchFinding, reviewFinding } from '../../services/analysis'
import { FINDING_STATUSES, type FindingDetail, type FindingStatus, STATUSES_REQUIRING_NOTE } from '../../types/analysis'
import { BASIS_META, formatUtcSeconds } from '../evidence/evidenceLabels'
import { useCase } from '../investigations/caseTabs'
import { formatUtc } from '../investigations/labels'
import { FINDING_STATUS_META, FINDING_TYPE_LABELS, PRIORITY_META } from './findingLabels'

function ComparedRecords({ finding, caseId }: { finding: FindingDetail; caseId: string }) {
  const fields = ['event_type', 'timestamp_original', 'timestamp_utc', 'actor', 'device', 'source_ip', 'target', 'session_id', 'correlation_id'] as const
  if (finding.events.length === 0) {
    return <p className="text-sm text-ink-muted">This finding does not reference individual events.</p>
  }
  return (
    <div className="-mx-4 overflow-x-auto">
      <table className="w-full min-w-[40rem] text-xs">
        <thead>
          <tr className="border-b border-line text-left text-ink-faint">
            <th scope="col" className="px-4 py-2 font-medium">Field</th>
            {finding.events.map((e) => (
              <th key={e.id} scope="col" className="px-2 py-2 font-medium">
                <Link to={`/investigations/${caseId}/events/${e.id}`} className="font-mono text-kind-evidence hover:underline">
                  {e.evidence_reference}
                </Link>
                <span className="block font-normal text-ink-faint">{e.source_record_ref}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {fields.map((field) => (
            <tr key={field}>
              <th scope="row" className="px-4 py-1.5 text-left font-normal text-ink-faint">{field.replace(/_/g, ' ')}</th>
              {finding.events.map((e) => (
                <td key={e.id} className="break-all px-2 py-1.5 font-mono text-ink">
                  {field === 'timestamp_utc' ? (e.timestamp_utc ? formatUtcSeconds(e.timestamp_utc) : 'not established') : (e[field] ?? '—')}
                </td>
              ))}
            </tr>
          ))}
          <tr>
            <th scope="row" className="px-4 py-1.5 text-left font-normal text-ink-faint">possible UTC range</th>
            {finding.events.map((e) => (
              <td key={e.id} className="px-2 py-1.5 font-mono text-ink">
                {e.ts_earliest ? `${formatUtcSeconds(e.ts_earliest)} → ${formatUtcSeconds(e.ts_latest)}` : '—'}
              </td>
            ))}
          </tr>
          <tr>
            <th scope="row" className="px-4 py-1.5 text-left font-normal text-ink-faint">time basis</th>
            {finding.events.map((e) => {
              const meta = BASIS_META[e.timezone_basis as keyof typeof BASIS_META]
              return (
                <td key={e.id} className="px-2 py-1.5">
                  {meta ? <StatusBadge tone={meta.tone} label={meta.label} /> : e.timezone_basis}
                  <span className="mt-0.5 block text-ink-faint">
                    clock {e.clock_uncertainty_seconds === null ? 'unknown' : `±${e.clock_uncertainty_seconds}s`}
                  </span>
                </td>
              )
            })}
          </tr>
          <tr>
            <th scope="row" className="px-4 py-1.5 text-left font-normal text-ink-faint">raw source record</th>
            {finding.events.map((e) => (
              <td key={e.id} className="px-2 py-1.5">
                <pre className="max-w-80 overflow-x-auto whitespace-pre-wrap break-all rounded bg-surface-0 p-2 font-mono text-[11px] text-ink">{e.raw_record}</pre>
              </td>
            ))}
          </tr>
        </tbody>
      </table>
    </div>
  )
}

function ReviewPanel({ finding, writable }: { finding: FindingDetail; writable: boolean }) {
  const queryClient = useQueryClient()
  const [status, setStatus] = useState<FindingStatus | ''>('')
  const [note, setNote] = useState('')
  const [clientError, setClientError] = useState<string | null>(null)
  const mutation = useMutation({
    mutationFn: () => reviewFinding(finding.id, status || null, note),
    onSuccess: async (updated) => {
      queryClient.setQueryData(['findings', 'detail', finding.id], updated)
      await queryClient.invalidateQueries({ queryKey: ['findings', 'list'] })
      await queryClient.invalidateQueries({ queryKey: ['investigations', 'summary'] })
      setStatus('')
      setNote('')
    },
  })
  const needsNote = status !== '' && STATUSES_REQUIRING_NOTE.includes(status)

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (status === '' && !note.trim()) return setClientError('Enter a comment or choose a new status.')
    if (needsNote && !note.trim()) return setClientError('A resolution note is required for this status.')
    setClientError(null)
    mutation.mutate()
  }

  return (
    <Panel title="Investigator review" description="Human decisions about this candidate. Every change is kept.">
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="text-ink-muted">Current status:</span>
          <StatusBadge {...FINDING_STATUS_META[finding.status]} />
          {finding.reviewed_by ? (
            <span className="text-xs text-ink-faint">by {finding.reviewed_by.display_name}, {formatUtc(finding.reviewed_at)}</span>
          ) : null}
        </div>
        {finding.resolution_note ? (
          <p className="whitespace-pre-wrap rounded border-l-2 border-kind-conclusion bg-surface-0 px-3 py-2 text-sm text-ink">{finding.resolution_note}</p>
        ) : null}

        {writable ? (
          <form onSubmit={onSubmit} className="space-y-3" aria-label="Review finding">
            {clientError ? <ErrorNotice title="Not saved" message={clientError} /> : null}
            {mutation.isError ? <ErrorNotice title="Not saved" message={errorMessage(mutation.error)} /> : null}
            <div className="space-y-1">
              <label htmlFor="review-status" className={labelBase}>New status</label>
              <select id="review-status" className={inputBase} value={status} onChange={(e) => setStatus(e.target.value as FindingStatus | '')}>
                <option value="">No change (comment only)</option>
                {FINDING_STATUSES.filter((s) => s !== finding.status).map((s) => (
                  <option key={s} value={s}>{FINDING_STATUS_META[s].label}</option>
                ))}
              </select>
            </div>
            <div className="space-y-1">
              <label htmlFor="review-note" className={labelBase}>
                {needsNote ? 'Resolution note (required)' : 'Note / comment'}
              </label>
              <textarea id="review-note" rows={3} maxLength={10000} className={inputBase} value={note} onChange={(e) => setNote(e.target.value)} />
            </div>
            <button type="submit" className={buttonPrimary} disabled={mutation.isPending}>
              {mutation.isPending ? 'Saving…' : 'Record review'}
            </button>
          </form>
        ) : (
          <p className="text-xs text-ink-faint">Reviews cannot be recorded while the investigation is closed or archived.</p>
        )}

        <div>
          <h3 className={labelBase}>History</h3>
          {finding.reviews.length === 0 ? (
            <p className="mt-1 text-sm text-ink-muted">Not reviewed yet.</p>
          ) : (
            <ol className="mt-2 space-y-2">
              {finding.reviews.map((r) => (
                <li key={r.id} className="border-l-2 border-primary/30 pl-4 text-sm">
                  <p className="font-mono text-[11px] text-ink-faint">{formatUtc(r.created_at)} · {r.reviewer.display_name}</p>
                  {r.to_status ? (
                    <p className="text-ink">
                      {FINDING_STATUS_META[r.from_status ?? 'unresolved'].label} → {FINDING_STATUS_META[r.to_status].label}
                    </p>
                  ) : (
                    <p className="text-ink-muted">Comment</p>
                  )}
                  {r.note ? <p className="whitespace-pre-wrap text-ink-muted">{r.note}</p> : null}
                </li>
              ))}
            </ol>
          )}
        </div>
      </div>
    </Panel>
  )
}

export function FindingDetailPage() {
  const investigation = useCase()
  const { findingId = '' } = useParams()
  const finding = useQuery({ queryKey: ['findings', 'detail', findingId], queryFn: ({ signal }) => fetchFinding(findingId, signal) })

  if (finding.isPending) return <p className="text-sm text-ink-muted">Loading finding…</p>
  if (finding.isError) return <ErrorNotice title="Finding unavailable" message={errorMessage(finding.error)} />
  const f = finding.data

  return (
    <div className="space-y-6">
      <div>
        <Link to={`/investigations/${investigation.id}/findings`} className="text-xs text-primary hover:underline">← Findings</Link>
        <div className="mt-1 flex flex-wrap items-center gap-2">
          <span className="font-mono text-sm text-kind-automated">{f.finding_reference}</span>
          <StatusBadge {...PRIORITY_META[f.priority]} />
          {!f.still_detected ? <StatusBadge tone="pending" icon="⌀" label="No longer detected by the latest run" /> : null}
        </div>
        <h2 className="mt-1 break-words text-lg font-semibold text-ink">{f.title}</h2>
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="space-y-6">
          <section className="rounded-xl border border-kind-automated/30 bg-surface-1" aria-labelledby="automated-heading">
            <header className="border-b border-kind-automated/25 bg-kind-automated/5 px-5 py-4">
              <h2 id="automated-heading" className="text-sm font-semibold text-kind-automated">
                <span aria-hidden="true">⚙ </span>Automated candidate — {FINDING_TYPE_LABELS[f.finding_type]}
              </h2>
              <p className="mt-0.5 text-xs text-ink-muted">{f.automated_notice}</p>
            </header>
            <div className="space-y-4 px-5 py-4 text-sm">
              <p className="font-mono text-xs text-ink-faint">Rule {f.rule_id} v{f.rule_version} · {f.definition_id}</p>
              <div>
                <h3 className={labelBase}>Why this candidate exists</h3>
                <p className="mt-1 leading-relaxed text-ink">{f.explanation}</p>
              </div>
              {f.uncertainty ? (
                <div>
                  <h3 className={labelBase}>Uncertainty</h3>
                  <p className="mt-1 break-words text-xs text-ink-muted">{f.uncertainty}</p>
                </div>
              ) : null}
              <div>
                <h3 className={labelBase}>Limitations</h3>
                <ul className="mt-1 list-inside list-disc space-y-0.5 text-xs text-warning">
                  {f.limitations.map((l, i) => <li key={i}>{l}</li>)}
                </ul>
              </div>
              {f.possible_explanations.length ? (
                <div>
                  <h3 className={labelBase}>Possible explanations to consider</h3>
                  <ul className="mt-1 list-inside list-disc space-y-0.5 text-xs text-ink-muted">
                    {f.possible_explanations.map((p, i) => <li key={i}>{p}</li>)}
                  </ul>
                </div>
              ) : null}
            </div>
          </section>

          <Panel title="Compared source records" description="The exact records the rule compared, side by side.">
            <ComparedRecords finding={f} caseId={investigation.id} />
            {f.missing_event_ids.length ? (
              <p className="mt-2 text-xs text-critical">{f.missing_event_ids.length} referenced event(s) no longer exist (evidence re-processed).</p>
            ) : null}
          </Panel>

          <Panel title="Evidence references">
            <ul className="space-y-1 text-sm">
              {f.evidence.map((e) => (
                <li key={e.id}>
                  <Link to={`/investigations/${investigation.id}/evidence/${e.id}`} className="font-mono text-kind-evidence hover:underline">{e.evidence_reference}</Link>{' '}
                  <span className="text-ink-muted">{e.original_filename}</span>
                  <span className="block break-all font-mono text-[11px] text-ink-faint">SHA-256 {e.sha256}</span>
                </li>
              ))}
            </ul>
            <details className="mt-3 text-xs text-ink-muted">
              <summary className="cursor-pointer">Observed values (machine-readable)</summary>
              <pre className="mt-1 max-h-72 overflow-auto font-mono text-[11px]">{JSON.stringify(f.observed, null, 2)}</pre>
            </details>
          </Panel>
        </div>

        <ReviewPanel finding={f} writable={investigation.permissions.can_edit} />
      </div>
    </div>
  )
}
