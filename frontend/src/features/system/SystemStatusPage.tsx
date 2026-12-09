import { Panel } from '../../components/Panel'
import { SystemStatusPanel } from './SystemStatusPanel'

const NOT_YET_AVAILABLE = [
  'PDF export (reports are printable HTML; print to PDF from the browser)',
  'Global audit-trail view (per-case history and audit-chain verification exist)',
]

export function SystemStatusPage() {
  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-ink">System status</h1>
        <p className="mt-1 text-sm text-ink-muted">
          Service health of the API and database. This build covers the full DCRIS MVP: investigations, evidence
          intake and parsing, reasoning rules R1–R4, reliability, hypotheses and reports.
        </p>
      </div>

      <SystemStatusPanel />

      <Panel
        title="Not yet available in this build"
        description="Listed so that missing capability is never mistaken for completed analysis."
      >
        <ul className="list-inside list-disc space-y-1 text-sm text-ink-muted">
          {NOT_YET_AVAILABLE.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </Panel>
    </div>
  )
}
