import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, type ReactNode, useState } from 'react'
import { Link, useParams } from 'react-router'

import { ErrorNotice } from '../../components/ErrorNotice'
import { Panel } from '../../components/Panel'
import { StatusBadge } from '../../components/StatusBadge'
import { buttonPrimary, buttonSecondary, inputBase, labelBase } from '../../components/styles'
import { ApiError, errorMessage } from '../../services/api'
import {
  evidenceDownloadUrl,
  fetchEvidence,
  fetchEvidencePreview,
  reprocessEvidence,
  updateEvidence,
  verifyEvidence,
} from '../../services/evidence'
import type { EvidenceDetail, IntegrityCheckResult } from '../../types/evidence'
import { RelationshipsPanel, ReliabilityPanel } from '../findings/EvidenceAnalysisPanels'
import { useCase } from '../investigations/caseTabs'
import { evidenceKey } from '../queryKeys'
import { formatUtc } from '../investigations/labels'
import { formatBytes, INTEGRITY_META, PROCESSING_META, SOURCE_TYPE_LABELS } from './evidenceLabels'

function Field({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-ink-faint">{term}</dt>
      <dd className="break-words text-sm text-ink">{children}</dd>
    </div>
  )
}

function IntegrityPanel({ evidence }: { evidence: EvidenceDetail }) {
  const queryClient = useQueryClient()
  const [result, setResult] = useState<IntegrityCheckResult | null>(null)
  const verify = useMutation({
    mutationFn: () => verifyEvidence(evidence.id),
    onSuccess: async (data) => {
      setResult(data)
      await queryClient.invalidateQueries({ queryKey: evidenceKey(evidence.id) })
      await queryClient.invalidateQueries({ queryKey: ['evidence', 'list'] })
    },
  })

  return (
    <Panel title="Integrity" description="SHA-256 computed at intake; re-verify against the stored original at any time.">
      <div className="space-y-3">
        <StatusBadge {...INTEGRITY_META[evidence.integrity_status]} />
        <dl className="space-y-2">
          <Field term="Intake SHA-256">
            <code className="break-all font-mono text-xs">{evidence.sha256}</code>
          </Field>
          <Field term="Last verified">{formatUtc(evidence.last_verified_at)}</Field>
          <Field term="Storage">{evidence.storage_area}</Field>
        </dl>
        {verify.isError ? <ErrorNotice title="Verification failed" message={errorMessage(verify.error)} /> : null}
        {result ? (
          <p role="status" className={`text-xs ${result.status === 'verified' ? 'text-success' : 'text-critical'}`}>
            {result.status === 'verified'
              ? 'Stored original matches the intake hash.'
              : `Stored original does NOT match the intake hash (computed ${result.computed_sha256 ?? 'n/a'}).`}
          </p>
        ) : null}
        <div className="flex flex-wrap gap-2">
          <button type="button" className={buttonSecondary} disabled={verify.isPending} onClick={() => verify.mutate()}>
            {verify.isPending ? 'Verifying…' : 'Verify integrity now'}
          </button>
          <a href={evidenceDownloadUrl(evidence.id)} className={buttonSecondary} download>
            Download original
          </a>
        </div>
      </div>
    </Panel>
  )
}

function ProcessingPanel({ evidence, writable }: { evidence: EvidenceDetail; writable: boolean }) {
  const queryClient = useQueryClient()
  const reprocess = useMutation({
    mutationFn: () => reprocessEvidence(evidence.id),
    onSuccess: async (updated) => {
      queryClient.setQueryData(evidenceKey(evidence.id), updated)
      await queryClient.invalidateQueries({ queryKey: ['events'] })
    },
  })

  return (
    <Panel title="Processing" description="Parsing produces derived events; the original is never modified.">
      <div className="space-y-3">
        <StatusBadge {...PROCESSING_META[evidence.processing_status]} />
        <dl className="grid gap-3 sm:grid-cols-2">
          <Field term="Parser">
            {evidence.parser_name ? `${evidence.parser_name} v${evidence.parser_version}` : '—'}
          </Field>
          <Field term="Processed">{formatUtc(evidence.processed_at)}</Field>
          <Field term="Events extracted">{evidence.event_count}</Field>
          <Field term="Records rejected">{evidence.rejected_record_count}</Field>
          <Field term="Warnings">{evidence.warning_count}</Field>
        </dl>
        {evidence.parse_error ? <ErrorNotice title="Parser error" message={evidence.parse_error} /> : null}
        {evidence.parse_warnings.length > 0 ? (
          <div>
            <h3 className={labelBase}>File-level parser warnings</h3>
            <ul className="mt-1 max-h-48 list-inside list-disc space-y-0.5 overflow-y-auto text-xs text-warning">
              {evidence.parse_warnings.map((warning, index) => (
                <li key={index} className="break-words">
                  {warning}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
        {reprocess.isError ? <ErrorNotice title="Reprocessing failed" message={errorMessage(reprocess.error)} /> : null}
        <div className="flex flex-wrap gap-2">
          <Link
            to={`/investigations/${evidence.investigation_id}/events?evidence=${evidence.id}`}
            className={buttonPrimary}
          >
            View extracted events
          </Link>
          {writable ? (
            <button type="button" className={buttonSecondary} disabled={reprocess.isPending} onClick={() => reprocess.mutate()}>
              {reprocess.isPending ? 'Reprocessing…' : 'Re-run parser'}
            </button>
          ) : null}
        </div>
      </div>
    </Panel>
  )
}

function MetadataPanel({ evidence, writable }: { evidence: EvidenceDetail; writable: boolean }) {
  const queryClient = useQueryClient()
  const [editing, setEditing] = useState(false)
  const [form, setForm] = useState({
    description: evidence.description,
    provenance_notes: evidence.provenance_notes,
    utc_offset: evidence.declared_utc_offset?.replace(/^UTC/, '') ?? '',
    clock: evidence.clock_uncertainty_seconds?.toString() ?? '',
  })
  const save = useMutation({
    mutationFn: () =>
      updateEvidence(evidence.id, {
        description: form.description.trim(),
        provenance_notes: form.provenance_notes.trim(),
        utc_offset: form.utc_offset.trim() || null,
        clock_uncertainty_seconds: form.clock.trim() === '' ? null : Number(form.clock),
      }),
    onSuccess: async (updated) => {
      queryClient.setQueryData(evidenceKey(evidence.id), updated)
      await queryClient.invalidateQueries({ queryKey: ['events'] })
      setEditing(false)
    },
  })

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    save.mutate()
  }

  if (!editing) {
    return (
      <Panel
        title="Source, provenance and timing"
        actions={
          writable ? (
            <button type="button" className="text-xs text-primary hover:underline" onClick={() => setEditing(true)}>
              Correct metadata
            </button>
          ) : undefined
        }
      >
        <dl className="grid gap-3 sm:grid-cols-2">
          <Field term="Source type">{SOURCE_TYPE_LABELS[evidence.source_type]}</Field>
          <Field term="Original file">
            {evidence.original_filename} ({formatBytes(evidence.size_bytes)})
          </Field>
          <Field term="Uploaded">
            {evidence.uploaded_by.display_name}, {formatUtc(evidence.uploaded_at)}
          </Field>
          <Field term="Client-declared media type">{evidence.declared_media_type ?? '—'}</Field>
          <Field term="Declared UTC offset">{evidence.declared_utc_offset ?? 'None (not established)'}</Field>
          <Field term="Clock accuracy">
            {evidence.clock_uncertainty_seconds === null ? 'Unknown' : `± ${evidence.clock_uncertainty_seconds} s`}
          </Field>
          <div className="sm:col-span-2">
            <Field term="Description">
              <span className="whitespace-pre-wrap">{evidence.description || '—'}</span>
            </Field>
          </div>
          <div className="sm:col-span-2">
            <Field term="Provenance / acquisition">
              <span className="whitespace-pre-wrap">{evidence.provenance_notes || 'Not documented'}</span>
            </Field>
          </div>
        </dl>
      </Panel>
    )
  }

  return (
    <Panel title="Correct metadata" description="Changes are audited. Changing timing metadata re-normalizes the events.">
      <form onSubmit={onSubmit} className="space-y-3">
        {save.isError ? <ErrorNotice title="Not saved" message={errorMessage(save.error)} /> : null}
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="space-y-1">
            <label htmlFor="edit-offset" className={labelBase}>Declared UTC offset</label>
            <input id="edit-offset" className={inputBase} value={form.utc_offset} placeholder="empty = not established" onChange={(e) => setForm({ ...form, utc_offset: e.target.value })} />
          </div>
          <div className="space-y-1">
            <label htmlFor="edit-clock" className={labelBase}>Clock accuracy (± s)</label>
            <input id="edit-clock" type="number" min={0} step="any" className={inputBase} value={form.clock} placeholder="empty = unknown" onChange={(e) => setForm({ ...form, clock: e.target.value })} />
          </div>
        </div>
        <div className="space-y-1">
          <label htmlFor="edit-description" className={labelBase}>Description</label>
          <textarea id="edit-description" rows={2} className={inputBase} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
        </div>
        <div className="space-y-1">
          <label htmlFor="edit-provenance" className={labelBase}>Provenance / acquisition</label>
          <textarea id="edit-provenance" rows={3} className={inputBase} value={form.provenance_notes} onChange={(e) => setForm({ ...form, provenance_notes: e.target.value })} />
        </div>
        <div className="flex gap-2">
          <button type="submit" className={buttonPrimary} disabled={save.isPending}>
            {save.isPending ? 'Saving…' : 'Save corrections'}
          </button>
          <button type="button" className={buttonSecondary} onClick={() => setEditing(false)}>
            Cancel
          </button>
        </div>
      </form>
    </Panel>
  )
}

function PreviewPanel({ evidenceId }: { evidenceId: string }) {
  const [open, setOpen] = useState(false)
  const preview = useQuery({
    queryKey: ['evidence', 'preview', evidenceId],
    queryFn: ({ signal }) => fetchEvidencePreview(evidenceId, signal),
    enabled: open,
  })
  return (
    <Panel
      title="Original content (read-only preview)"
      actions={
        <button type="button" className="text-xs text-primary hover:underline" onClick={() => setOpen((o) => !o)}>
          {open ? 'Hide' : 'Show'}
        </button>
      }
    >
      {!open ? (
        <p className="text-xs text-ink-faint">Shown as plain text; nothing in the file is executed or rendered.</p>
      ) : preview.isError ? (
        <ErrorNotice title="Preview unavailable" message={errorMessage(preview.error)} />
      ) : preview.isPending ? (
        <p className="text-sm text-ink-muted">Loading…</p>
      ) : (
        <>
          <pre className="max-h-96 overflow-auto rounded-lg border border-line bg-surface-0 p-4 font-mono text-xs text-ink">
            {preview.data.text}
          </pre>
          {preview.data.truncated ? (
            <p className="mt-1 text-xs text-ink-faint">Preview truncated; download the original for the full file.</p>
          ) : null}
        </>
      )}
    </Panel>
  )
}

export function EvidenceDetailPage() {
  const investigation = useCase()
  const { evidenceId = '' } = useParams()
  const evidence = useQuery({
    queryKey: evidenceKey(evidenceId),
    queryFn: ({ signal }) => fetchEvidence(evidenceId, signal),
  })

  if (evidence.isPending) return <p className="text-sm text-ink-muted">Loading evidence…</p>
  if (evidence.isError) {
    const missing = evidence.error instanceof ApiError && [404, 422].includes(evidence.error.status)
    return (
      <div className="space-y-3">
        <ErrorNotice
          title={missing ? 'Evidence not found' : 'Could not load evidence'}
          message={missing ? 'It does not exist in this case or you do not have access to it.' : errorMessage(evidence.error)}
        />
        <Link to={`/investigations/${investigation.id}/evidence`} className="text-sm text-primary hover:underline">
          ← Evidence vault
        </Link>
      </div>
    )
  }

  const data = evidence.data
  const writable = investigation.permissions.can_edit
  return (
    <div className="space-y-6">
      <div>
        <Link to={`/investigations/${investigation.id}/evidence`} className="text-xs text-primary hover:underline">
          ← Evidence vault
        </Link>
        <p className="mt-1 font-mono text-sm text-kind-evidence">{data.evidence_reference}</p>
        <h2 className="break-all text-lg font-semibold text-ink">{data.original_filename}</h2>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-6">
          <MetadataPanel key={`${data.id}-${data.processed_at}`} evidence={data} writable={writable} />
          <IntegrityPanel evidence={data} />
        </div>
        <div className="space-y-6">
          <ProcessingPanel evidence={data} writable={writable} />
          <EvidenceExtras evidence={data} />
        </div>
      </div>
      <PreviewPanel evidenceId={data.id} />
    </div>
  )
}

function EvidenceExtras({ evidence }: { evidence: EvidenceDetail }) {
  const investigation = useCase()
  const writable = investigation.permissions.can_edit
  return (
    <>
      <ReliabilityPanel evidence={evidence} writable={writable} />
      <RelationshipsPanel evidence={evidence} writable={writable} />
    </>
  )
}
