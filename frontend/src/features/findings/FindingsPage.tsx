import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'

import { ErrorNotice } from '../../components/ErrorNotice'
import { BarChartIcon, SearchIcon } from '../../components/Icons'
import { Panel } from '../../components/Panel'
import { StatusBadge } from '../../components/StatusBadge'
import { buttonPrimary, inputBase, labelBase } from '../../components/styles'
import { errorMessage } from '../../services/api'
import { fetchRules, listFindings, listRuns, runAnalysis } from '../../services/analysis'
import { FINDING_STATUSES, FINDING_TYPES } from '../../types/analysis'
import { useCase } from '../investigations/caseTabs'
import { formatUtc } from '../investigations/labels'
import { FINDING_STATUS_META, FINDING_TYPE_LABELS, PRIORITY_META } from './findingLabels'

function RunPanel({ caseId, writable }: { caseId: string; writable: boolean }) {
  const queryClient = useQueryClient()
  const runs = useQuery({ queryKey: ['analysis', 'runs', caseId], queryFn: ({ signal }) => listRuns(caseId, signal) })
  const run = useMutation({
    mutationFn: () => runAnalysis(caseId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['analysis'] })
      await queryClient.invalidateQueries({ queryKey: ['findings'] })
      await queryClient.invalidateQueries({ queryKey: ['investigations', 'summary', caseId] })
    },
  })
  const last = runs.data?.[0]

  return (
    <Panel
      title="Automated analysis"
      description="Runs rules over events and produces candidates for your review."
      actions={
        writable ? (
          <button type="button" className={buttonPrimary} disabled={run.isPending} onClick={() => run.mutate()}>
            {run.isPending ? 'Running…' : 'Run analysis'}
          </button>
        ) : undefined
      }
    >
      {run.isError ? <ErrorNotice title="Analysis failed" message={errorMessage(run.error)} /> : null}
      {!last ? (
        <div className="py-6 text-center">
          <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-surface-2"><SearchIcon size={28} className="text-ink-faint" /></div>
          <p className="mt-4 text-sm text-ink-muted">No analysis has been run yet.</p>
          <p className="mt-1 text-xs text-ink-faint">Upload evidence first, then run analysis to find contradictions.</p>
        </div>
      ) : (
        <div className="space-y-2 text-sm">
          <p className="text-ink">
            Run #{last.sequence_number} by {last.started_by.display_name}, {formatUtc(last.completed_at)} ·{' '}
            {last.event_count} events · rules{' '}
            <span className="font-mono text-xs">
              {Object.entries(last.rule_versions).map(([id, v]) => `${id} v${v}`).join(', ')}
            </span>
          </p>
          <p className="text-xs text-ink-muted">
            {last.summary.new_findings ?? 0} new · {last.summary.refreshed_findings ?? 0} re-detected ·{' '}
            {last.summary.no_longer_detected ?? 0} no longer detected
          </p>
          {last.summary.r1_pair_classification && Object.keys(last.summary.r1_pair_classification).length > 0 ? (
            <details className="text-xs text-ink-muted">
              <summary className="cursor-pointer">R1 pair classification (all constrained pairs)</summary>
              <ul className="mt-1 space-y-0.5 font-mono">
                {Object.entries(last.summary.r1_pair_classification).map(([constraint, counts]) => (
                  <li key={constraint}>
                    {constraint}: {Object.entries(counts).map(([k, v]) => `${k} ${v}`).join(', ')}
                  </li>
                ))}
              </ul>
            </details>
          ) : null}
        </div>
      )}
    </Panel>
  )
}

function RulesPanel() {
  const [open, setOpen] = useState(false)
  const rules = useQuery({ queryKey: ['analysis', 'rules'], queryFn: ({ signal }) => fetchRules(signal), enabled: open })
  return (
    <Panel
      title="Rule definitions"
      actions={
        <button type="button" className="text-xs text-primary hover:underline" onClick={() => setOpen((o) => !o)}>
          {open ? 'Hide' : 'Show how the rules work'}
        </button>
      }
    >
      {!open ? (
        <p className="text-xs text-ink-faint">Every rule has an ID, version, conditions and documented limitations.</p>
      ) : rules.isPending ? (
        <p className="text-sm text-ink-muted">Loading…</p>
      ) : rules.isError ? (
        <ErrorNotice title="Rules unavailable" message={errorMessage(rules.error)} />
      ) : (
        <div className="space-y-4">
          {rules.data.map((rule) => (
            <section key={rule.id} className="space-y-1 text-sm">
              <h3 className="font-medium text-ink">
                {rule.id} · {rule.name} <span className="font-mono text-xs text-ink-faint">v{rule.version}</span>
              </h3>
              <p className="text-ink-muted">{rule.description}</p>
              <p className="text-xs text-ink-muted"><span className="text-ink-faint">Method:</span> {rule.comparison_method}</p>
              <ul className="list-inside list-disc text-xs text-ink-muted">
                {rule.definitions.map((d) => (
                  <li key={d.id}><span className="font-mono">{d.id}</span>: {d.title}</li>
                ))}
              </ul>
              <p className="text-xs text-warning">Limitations: {rule.limitations.join(' ')}</p>
            </section>
          ))}
        </div>
      )}
    </Panel>
  )
}

export function FindingsPage() {
  const investigation = useCase()
  const [params, setParams] = useSearchParams()
  const query = {
    status: params.get('status') || undefined,
    finding_type: params.get('type') || undefined,
    include_retired: params.get('retired') === '1',
  }
  const findings = useQuery({
    queryKey: ['findings', 'list', investigation.id, query],
    queryFn: ({ signal }) => listFindings(investigation.id, query, signal),
  })

  function update(key: string, value: string | undefined) {
    setParams((current) => {
      const next = new URLSearchParams(current)
      if (value) next.set(key, value)
      else next.delete(key)
      return next
    })
  }

  return (
    <div className="space-y-6">
      <RunPanel caseId={investigation.id} writable={investigation.permissions.can_edit} />

      <Panel title="Finding candidates" description="Automated candidates and their investigator review status.">
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="space-y-1">
              <label htmlFor="finding-status" className={labelBase}>Review status</label>
              <select id="finding-status" className={inputBase} value={query.status ?? ''} onChange={(e) => update('status', e.target.value || undefined)}>
                <option value="">Any status</option>
                {FINDING_STATUSES.map((s) => <option key={s} value={s}>{FINDING_STATUS_META[s].label}</option>)}
              </select>
            </div>
            <div className="space-y-1">
              <label htmlFor="finding-type" className={labelBase}>Finding type</label>
              <select id="finding-type" className={inputBase} value={query.finding_type ?? ''} onChange={(e) => update('type', e.target.value || undefined)}>
                <option value="">Any type</option>
                {FINDING_TYPES.map((t) => <option key={t} value={t}>{FINDING_TYPE_LABELS[t]}</option>)}
              </select>
            </div>
            <label className="flex items-end gap-2 pb-1.5 text-sm text-ink-muted">
              <input type="checkbox" checked={query.include_retired} onChange={(e) => update('retired', e.target.checked ? '1' : undefined)} className="accent-primary" />
              Include findings no longer detected
            </label>
          </div>

          {findings.isError ? (
            <ErrorNotice title="Could not load findings" message={errorMessage(findings.error)} />
          ) : findings.isPending ? (
            <p className="text-sm text-ink-muted">Loading findings…</p>
          ) : findings.data.items.length === 0 ? (
            <div className="py-8 text-center">
              <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-surface-2"><BarChartIcon size={28} className="text-ink-faint" /></div>
              <p className="mt-4 text-sm text-ink-muted">No findings match your filters.</p>
            </div>
          ) : (
            <ul className="divide-y divide-line">
              {findings.data.items.map((f) => (
                <li key={f.id} className="py-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs text-kind-automated">{f.finding_reference}</span>
                    <span className="rounded border border-kind-automated/40 px-1.5 py-px text-[10px] uppercase tracking-wide text-kind-automated">
                      Automated · {f.rule_id}
                    </span>
                    <StatusBadge {...PRIORITY_META[f.priority]} />
                    <StatusBadge {...FINDING_STATUS_META[f.status]} />
                    {!f.still_detected ? <StatusBadge tone="pending" icon="⌀" label="No longer detected" /> : null}
                  </div>
                  <Link to={`/investigations/${investigation.id}/findings/${f.id}`} className="mt-1 block break-words font-medium text-ink hover:text-primary hover:underline">
                    {f.title}
                  </Link>
                  <p className="text-xs text-ink-faint">{FINDING_TYPE_LABELS[f.finding_type]} · {f.definition_id}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </Panel>

      <RulesPanel />
    </div>
  )
}
