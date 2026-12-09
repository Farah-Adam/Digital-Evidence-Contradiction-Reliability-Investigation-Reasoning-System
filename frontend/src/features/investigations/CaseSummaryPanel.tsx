import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'

import { Panel } from '../../components/Panel'
import { getJson } from '../../services/api'
import type { CaseSummary } from '../../types/caseSummary'

export function CaseSummaryPanel({ investigationId }: { investigationId: string }) {
  const summary = useQuery({
    queryKey: ['investigations', 'summary', investigationId],
    queryFn: ({ signal }) =>
      getJson<CaseSummary>(`/investigations/${encodeURIComponent(investigationId)}/summary`, { signal }),
  })
  const base = `/investigations/${investigationId}`
  const data = summary.data

  const tiles: { label: string; value: number | undefined; to: string; alert?: boolean }[] = [
    { label: 'Evidence items', value: data?.evidence_count, to: `${base}/evidence` },
    { label: 'Normalized events', value: data?.event_count, to: `${base}/events` },
    {
      label: 'Integrity problems',
      value: data?.integrity_problems,
      to: `${base}/evidence`,
      alert: Boolean(data?.integrity_problems),
    },
    {
      label: 'Failed processing',
      value: data?.evidence_failed,
      to: `${base}/evidence`,
      alert: Boolean(data?.evidence_failed),
    },
    ...(data?.findings_unresolved !== undefined
      ? [{ label: 'Unresolved findings', value: data.findings_unresolved, to: `${base}/findings` }]
      : []),
    ...(data?.hypothesis_count !== undefined
      ? [{ label: 'Hypotheses', value: data.hypothesis_count, to: `${base}/hypotheses` }]
      : []),
    ...(data?.report_count !== undefined
      ? [{ label: 'Report versions', value: data.report_count, to: `${base}/reports` }]
      : []),
  ]

  return (
    <Panel title="Case contents" description="Counts of what this case actually holds.">
      {summary.isError ? (
        <p className="text-sm text-ink-muted">Summary unavailable.</p>
      ) : (
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {tiles.map((tile) => (
            <li key={tile.label}>
              <Link
                to={tile.to}
                className={`block rounded-xl border px-4 py-3 transition-all hover:shadow-sm ${
                  tile.alert ? 'border-critical/40 bg-critical/5' : 'border-line bg-surface-0/50 hover:bg-surface-2'
                }`}
              >
                <p className={`font-mono text-xl font-bold ${tile.alert ? 'text-critical' : 'text-ink'}`}>
                  {tile.value ?? '–'}
                </p>
                <p className="mt-0.5 text-xs text-ink-muted">{tile.label}</p>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  )
}
