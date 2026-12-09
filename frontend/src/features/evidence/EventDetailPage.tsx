import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { Link, useParams } from 'react-router'

import { ErrorNotice } from '../../components/ErrorNotice'
import { Panel } from '../../components/Panel'
import { StatusBadge } from '../../components/StatusBadge'
import { labelBase } from '../../components/styles'
import { errorMessage } from '../../services/api'
import { fetchEvent } from '../../services/evidence'
import { useCase } from '../investigations/caseTabs'
import { BASIS_META, formatDuration, formatUtcSeconds, intervalWidth, SOURCE_TYPE_LABELS } from './evidenceLabels'

function Row({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[10rem_minmax(0,1fr)] gap-3 py-1.5">
      <dt className="text-xs text-ink-faint">{term}</dt>
      <dd className="break-all text-sm text-ink">{children}</dd>
    </div>
  )
}

const QUALITY_TONE = { known: 'ok', uncertain: 'warning', unknown: 'critical' } as const

export function EventDetailPage() {
  const investigation = useCase()
  const { eventId = '' } = useParams()
  const event = useQuery({
    queryKey: ['events', 'detail', eventId],
    queryFn: ({ signal }) => fetchEvent(eventId, signal),
  })

  if (event.isPending) return <p className="text-sm text-ink-muted">Loading event…</p>
  if (event.isError) return <ErrorNotice title="Event unavailable" message={errorMessage(event.error)} />

  const data = event.data
  const width = intervalWidth(data.ts_earliest, data.ts_latest)
  const evidenceUrl = `/investigations/${investigation.id}/evidence/${data.evidence_id}`
  return (
    <div className="space-y-6">
      <div>
        <Link to={`/investigations/${investigation.id}/events`} className="text-xs text-primary hover:underline">
          ← Events
        </Link>
        <h2 className="mt-1 font-mono text-lg text-ink">{data.event_type ?? '(no event type)'}</h2>
        <p className="text-xs text-ink-faint">Normalized event {data.id}</p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Time" description="Original value and its normalization, side by side.">
          <dl className="divide-y divide-line">
            <Row term="Original timestamp"><code className="font-mono">{data.timestamp_original ?? '—'}</code></Row>
            <Row term="Normalized (UTC)"><code className="font-mono">{data.timestamp_utc ? formatUtcSeconds(data.timestamp_utc) : 'not established'}</code></Row>
            <Row term="Timezone basis">
              <StatusBadge tone={BASIS_META[data.timezone_basis].tone} label={BASIS_META[data.timezone_basis].label} />
              <span className="mt-1 block text-xs text-ink-faint">{BASIS_META[data.timezone_basis].help}</span>
            </Row>
            <Row term="Assumption">{data.timezone_assumption ?? 'None'}</Row>
            <Row term="Possible UTC range">
              {data.ts_earliest ? (
                <span className="font-mono text-xs">
                  {formatUtcSeconds(data.ts_earliest)} → {formatUtcSeconds(data.ts_latest)}
                  <span className="block text-ink-faint">width {formatDuration(width)}</span>
                </span>
              ) : '—'}
            </Row>
            <Row term="Source precision">{formatDuration(data.precision_seconds)}</Row>
            <Row term="Clock accuracy">{data.clock_uncertainty_seconds === null ? 'unknown' : `± ${data.clock_uncertainty_seconds} s`}</Row>
            <Row term="Timestamp quality">
              <StatusBadge tone={QUALITY_TONE[data.timestamp_quality]} label={data.timestamp_quality} />
            </Row>
          </dl>
        </Panel>

        <Panel title="Normalized fields" description="Empty fields were not present in the source record.">
          <dl className="divide-y divide-line">
            <Row term="Actor / account">{data.actor ?? '—'}</Row>
            <Row term="Device">{data.device ?? '—'}</Row>
            <Row term="Source IP">{data.source_ip ?? '—'}</Row>
            <Row term="Target / resource">{data.target ?? '—'}</Row>
            <Row term="Session ID">{data.session_id ?? '—'}</Row>
            <Row term="Correlation ID">{data.correlation_id ?? '—'}</Row>
          </dl>
        </Panel>
      </div>

      <Panel title="Source record" description="Exact text of the record in the original evidence file.">
        <dl className="mb-3 divide-y divide-line">
          <Row term="Evidence">
            <Link to={evidenceUrl} className="font-mono text-kind-evidence hover:underline">{data.evidence_reference}</Link>{' '}
            · {data.evidence_filename} · {SOURCE_TYPE_LABELS[data.evidence_source_type]}
          </Row>
          <Row term="Record reference">{data.source_record_ref}</Row>
          <Row term="Parser">{data.parser_version}</Row>
        </dl>
        <pre className="overflow-auto rounded border border-line bg-surface-0 p-3 font-mono text-xs text-ink">{data.raw_record}</pre>
      </Panel>

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Other source attributes" description="Fields not mapped to the normalized model, preserved as-is.">
          {Object.keys(data.attributes).length === 0 ? (
            <p className="text-sm text-ink-muted">None.</p>
          ) : (
            <pre className="overflow-auto font-mono text-xs text-ink">{JSON.stringify(data.attributes, null, 2)}</pre>
          )}
        </Panel>
        <Panel title="Normalization warnings">
          {data.warnings.length === 0 ? (
            <p className="text-sm text-ink-muted">None.</p>
          ) : (
            <ul className="list-inside list-disc space-y-1 text-sm text-warning">
              {data.warnings.map((warning, index) => <li key={index}>{warning}</li>)}
            </ul>
          )}
          <h3 className={`${labelBase} mt-3`}>Derived at</h3>
          <p className="text-xs text-ink-muted">{formatUtcSeconds(data.created_at)}</p>
        </Panel>
      </div>
    </div>
  )
}
