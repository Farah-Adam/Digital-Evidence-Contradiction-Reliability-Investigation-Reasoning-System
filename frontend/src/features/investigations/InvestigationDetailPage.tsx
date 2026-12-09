import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { useNavigate } from 'react-router'

import { ErrorNotice } from '../../components/ErrorNotice'
import { Panel } from '../../components/Panel'
import { buttonDanger, buttonPrimary, buttonSecondary, inputBase, labelBase } from '../../components/styles'
import { errorMessage } from '../../services/api'
import {
  archiveInvestigation,
  deleteInvestigation,
  fetchInvestigationAudit,
  restoreInvestigation,
  updateInvestigation,
} from '../../services/investigations'
import type { InvestigationDetail, InvestigationStatus } from '../../types/investigation'
import { useCurrentUser } from '../auth/useCurrentUser'
import { describeAudit } from './auditText'
import { InvestigationStatusBadge } from './Badges'
import { CaseSummaryPanel } from './CaseSummaryPanel'
import { useCase } from './caseTabs'
import { formatUtc, transitionLabel, TYPE_LABELS } from './labels'

function detailKey(id: string) {
  return ['investigations', 'detail', id] as const
}

/** Applies a mutation result to the cache and refreshes lists and history. */
function useInvestigationMutation<TArgs>(
  id: string,
  fn: (args: TArgs) => Promise<InvestigationDetail>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: async (updated) => {
      queryClient.setQueryData(detailKey(id), updated)
      await queryClient.invalidateQueries({
        queryKey: ['investigations'],
        predicate: (query) => query.queryKey[1] !== 'detail',
      })
    },
  })
}

function StatusPanel({ investigation }: { investigation: InvestigationDetail }) {
  const mutation = useInvestigationMutation(investigation.id, (status: InvestigationStatus) =>
    updateInvestigation(investigation.id, { status }),
  )
  const transitions = investigation.allowed_status_transitions

  return (
    <Panel title="Status" description="Lifecycle transitions allowed from the current status.">
      <div className="space-y-3">
        <div className="flex items-center gap-2 text-sm">
          <span className="text-ink-muted">Current:</span>
          <InvestigationStatusBadge status={investigation.status} />
        </div>
        {mutation.isError ? (
          <ErrorNotice title="Status not changed" message={errorMessage(mutation.error)} />
        ) : null}
        {investigation.permissions.can_change_status && transitions.length > 0 ? (
          <div className="flex flex-wrap gap-2">
            {transitions.map((target) => (
              <button
                key={target}
                type="button"
                className={target === 'closed' ? buttonSecondary : buttonPrimary}
                disabled={mutation.isPending}
                onClick={() => mutation.mutate(target)}
              >
                {transitionLabel(investigation.status, target)}
              </button>
            ))}
          </div>
        ) : (
          <p className="text-xs text-ink-faint">
            {investigation.is_archived
              ? 'Archived investigations are read-only. Restore it to change its status.'
              : 'No status changes are available.'}
          </p>
        )}
        {investigation.status === 'closed' && !investigation.is_archived ? (
          <p className="text-xs text-ink-faint">Closed investigations are read-only until reopened.</p>
        ) : null}
      </div>
    </Panel>
  )
}

function DeleteControl({ investigation }: { investigation: InvestigationDetail }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [confirmation, setConfirmation] = useState('')
  const mutation = useMutation({
    mutationFn: () => deleteInvestigation(investigation.id, confirmation),
    onSuccess: async () => {
      queryClient.removeQueries({ queryKey: detailKey(investigation.id) })
      await queryClient.invalidateQueries({ queryKey: ['investigations'] })
      void navigate('/investigations', { replace: true })
    },
  })
  const matches = confirmation.trim() === investigation.case_reference

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (matches) mutation.mutate()
  }

  return (
    <form onSubmit={onSubmit} className="space-y-2 rounded-xl border border-critical/25 bg-critical/5 p-4">
      <p className="text-sm font-semibold text-critical">Permanent deletion</p>
      <p className="text-xs text-ink-muted">
        This removes the investigation record and cannot be undone. Its audit history is kept.
      </p>
      {mutation.isError ? <ErrorNotice title="Not deleted" message={errorMessage(mutation.error)} /> : null}
      <label htmlFor="confirm-reference" className={labelBase}>
        Type <span className="font-mono normal-case text-ink">{investigation.case_reference}</span> to
        confirm
      </label>
      <div className="flex flex-wrap gap-2">
        <input
          id="confirm-reference"
          value={confirmation}
          autoComplete="off"
          spellCheck={false}
          onChange={(e) => setConfirmation(e.target.value)}
          className={`${inputBase} max-w-56 font-mono`}
        />
        <button type="submit" className={buttonDanger} disabled={!matches || mutation.isPending}>
          {mutation.isPending ? 'Deleting…' : 'Delete permanently'}
        </button>
      </div>
    </form>
  )
}

function ArchivePanel({ investigation }: { investigation: InvestigationDetail }) {
  const archive = useInvestigationMutation(investigation.id, () => archiveInvestigation(investigation.id))
  const restore = useInvestigationMutation(investigation.id, () => restoreInvestigation(investigation.id))
  const { permissions } = investigation
  const error = archive.error ?? restore.error

  return (
    <Panel title="Archive" description="Archived investigations are hidden from the default list and read-only.">
      <div className="space-y-3">
        {error ? <ErrorNotice title="Action failed" message={errorMessage(error)} /> : null}
        {permissions.can_archive ? (
          <button type="button" className={buttonSecondary} disabled={archive.isPending} onClick={() => archive.mutate(undefined)}>
            Archive investigation
          </button>
        ) : null}
        {!investigation.is_archived && !permissions.can_archive ? (
          <p className="text-xs text-ink-faint">Only closed investigations can be archived.</p>
        ) : null}
        {permissions.can_restore ? (
          <button type="button" className={buttonSecondary} disabled={restore.isPending} onClick={() => restore.mutate(undefined)}>
            Restore from archive
          </button>
        ) : null}
        {permissions.can_delete ? <DeleteControl investigation={investigation} /> : null}
        {investigation.is_archived && !permissions.can_delete ? (
          <p className="text-xs text-ink-faint">Only an administrator can permanently delete an investigation.</p>
        ) : null}
      </div>
    </Panel>
  )
}

function ActivityPanel({ investigationId }: { investigationId: string }) {
  const audit = useQuery({
    queryKey: ['investigations', 'audit', investigationId],
    queryFn: ({ signal }) => fetchInvestigationAudit(investigationId, signal),
  })

  return (
    <Panel title="Activity history" description="Audit trail of lifecycle actions on this case (UTC).">
      {audit.isError ? (
        <ErrorNotice title="Could not load history" message={errorMessage(audit.error)} />
      ) : audit.isPending ? (
        <p className="text-sm text-ink-muted">Loading history…</p>
      ) : audit.data.length === 0 ? (
        <p className="text-sm text-ink-muted">No recorded activity.</p>
      ) : (
        <ol className="space-y-3">
          {audit.data.map((entry) => (
            <li key={entry.id} className="border-l-2 border-primary/30 pl-4">
              <p className="font-mono text-[11px] text-ink-faint">
                {formatUtc(entry.occurred_at)} · {entry.actor?.display_name ?? 'System'}
              </p>
              <ul className="text-sm text-ink">
                {describeAudit(entry).map((line) => (
                  <li key={line} className="break-words">
                    {line}
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ol>
      )}
    </Panel>
  )
}

/** Overview tab of the case workspace (the case header is rendered by CaseLayout). */
export function InvestigationDetailPage() {
  const data = useCase()
  const { data: user } = useCurrentUser()
  const isOwner = user?.id === data.owner.id

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <div className="space-y-6">
          <Panel title="Overview">
            <div className="space-y-4">
              <div>
                <h3 className={labelBase}>Description / case context</h3>
                {data.description ? (
                  <p className="mt-1 whitespace-pre-wrap break-words text-sm leading-relaxed text-ink">
                    {data.description}
                  </p>
                ) : (
                  <p className="mt-1 text-sm italic text-ink-faint">No description recorded.</p>
                )}
              </div>
              <dl className="grid gap-x-6 gap-y-3 border-t border-line pt-4 text-sm sm:grid-cols-2">
                {[
                  ['Investigation type', TYPE_LABELS[data.investigation_type]],
                  ['Owner', `${data.owner.display_name}${isOwner ? ' (you)' : ''}`],
                  ['Created', formatUtc(data.created_at)],
                  ['Last updated', formatUtc(data.updated_at)],
                  ...(data.archived_at ? [['Archived', formatUtc(data.archived_at)]] : []),
                ].map(([term, value]) => (
                  <div key={term}>
                    <dt className="text-xs text-ink-faint">{term}</dt>
                    <dd className="text-ink">{value}</dd>
                  </div>
                ))}
              </dl>
            </div>
          </Panel>

          <CaseSummaryPanel investigationId={data.id} />

          <ActivityPanel investigationId={data.id} />
        </div>

        <div className="space-y-6">
          <StatusPanel investigation={data} />
          <ArchivePanel investigation={data} />
        </div>
      </div>
    </div>
  )
}
