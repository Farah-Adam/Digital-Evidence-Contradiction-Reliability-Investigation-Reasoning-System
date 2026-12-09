import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { ErrorNotice } from '../../components/ErrorNotice'
import { DownloadIcon, FileTextIcon } from '../../components/Icons'
import { Panel } from '../../components/Panel'
import { StatusBadge } from '../../components/StatusBadge'
import { buttonPrimary, buttonSecondary } from '../../components/styles'
import { errorMessage } from '../../services/api'
import { generateReport, listReports, reportDownloadUrl, reportViewUrl } from '../../services/casework'
import { formatBytes } from '../evidence/evidenceLabels'
import { useCase } from '../investigations/caseTabs'
import { formatUtc } from '../investigations/labels'

export function ReportsPage() {
  const investigation = useCase()
  const queryClient = useQueryClient()
  const reports = useQuery({ queryKey: ['reports', investigation.id], queryFn: ({ signal }) => listReports(investigation.id, signal) })
  const generate = useMutation({
    mutationFn: () => generateReport(investigation.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['reports', investigation.id] }),
  })

  return (
    <div className="space-y-6">
      <Panel
        title="Investigation reports"
        description="Each report is a versioned snapshot of your investigation."
        actions={
          !investigation.is_archived ? (
            <button type="button" className={buttonPrimary} disabled={generate.isPending} onClick={() => generate.mutate()}>
              {generate.isPending ? 'Generating…' : 'Generate new version'}
            </button>
          ) : undefined
        }
      >
        {generate.isError ? <ErrorNotice title="Report not generated" message={errorMessage(generate.error)} /> : null}
        {reports.isError ? (
          <ErrorNotice title="Could not load reports" message={errorMessage(reports.error)} />
        ) : reports.isPending ? (
          <p className="text-sm text-ink-muted">Loading…</p>
        ) : reports.data.length === 0 ? (
          <div className="py-8 text-center">
            <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-surface-2"><FileTextIcon size={28} className="text-ink-faint" /></div>
            <p className="mt-4 text-sm text-ink-muted">No reports generated yet</p>
            <p className="mt-1 text-xs text-ink-faint">Generate a report to create a shareable summary of this investigation.</p>
          </div>
        ) : (
          <ul className="divide-y divide-line">
            {reports.data.map((r) => (
              <li key={r.id} className="space-y-1 py-3 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-ink">{r.report_reference}</span>
                  <span className="text-ink-muted">version {r.version}</span>
                  {r.contents_summary.audit_chain_valid === true ? (
                    <StatusBadge tone="ok" label="Audit chain verified at generation" />
                  ) : (
                    <StatusBadge tone="critical" label="Audit chain NOT verified" />
                  )}
                </div>
                <p className="text-xs text-ink-faint">
                  {formatUtc(r.generated_at)} by {r.generated_by.display_name} · {formatBytes(r.size_bytes)} · generator v{r.generator_version} ·{' '}
                  {String(r.contents_summary.findings ?? 0)} findings, {String(r.contents_summary.hypotheses ?? 0)} hypotheses
                </p>
                <p className="break-all font-mono text-[11px] text-ink-faint">SHA-256 {r.sha256}</p>
                <div className="flex gap-2">
                  <a href={reportViewUrl(r.id)} target="_blank" rel="noopener noreferrer" className={buttonSecondary}>
                    <FileTextIcon size={14} /> Open report
                  </a>
                  <a href={reportDownloadUrl(r.id)} className={buttonSecondary}>
                    <DownloadIcon size={14} /> Download
                  </a>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  )
}
