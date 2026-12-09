import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { Link, useNavigate } from 'react-router'

import { ErrorNotice } from '../../components/ErrorNotice'
import { LightbulbIcon } from '../../components/Icons'
import { Panel } from '../../components/Panel'
import { StatusBadge } from '../../components/StatusBadge'
import { buttonPrimary, inputBase, labelBase } from '../../components/styles'
import { errorMessage } from '../../services/api'
import { createHypothesis, listHypotheses } from '../../services/casework'
import { useCase } from '../investigations/caseTabs'
import { formatUtc } from '../investigations/labels'
import { HYPOTHESIS_STATUS_META, SUPPORT_META } from './caseworkLabels'

function CreateForm({ caseId }: { caseId: string }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [alternatives, setAlternatives] = useState('')
  const create = useMutation({
    mutationFn: () => createHypothesis(caseId, { title: title.trim(), description, alternative_explanations: alternatives }),
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: ['hypotheses'] })
      void navigate(`/investigations/${caseId}/hypotheses/${created.id}`)
    },
  })

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (title.trim().length >= 3) create.mutate()
  }

  return (
    <Panel title="New hypothesis" description="State a hypothesis to test; link evidence to it afterwards.">
      <form onSubmit={onSubmit} className="space-y-3" aria-label="New hypothesis">
        {create.isError ? <ErrorNotice title="Not created" message={errorMessage(create.error)} /> : null}
        <div className="space-y-1">
          <label htmlFor="hyp-title" className={labelBase}>Hypothesis <span className="text-critical">*</span></label>
          <input id="hyp-title" className={inputBase} maxLength={300} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. The account was used to download the file" />
        </div>
        <div className="space-y-1">
          <label htmlFor="hyp-description" className={labelBase}>Description</label>
          <textarea id="hyp-description" rows={2} className={inputBase} value={description} onChange={(e) => setDescription(e.target.value)} />
        </div>
        <div className="space-y-1">
          <label htmlFor="hyp-alternatives" className={labelBase}>Alternative explanations</label>
          <textarea id="hyp-alternatives" rows={2} className={inputBase} value={alternatives} onChange={(e) => setAlternatives(e.target.value)} />
        </div>
        <button type="submit" className={buttonPrimary} disabled={title.trim().length < 3 || create.isPending}>
          Create hypothesis
        </button>
      </form>
    </Panel>
  )
}

export function HypothesesPage() {
  const investigation = useCase()
  const hypotheses = useQuery({
    queryKey: ['hypotheses', 'list', investigation.id],
    queryFn: ({ signal }) => listHypotheses(investigation.id, signal),
  })

  return (
    <div className="space-y-6">
      <p className="rounded-xl border border-kind-hypothesis/25 bg-kind-hypothesis/5 px-4 py-3 text-xs text-ink-muted">
        <span className="font-medium text-kind-hypothesis">Investigator workspace.</span> Hypotheses and their
        assessments are written by investigators. DCRIS only shows how much independent evidence is linked; it
        never decides whether a hypothesis is true, and never determines guilt, intent or attribution.
      </p>
      <Panel title="Hypotheses">
        {hypotheses.isError ? (
          <ErrorNotice title="Could not load hypotheses" message={errorMessage(hypotheses.error)} />
        ) : hypotheses.isPending ? (
          <p className="text-sm text-ink-muted">Loading…</p>
        ) : hypotheses.data.length === 0 ? (
          <div className="py-8 text-center">
            <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-surface-2"><LightbulbIcon size={28} className="text-ink-faint" /></div>
            <p className="mt-4 text-sm text-ink-muted">No hypotheses yet</p>
            <p className="mt-1 text-xs text-ink-faint">Create a hypothesis and link evidence to test it.</p>
          </div>
        ) : (
          <ul className="divide-y divide-line">
            {hypotheses.data.map((h) => (
              <li key={h.id} className="py-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs text-kind-hypothesis">{h.hypothesis_reference}</span>
                  <StatusBadge {...HYPOTHESIS_STATUS_META[h.status]} />
                  <StatusBadge {...SUPPORT_META[h.support_status]} />
                </div>
                <Link to={`/investigations/${investigation.id}/hypotheses/${h.id}`} className="mt-1 block font-medium text-ink hover:text-primary hover:underline">
                  {h.title}
                </Link>
                <p className="text-xs text-ink-faint">
                  {h.supporting_links} supporting · {h.contradicting_links} contradicting · updated {formatUtc(h.updated_at)} by {h.updated_by.display_name}
                </p>
              </li>
            ))}
          </ul>
        )}
      </Panel>
      {investigation.permissions.can_edit ? <CreateForm caseId={investigation.id} /> : null}
    </div>
  )
}
