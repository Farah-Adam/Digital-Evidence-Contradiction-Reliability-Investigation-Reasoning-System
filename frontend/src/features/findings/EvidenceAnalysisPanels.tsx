import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'

import { ErrorNotice } from '../../components/ErrorNotice'
import { Panel } from '../../components/Panel'
import { StatusBadge } from '../../components/StatusBadge'
import { buttonPrimary, buttonSecondary, inputBase, labelBase } from '../../components/styles'
import { errorMessage } from '../../services/api'
import {
  type AssessmentInput,
  createAssessment,
  createRelationship,
  deleteRelationship,
  fetchReliability,
  fetchReliabilitySuggestion,
  listRelationships,
} from '../../services/analysis'
import { listEvidence } from '../../services/evidence'
import {
  RELATIONSHIP_TYPES,
  RELIABILITY_DIMENSIONS,
  type ReliabilityDimension,
  type RelationshipType,
} from '../../types/analysis'
import type { EvidenceDetail } from '../../types/evidence'
import { formatUtc } from '../investigations/labels'
import { DIMENSION_LABELS, LEVEL_TONE, levelLabel, RELATIONSHIP_LABELS } from './findingLabels'

const DIMENSIONS = Object.keys(RELIABILITY_DIMENSIONS) as ReliabilityDimension[]

export function RelationshipsPanel({ evidence, writable }: { evidence: EvidenceDetail; writable: boolean }) {
  const queryClient = useQueryClient()
  const caseId = evidence.investigation_id
  const links = useQuery({
    queryKey: ['relationships', caseId, evidence.id],
    queryFn: ({ signal }) => listRelationships(caseId, evidence.id, signal),
  })
  const others = useQuery({
    queryKey: ['evidence', 'list', caseId],
    queryFn: ({ signal }) => listEvidence(caseId, signal),
    enabled: writable,
  })
  const [related, setRelated] = useState('')
  const [kind, setKind] = useState<RelationshipType>('derived_from')
  const [rationale, setRationale] = useState('')
  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['relationships', caseId] })
  const create = useMutation({
    mutationFn: () => createRelationship(caseId, { source_evidence_id: evidence.id, related_evidence_id: related, relationship_type: kind, rationale }),
    onSuccess: async () => {
      setRelated('')
      setRationale('')
      await invalidate()
    },
  })
  const remove = useMutation({ mutationFn: deleteRelationship, onSuccess: invalidate })

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (related && rationale.trim().length >= 3) create.mutate()
  }

  return (
    <Panel
      title="Evidence dependencies"
      description="Declare when items are duplicates, derived copies, or share a source, so their agreement is not mistaken for independent corroboration."
    >
      <div className="space-y-3">
        {links.isError ? <ErrorNotice title="Links unavailable" message={errorMessage(links.error)} /> : null}
        {links.data?.length === 0 ? <p className="text-sm text-ink-muted">No dependencies recorded.</p> : null}
        <ul className="space-y-2">
          {links.data?.map((link) => (
            <li key={link.id} className="rounded border border-warning/40 bg-warning/5 px-3 py-2 text-sm">
              <p className="text-ink">
                <span className="font-mono">{link.source_reference}</span> {RELATIONSHIP_LABELS[link.relationship_type]}{' '}
                <span className="font-mono">{link.related_reference}</span>
              </p>
              <p className="text-xs text-ink-muted">“{link.rationale}” — {link.created_by.display_name}, {formatUtc(link.created_at)}</p>
              {writable ? (
                <button type="button" className="mt-1 text-xs text-critical hover:underline" onClick={() => remove.mutate(link.id)}>
                  Remove link
                </button>
              ) : null}
            </li>
          ))}
        </ul>
        {writable ? (
          <form onSubmit={onSubmit} className="space-y-2 border-t border-line pt-3" aria-label="Add dependency">
            {create.isError ? <ErrorNotice title="Not linked" message={errorMessage(create.error)} /> : null}
            <div className="grid gap-2 sm:grid-cols-2">
              <div className="space-y-1">
                <label htmlFor="rel-type" className={labelBase}>This item…</label>
                <select id="rel-type" className={inputBase} value={kind} onChange={(e) => setKind(e.target.value as RelationshipType)}>
                  {RELATIONSHIP_TYPES.map((t) => <option key={t} value={t}>{RELATIONSHIP_LABELS[t]}</option>)}
                </select>
              </div>
              <div className="space-y-1">
                <label htmlFor="rel-target" className={labelBase}>Evidence item</label>
                <select id="rel-target" className={inputBase} value={related} onChange={(e) => setRelated(e.target.value)}>
                  <option value="">Select…</option>
                  {others.data?.filter((o) => o.id !== evidence.id).map((o) => (
                    <option key={o.id} value={o.id}>{o.evidence_reference} · {o.original_filename}</option>
                  ))}
                </select>
              </div>
            </div>
            <div className="space-y-1">
              <label htmlFor="rel-rationale" className={labelBase}>Rationale (required)</label>
              <input id="rel-rationale" className={inputBase} maxLength={2000} value={rationale} onChange={(e) => setRationale(e.target.value)} placeholder="How do you know they are dependent?" />
            </div>
            <button type="submit" className={buttonSecondary} disabled={!related || rationale.trim().length < 3 || create.isPending}>
              Record dependency
            </button>
          </form>
        ) : null}
      </div>
    </Panel>
  )
}

function emptyForm(): AssessmentInput {
  const values = Object.fromEntries(DIMENSIONS.map((d) => [d, 'unknown'])) as Record<ReliabilityDimension, string>
  const reasons = Object.fromEntries(DIMENSIONS.map((d) => [d, ''])) as Record<ReliabilityDimension, string>
  return { ...values, reasons, limitations: '' }
}

export function ReliabilityPanel({ evidence, writable }: { evidence: EvidenceDetail; writable: boolean }) {
  const queryClient = useQueryClient()
  const overview = useQuery({
    queryKey: ['reliability', evidence.id],
    queryFn: ({ signal }) => fetchReliability(evidence.id, signal),
  })
  const [editing, setEditing] = useState(false)
  const [showHistory, setShowHistory] = useState(false)
  const suggestion = useQuery({
    queryKey: ['reliability', 'suggestion', evidence.id],
    queryFn: ({ signal }) => fetchReliabilitySuggestion(evidence.id, signal),
    enabled: editing,
  })
  const [form, setForm] = useState<AssessmentInput>(emptyForm)
  const save = useMutation({
    mutationFn: () => createAssessment(evidence.id, form),
    onSuccess: async () => {
      setEditing(false)
      await queryClient.invalidateQueries({ queryKey: ['reliability', evidence.id] })
    },
  })
  const complete = DIMENSIONS.every((d) => form.reasons[d].trim().length >= 3)

  function startEditing() {
    const current = overview.data?.current
    setForm(
      current
        ? {
            ...Object.fromEntries(DIMENSIONS.map((d) => [d, current[d]])),
            reasons: { ...current.reasons },
            limitations: current.limitations,
          } as AssessmentInput
        : emptyForm(),
    )
    setEditing(true)
  }

  function applySuggestions() {
    if (!suggestion.data) return
    setForm((f) => ({
      ...f,
      ...Object.fromEntries(DIMENSIONS.map((d) => [d, suggestion.data.dimensions[d].suggested])),
      reasons: Object.fromEntries(DIMENSIONS.map((d) => [d, f.reasons[d] || suggestion.data.dimensions[d].basis])) as Record<ReliabilityDimension, string>,
    }))
  }

  const current = overview.data?.current
  return (
    <Panel
      title="Reliability profile"
      description="Qualitative and explained per dimension. There is deliberately no score or percentage."
      actions={
        writable && !editing ? (
          <button type="button" className="text-xs text-primary hover:underline" onClick={startEditing}>
            {current ? 'Re-assess' : 'Assess'}
          </button>
        ) : undefined
      }
    >
      {overview.isError ? <ErrorNotice title="Profile unavailable" message={errorMessage(overview.error)} /> : null}
      {!editing ? (
        current ? (
          <div className="space-y-3">
            <dl className="divide-y divide-line">
              {DIMENSIONS.map((d) => (
                <div key={d} className="grid grid-cols-[8rem_minmax(0,1fr)] gap-2 py-1.5">
                  <dt className="text-xs text-ink-faint">{DIMENSION_LABELS[d]}</dt>
                  <dd className="text-sm">
                    <StatusBadge tone={LEVEL_TONE[current[d]] ?? 'neutral'} label={levelLabel(current[d])} />
                    <span className="mt-0.5 block text-xs text-ink-muted">{current.reasons[d]}</span>
                  </dd>
                </div>
              ))}
            </dl>
            {current.limitations ? <p className="text-xs text-warning">Limitations: {current.limitations}</p> : null}
            <p className="text-xs text-ink-faint">Assessed by {current.assessed_by.display_name}, {formatUtc(current.assessed_at)}</p>
            {(overview.data?.history.length ?? 0) > 1 ? (
              <button type="button" className="text-xs text-primary hover:underline" onClick={() => setShowHistory((s) => !s)}>
                {showHistory ? 'Hide' : 'Show'} assessment history ({overview.data?.history.length})
              </button>
            ) : null}
            {showHistory ? (
              <ol className="space-y-1 text-xs text-ink-muted">
                {overview.data?.history.map((h) => (
                  <li key={h.id} className="font-mono">
                    {formatUtc(h.assessed_at)} · {h.assessed_by.display_name}: {DIMENSIONS.map((d) => `${d}=${h[d]}`).join(', ')}
                  </li>
                ))}
              </ol>
            ) : null}
          </div>
        ) : (
          <p className="text-sm text-ink-muted">Not assessed yet.</p>
        )
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (complete) save.mutate()
          }}
          className="space-y-3"
          aria-label="Reliability assessment"
        >
          {save.isError ? <ErrorNotice title="Not saved" message={errorMessage(save.error)} /> : null}
          {suggestion.data ? (
            <div className="rounded border border-kind-automated/40 px-3 py-2 text-xs text-ink-muted">
              <p className="text-kind-automated">{suggestion.data.notice}</p>
              <button type="button" className="mt-1 text-primary hover:underline" onClick={applySuggestions}>
                Pre-fill from system observations
              </button>
            </div>
          ) : null}
          {DIMENSIONS.map((d) => (
            <fieldset key={d} className="space-y-1 rounded border border-line px-3 py-2">
              <legend className={labelBase}>{DIMENSION_LABELS[d]}</legend>
              <select aria-label={`${DIMENSION_LABELS[d]} value`} className={inputBase} value={form[d]} onChange={(e) => setForm({ ...form, [d]: e.target.value })}>
                {RELIABILITY_DIMENSIONS[d].map((v) => <option key={v} value={v}>{levelLabel(v)}</option>)}
              </select>
              <input aria-label={`${DIMENSION_LABELS[d]} reason`} className={inputBase} placeholder="Reason (required)" maxLength={2000} value={form.reasons[d]} onChange={(e) => setForm({ ...form, reasons: { ...form.reasons, [d]: e.target.value } })} />
              {suggestion.data ? (
                <p className="text-[11px] text-ink-faint">System observation: {levelLabel(suggestion.data.dimensions[d].suggested)} — {suggestion.data.dimensions[d].basis}</p>
              ) : null}
            </fieldset>
          ))}
          <div className="space-y-1">
            <label htmlFor="rel-limitations" className={labelBase}>Limitations</label>
            <textarea id="rel-limitations" rows={2} className={inputBase} value={form.limitations} onChange={(e) => setForm({ ...form, limitations: e.target.value })} />
          </div>
          <div className="flex gap-2">
            <button type="submit" className={buttonPrimary} disabled={!complete || save.isPending}>Save assessment</button>
            <button type="button" className={buttonSecondary} onClick={() => setEditing(false)}>Cancel</button>
          </div>
          {!complete ? <p className="text-xs text-ink-faint">Every dimension needs a reason.</p> : null}
        </form>
      )}
    </Panel>
  )
}
