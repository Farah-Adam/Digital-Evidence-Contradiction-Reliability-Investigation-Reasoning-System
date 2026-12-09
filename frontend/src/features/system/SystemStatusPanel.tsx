import { useQuery } from '@tanstack/react-query'

import { Panel } from '../../components/Panel'
import { StatusBadge, type StatusTone } from '../../components/StatusBadge'
import { fetchLiveness, fetchReadiness } from '../../services/health'

interface Row {
  name: string
  tone: StatusTone
  label: string
  detail?: string
}

export function SystemStatusPanel() {
  const liveness = useQuery({
    queryKey: ['health', 'liveness'],
    queryFn: ({ signal }) => fetchLiveness(signal),
    refetchInterval: 15_000,
  })
  const readiness = useQuery({
    queryKey: ['health', 'readiness'],
    queryFn: ({ signal }) => fetchReadiness(signal),
    refetchInterval: 15_000,
  })

  const apiRow: Row = liveness.isPending
    ? { name: 'API service', tone: 'pending', label: 'Checking' }
    : liveness.isError
      ? { name: 'API service', tone: 'critical', label: 'Unreachable' }
      : {
          name: 'API service',
          tone: 'ok',
          label: 'Online',
          detail: `v${liveness.data.version} · ${liveness.data.environment}`,
        }

  const dbStatus = readiness.data?.checks.database?.status
  const dbRow: Row = readiness.isPending
    ? { name: 'Database', tone: 'pending', label: 'Checking' }
    : readiness.isError
      ? { name: 'Database', tone: 'neutral', label: 'Unknown', detail: 'API not reachable' }
      : dbStatus === 'ok'
        ? { name: 'Database', tone: 'ok', label: 'Connected' }
        : { name: 'Database', tone: 'critical', label: 'Unavailable' }

  const rows = [apiRow, dbRow]

  return (
    <Panel title="Service health" description="Polled every 15 seconds from /api/health.">
      <table className="w-full text-sm">
        <thead className="sr-only">
          <tr>
            <th>Component</th>
            <th>Status</th>
            <th>Detail</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((row) => (
            <tr key={row.name}>
              <td className="py-3 pr-4 font-medium text-ink">{row.name}</td>
              <td className="py-3 pr-4">
                <StatusBadge tone={row.tone} label={row.label} />
              </td>
              <td className="py-3 font-mono text-xs text-ink-muted">{row.detail ?? ''}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  )
}
