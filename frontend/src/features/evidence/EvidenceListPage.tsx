import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'

import { ErrorNotice } from '../../components/ErrorNotice'
import { ChevronDownIcon, ShieldIcon, UploadIcon } from '../../components/Icons'
import { Panel } from '../../components/Panel'
import { StatusBadge } from '../../components/StatusBadge'
import { buttonPrimary, inputBase, labelBase } from '../../components/styles'
import { errorMessage } from '../../services/api'
import { listEvidence, MAX_UPLOAD_BYTES, SUPPORTED_EXTENSIONS, uploadEvidence } from '../../services/evidence'
import { type EvidenceIntake, SOURCE_TYPES, type SourceType } from '../../types/evidence'
import { useCase } from '../investigations/caseTabs'
import { formatBytes, INTEGRITY_META, PROCESSING_META, SOURCE_TYPE_LABELS, validateFile } from './evidenceLabels'

const EMPTY_INTAKE: EvidenceIntake = {
  source_type: 'cloud_audit',
  description: '',
  provenance_notes: '',
  utc_offset: '',
  clock_uncertainty_seconds: '',
}

function UploadPanel({ caseId }: { caseId: string }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const inputRef = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [intake, setIntake] = useState<EvidenceIntake>(EMPTY_INTAKE)
  const [clientError, setClientError] = useState<string | null>(null)
  const [showAdvanced, setShowAdvanced] = useState(false)

  const mutation = useMutation({
    mutationFn: () => uploadEvidence(caseId, file as File, intake),
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: ['investigations'] })
      await queryClient.invalidateQueries({ queryKey: ['evidence'] })
      void navigate(`/investigations/${caseId}/evidence/${created.id}`)
    },
  })

  function set<K extends keyof EvidenceIntake>(key: K, value: EvidenceIntake[K]) {
    setIntake((current) => ({ ...current, [key]: value }))
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    const problem = validateFile(file)
    setClientError(problem)
    if (!problem) mutation.mutate()
  }

  return (
    <Panel
      title="Upload evidence"
      description="Files are hashed (SHA-256) and stored securely."
    >
      <form onSubmit={onSubmit} className="space-y-4" aria-label="Upload evidence">
        {clientError ? <ErrorNotice title="Cannot upload" message={clientError} /> : null}
        {mutation.isError ? <ErrorNotice title="Upload failed" message={errorMessage(mutation.error)} /> : null}

        <div className="grid gap-4 md:grid-cols-2">
          <div className="space-y-1.5">
            <label htmlFor="evidence-file" className={labelBase}>
              File <span className="text-critical">*</span>
            </label>
            <div className="rounded-xl border-2 border-dashed border-line-strong bg-surface-0/50 p-6 text-center transition-colors hover:border-primary/30">
              <UploadIcon size={24} className="mx-auto text-ink-faint" />
              <p className="mt-2 text-xs text-ink-muted">
                CSV, JSON, or TXT (max {formatBytes(MAX_UPLOAD_BYTES)})
              </p>
              <input
                id="evidence-file"
                ref={inputRef}
                type="file"
                accept={SUPPORTED_EXTENSIONS.join(',')}
                onChange={(e) => {
                  setFile(e.target.files?.[0] ?? null)
                  setClientError(null)
                }}
                className="mt-2 block w-full text-sm text-ink-muted file:mr-3 file:rounded-lg file:border-0 file:bg-primary/15 file:px-3 file:py-1.5 file:text-sm file:text-primary"
              />
            </div>
          </div>
          <div className="space-y-4">
            <div className="space-y-1.5">
              <label htmlFor="source-type" className={labelBase}>
                Source type <span className="text-critical">*</span>
              </label>
              <select
                id="source-type"
                value={intake.source_type}
                onChange={(e) => set('source_type', e.target.value as SourceType)}
                className={inputBase}
              >
                {SOURCE_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {SOURCE_TYPE_LABELS[type]}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1.5">
              <label htmlFor="evidence-description" className={labelBase}>
                Description
              </label>
              <textarea
                id="evidence-description"
                rows={2}
                maxLength={5000}
                value={intake.description}
                placeholder="Brief description of this evidence"
                onChange={(e) => set('description', e.target.value)}
                className={inputBase}
              />
            </div>
          </div>
        </div>

        <div>
          <button
            type="button"
            onClick={() => setShowAdvanced(!showAdvanced)}
            className="inline-flex items-center gap-1 text-xs text-ink-muted hover:text-ink"
          >
            <ChevronDownIcon
              size={14}
              className={`transition-transform ${showAdvanced ? 'rotate-180' : ''}`}
            />
            Advanced options
          </button>
          {showAdvanced ? (
            <div className="mt-3 grid gap-4 rounded-lg border border-line bg-surface-0 p-4 md:grid-cols-3">
              <div className="space-y-1.5">
                <label htmlFor="utc-offset" className={labelBase}>
                  UTC offset
                </label>
                <input
                  id="utc-offset"
                  value={intake.utc_offset}
                  maxLength={16}
                  placeholder="e.g. +01:00"
                  onChange={(e) => set('utc_offset', e.target.value)}
                  className={inputBase}
                />
                <p className="text-[11px] text-ink-faint">
                  Applied to timestamps without an offset. Leave empty if unknown.
                </p>
              </div>
              <div className="space-y-1.5">
                <label htmlFor="clock-uncertainty" className={labelBase}>
                  Clock accuracy (± sec)
                </label>
                <input
                  id="clock-uncertainty"
                  type="number"
                  min={0}
                  max={86400}
                  step="any"
                  value={intake.clock_uncertainty_seconds}
                  placeholder="Leave empty if unknown"
                  onChange={(e) => set('clock_uncertainty_seconds', e.target.value)}
                  className={inputBase}
                />
                <p className="text-[11px] text-ink-faint">
                  Max clock error (e.g. NTP: 1). Unknown is not zero.
                </p>
              </div>
              <div className="space-y-1.5">
                <label htmlFor="evidence-provenance" className={labelBase}>
                  Provenance notes
                </label>
                <textarea
                  id="evidence-provenance"
                  rows={2}
                  maxLength={10000}
                  value={intake.provenance_notes}
                  placeholder="Who acquired it, when, how"
                  onChange={(e) => set('provenance_notes', e.target.value)}
                  className={inputBase}
                />
              </div>
            </div>
          ) : null}
        </div>

        <button type="submit" className={buttonPrimary} disabled={mutation.isPending}>
          <UploadIcon size={16} />
          {mutation.isPending ? 'Uploading...' : 'Upload evidence'}
        </button>
      </form>
    </Panel>
  )
}

export function EvidenceListPage() {
  const investigation = useCase()
  const evidence = useQuery({
    queryKey: ['evidence', 'list', investigation.id],
    queryFn: ({ signal }) => listEvidence(investigation.id, signal),
  })
  const writable = investigation.permissions.can_edit

  return (
    <div className="space-y-6">
      <Panel title="Evidence vault" description="Original evidence items for this case.">
        {evidence.isError ? (
          <ErrorNotice title="Could not load evidence" message={errorMessage(evidence.error)} />
        ) : evidence.isPending ? (
          <p className="text-sm text-ink-muted">Loading evidence...</p>
        ) : evidence.data.length === 0 ? (
          <div className="py-8 text-center">
            <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-surface-2"><ShieldIcon size={32} className="text-ink-faint" /></div>
            <p className="mt-4 text-sm text-ink-muted">No evidence uploaded yet</p>
            <p className="mt-1 text-xs text-ink-faint">
              Upload CSV, JSON, or TXT files to start analyzing.
            </p>
          </div>
        ) : (
          <div className="-mx-4 overflow-x-auto">
            <table className="w-full min-w-[44rem] text-sm">
              <thead>
                <tr className="border-b border-line text-left text-xs uppercase tracking-wide text-ink-faint">
                  <th scope="col" className="px-4 py-3 font-semibold">ID</th>
                  <th scope="col" className="px-2 py-3 font-semibold">File</th>
                  <th scope="col" className="px-2 py-3 font-semibold">Integrity</th>
                  <th scope="col" className="px-2 py-3 font-semibold">Processing</th>
                  <th scope="col" className="hidden px-2 py-3 font-semibold md:table-cell">Hash</th>
                  <th scope="col" className="px-4 py-3 text-right font-semibold">Events</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {evidence.data.map((item) => (
                  <tr key={item.id} className="hover:bg-surface-2/60">
                    <td className="whitespace-nowrap px-4 py-3 font-mono text-xs text-kind-evidence">
                      {item.evidence_reference}
                    </td>
                    <td className="px-2 py-3">
                      <Link
                        to={`/investigations/${investigation.id}/evidence/${item.id}`}
                        className="break-all font-medium text-ink hover:text-primary hover:underline"
                      >
                        {item.original_filename}
                      </Link>
                      <span className="block text-xs text-ink-faint">
                        {SOURCE_TYPE_LABELS[item.source_type]} · {formatBytes(item.size_bytes)}
                      </span>
                    </td>
                    <td className="px-2 py-3">
                      <StatusBadge {...INTEGRITY_META[item.integrity_status]} />
                    </td>
                    <td className="px-2 py-3">
                      <StatusBadge {...PROCESSING_META[item.processing_status]} />
                    </td>
                    <td className="hidden px-2 py-3 font-mono text-[11px] text-ink-faint md:table-cell" title={item.sha256}>
                      {item.sha256.slice(0, 16)}...
                    </td>
                    <td className="px-4 py-3 text-right font-mono">{item.event_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      {writable ? (
        <UploadPanel caseId={investigation.id} />
      ) : (
        <p className="text-sm text-ink-muted">
          Evidence cannot be added while the investigation is {investigation.is_archived ? 'archived' : 'closed'}.
        </p>
      )}
    </div>
  )
}
