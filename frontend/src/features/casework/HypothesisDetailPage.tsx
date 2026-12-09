import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { Link, useParams } from 'react-router'

import { ErrorNotice } from '../../components/ErrorNotice'
import { Panel } from '../../components/Panel'
import { StatusBadge } from '../../components/StatusBadge'
import { buttonPrimary, buttonSecondary, inputBase, labelBase } from '../../components/styles'
import { errorMessage } from '../../services/api'
import { listFindings } from '../../services/analysis'
import { addHypothesisLink, fetchHypothesis, removeHypothesisLink, updateHypothesis } from '../../services/casework'
import { listEvents, listEvidence } from '../../services/evidence'
import {
  HYPOTHESIS_STATUSES,
  type HypothesisDetail,
  type HypothesisStatus,
  LINK_ROLES,
  type LinkRole,
  type LinkTarget,
} from '../../types/casework'
import { useCase } from '../investigations/caseTabs'
import { formatUtc } from '../investigations/labels'
import { HYPOTHESIS_STATUS_META, ROLE_META, SUPPORT_META } from './caseworkLabels'

function key(id: string) {
  return ['hypotheses', 'detail', id] as const
}

function EditPanel({ hypothesis, writable }: { hypothesis: HypothesisDetail; writable: boolean }) {
  const queryClient = useQueryClient()
  const [editing, setEditing] = useState(false)
  const [form, setForm] = useState({
    title: hypothesis.title,
    description: hypothesis.description,
    alternative_explanations: hypothesis.alternative_explanations,
    assessment: hypothesis.assessment,
    status: hypothesis.status,
    revision_note: '',
  })
  const save = useMutation({
    mutationFn: () => updateHypothesis(hypothesis.id, form),
    onSuccess: async (updated) => {
      queryClient.setQueryData(key(hypothesis.id), updated)
      await queryClient.invalidateQueries({ queryKey: ['hypotheses', 'list'] })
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
        title="Hypothesis and investigator assessment"
        actions={writable ? <button type="button" className="text-xs text-primary hover:underline" onClick={() => setEditing(true)}>Edit</button> : undefined}
      >
        <dl className="space-y-3 text-sm">
          <div><dt className={labelBase}>Description</dt><dd className="mt-1 whitespace-pre-wrap text-ink">{hypothesis.description || '—'}</dd></div>
          <div><dt className={labelBase}>Alternative explanations</dt><dd className="mt-1 whitespace-pre-wrap text-ink">{hypothesis.alternative_explanations || '—'}</dd></div>
          <div className="rounded border-l-2 border-kind-conclusion bg-surface-0 px-3 py-2">
            <dt className={labelBase}>Investigator assessment</dt>
            <dd className="mt-1 whitespace-pre-wrap text-ink">{hypothesis.assessment || 'Not yet assessed.'}</dd>
          </div>
        </dl>
      </Panel>
    )
  }

  return (
    <Panel title="Edit hypothesis" description="The previous version is kept in the revision history.">
      <form onSubmit={onSubmit} className="space-y-3" aria-label="Edit hypothesis">
        {save.isError ? <ErrorNotice title="Not saved" message={errorMessage(save.error)} /> : null}
        <div className="space-y-1">
          <label htmlFor="edit-title" className={labelBase}>Hypothesis</label>
          <input id="edit-title" className={inputBase} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
        </div>
        <div className="space-y-1">
          <label htmlFor="edit-status" className={labelBase}>Status (investigator)</label>
          <select id="edit-status" className={inputBase} value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value as HypothesisStatus })}>
            {HYPOTHESIS_STATUSES.map((s) => <option key={s} value={s}>{HYPOTHESIS_STATUS_META[s].label}</option>)}
          </select>
        </div>
        {(['description', 'alternative_explanations', 'assessment'] as const).map((field) => (
          <div key={field} className="space-y-1">
            <label htmlFor={`edit-${field}`} className={labelBase}>{field === 'assessment' ? 'Investigator assessment' : field.replace('_', ' ')}</label>
            <textarea id={`edit-${field}`} rows={3} className={inputBase} value={form[field]} onChange={(e) => setForm({ ...form, [field]: e.target.value })} />
          </div>
        ))}
        <div className="space-y-1">
          <label htmlFor="edit-note" className={labelBase}>Reason for change</label>
          <input id="edit-note" className={inputBase} value={form.revision_note} onChange={(e) => setForm({ ...form, revision_note: e.target.value })} />
        </div>
        <div className="flex gap-2">
          <button type="submit" className={buttonPrimary} disabled={save.isPending}>Save</button>
          <button type="button" className={buttonSecondary} onClick={() => setEditing(false)}>Cancel</button>
        </div>
      </form>
    </Panel>
  )
}

function AddLinkForm({ hypothesis, caseId }: { hypothesis: HypothesisDetail; caseId: string }) {
  const queryClient = useQueryClient()
  const [targetType, setTargetType] = useState<LinkTarget>('event')
  const [targetId, setTargetId] = useState('')
  const [role, setRole] = useState<LinkRole>('supporting')
  const [rationale, setRationale] = useState('')
  const evidence = useQuery({ queryKey: ['evidence', 'list', caseId], queryFn: ({ signal }) => listEvidence(caseId, signal) })
  const events = useQuery({
    queryKey: ['events', 'list', caseId, { limit: 500 }],
    queryFn: ({ signal }) => listEvents(caseId, { limit: 500 }, signal),
    enabled: targetType === 'event',
  })
  const findings = useQuery({
    queryKey: ['findings', 'list', caseId, {}],
    queryFn: ({ signal }) => listFindings(caseId, {}, signal),
    enabled: targetType === 'finding',
  })
  const refs = new Map(evidence.data?.map((e) => [e.id, e.evidence_reference]) ?? [])
  const options: { id: string; label: string }[] =
    targetType === 'evidence'
      ? (evidence.data ?? []).map((e) => ({ id: e.id, label: `${e.evidence_reference} · ${e.original_filename}` }))
      : targetType === 'event'
        ? (events.data?.items ?? []).map((e) => ({
            id: e.id,
            label: `${refs.get(e.evidence_id) ?? ''} ${e.source_record_ref} · ${e.event_type ?? 'event'} · ${e.timestamp_original ?? 'no time'}`,
          }))
        : (findings.data?.items ?? []).map((f) => ({ id: f.id, label: `${f.finding_reference} · ${f.title}` }))
  const add = useMutation({
    mutationFn: () => addHypothesisLink(hypothesis.id, { role, target_type: targetType, target_id: targetId, rationale }),
    onSuccess: async (updated) => {
      queryClient.setQueryData(key(hypothesis.id), updated)
      await queryClient.invalidateQueries({ queryKey: ['hypotheses', 'list'] })
      setTargetId('')
      setRationale('')
    },
  })

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        if (targetId && rationale.trim().length >= 3) add.mutate()
      }}
      className="space-y-2 border-t border-line pt-3"
      aria-label="Link evidence"
    >
      {add.isError ? <ErrorNotice title="Not linked" message={errorMessage(add.error)} /> : null}
      <div className="grid gap-2 sm:grid-cols-3">
        <div className="space-y-1">
          <label htmlFor="link-role" className={labelBase}>Role</label>
          <select id="link-role" className={inputBase} value={role} onChange={(e) => setRole(e.target.value as LinkRole)}>
            {LINK_ROLES.map((r) => <option key={r} value={r}>{ROLE_META[r].label}</option>)}
          </select>
        </div>
        <div className="space-y-1">
          <label htmlFor="link-type" className={labelBase}>Link to</label>
          <select id="link-type" className={inputBase} value={targetType} onChange={(e) => { setTargetType(e.target.value as LinkTarget); setTargetId('') }}>
            <option value="event">Event (source record)</option>
            <option value="evidence">Evidence item</option>
            <option value="finding">Finding</option>
          </select>
        </div>
        <div className="space-y-1">
          <label htmlFor="link-target" className={labelBase}>Item</label>
          <select id="link-target" className={inputBase} value={targetId} onChange={(e) => setTargetId(e.target.value)}>
            <option value="">Select…</option>
            {options.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
          </select>
        </div>
      </div>
      <div className="space-y-1">
        <label htmlFor="link-rationale" className={labelBase}>Rationale (required)</label>
        <input id="link-rationale" className={inputBase} maxLength={5000} value={rationale} onChange={(e) => setRationale(e.target.value)} />
      </div>
      <button type="submit" className={buttonSecondary} disabled={!targetId || rationale.trim().length < 3 || add.isPending}>Add link</button>
    </form>
  )
}

export function HypothesisDetailPage() {
  const investigation = useCase()
  const { hypothesisId = '' } = useParams()
  const queryClient = useQueryClient()
  const hypothesis = useQuery({ queryKey: key(hypothesisId), queryFn: ({ signal }) => fetchHypothesis(hypothesisId, signal) })
  const remove = useMutation({
    mutationFn: (linkId: string) => removeHypothesisLink(hypothesisId, linkId),
    onSuccess: (updated) => queryClient.setQueryData(key(hypothesisId), updated),
  })

  if (hypothesis.isPending) return <p className="text-sm text-ink-muted">Loading hypothesis…</p>
  if (hypothesis.isError) return <ErrorNotice title="Hypothesis unavailable" message={errorMessage(hypothesis.error)} />
  const h = hypothesis.data
  const writable = investigation.permissions.can_edit

  return (
    <div className="space-y-6">
      <div>
        <Link to={`/investigations/${investigation.id}/hypotheses`} className="text-xs text-primary hover:underline">← Hypotheses</Link>
        <div className="mt-1 flex flex-wrap items-center gap-2">
          <span className="font-mono text-sm text-kind-hypothesis">{h.hypothesis_reference}</span>
          <StatusBadge {...HYPOTHESIS_STATUS_META[h.status]} />
        </div>
        <h2 className="mt-1 break-words text-lg font-semibold text-ink">{h.title}</h2>
        <p className="mt-1 text-xs text-ink-faint">{h.notice}</p>
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="space-y-6">
          <EditPanel key={h.updated_at} hypothesis={h} writable={writable} />
          <Panel title="Linked evidence" description="Each link is an investigator assertion with its rationale.">
            {h.links.length === 0 ? <p className="text-sm text-ink-muted">Nothing linked yet.</p> : null}
            <div className="space-y-4">
              {LINK_ROLES.filter((role) => h.links.some((l) => l.role === role)).map((role) => (
                <section key={role}>
                  <h3 className="mb-1"><StatusBadge tone={ROLE_META[role].tone} label={ROLE_META[role].label} /></h3>
                  <ul className="space-y-2">
                    {h.links.filter((l) => l.role === role).map((l) => (
                      <li key={l.id} className="rounded-xl border border-line px-4 py-3 text-sm">
                        <p className="font-mono text-xs text-kind-evidence">
                          {l.target_type === 'event' ? (
                            <Link to={`/investigations/${investigation.id}/events/${l.target_id}`} className="hover:underline">{l.target_label}</Link>
                          ) : l.target_type === 'finding' ? (
                            <Link to={`/investigations/${investigation.id}/findings/${l.target_id}`} className="text-kind-automated hover:underline">{l.target_label}</Link>
                          ) : (
                            <Link to={`/investigations/${investigation.id}/evidence/${l.target_id}`} className="hover:underline">{l.target_label}</Link>
                          )}
                        </p>
                        <p className="text-xs text-ink-muted">{l.target_detail}</p>
                        <p className="mt-1 text-ink">{l.rationale}</p>
                        <p className="text-[11px] text-ink-faint">{l.created_by.display_name}, {formatUtc(l.created_at)}</p>
                        {writable ? (
                          <button type="button" className="text-xs text-critical hover:underline" onClick={() => remove.mutate(l.id)}>Remove link</button>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                </section>
              ))}
            </div>
            {writable ? <AddLinkForm hypothesis={h} caseId={investigation.id} /> : null}
          </Panel>
        </div>

        <div className="space-y-6">
          <Panel title="Support structure" description="Structural observation only: how much independent evidence is linked.">
            <div className="space-y-2 text-sm">
              <StatusBadge {...SUPPORT_META[h.support.status]} />
              <p className="text-ink">{h.support.explanation}</p>
              <dl className="grid grid-cols-2 gap-2 text-xs text-ink-muted">
                <div><dt className="text-ink-faint">Supporting items</dt><dd>{h.support.supporting_evidence_items}</dd></div>
                <div><dt className="text-ink-faint">Independent sources</dt><dd>{h.support.independent_supporting_sources}</dd></div>
                <div><dt className="text-ink-faint">Contradicting links</dt><dd>{h.support.contradicting_links}</dd></div>
                <div><dt className="text-ink-faint">Limiting links</dt><dd>{h.support.limiting_links}</dd></div>
              </dl>
              {h.support.dependency_warnings.map((w) => <p key={w} className="text-xs text-warning">⚠ {w}</p>)}
            </div>
          </Panel>
          <Panel title="Revision history">
            {h.revisions.length === 0 ? (
              <p className="text-sm text-ink-muted">No changes since creation.</p>
            ) : (
              <ol className="space-y-2 text-xs">
                {h.revisions.map((r) => (
                  <li key={r.id} className="border-l-2 border-primary/30 pl-4">
                    <p className="font-mono text-ink-faint">{formatUtc(r.changed_at)} · {r.changed_by.display_name}</p>
                    <p className="text-ink">Changed: {r.changed_fields.join(', ')}{r.note ? ` — ${r.note}` : ''}</p>
                    {'status' in r.snapshot ? <p className="text-ink-faint">Previous status: {String(r.snapshot.status)}</p> : null}
                  </li>
                ))}
              </ol>
            )}
          </Panel>
        </div>
      </div>
    </div>
  )
}
