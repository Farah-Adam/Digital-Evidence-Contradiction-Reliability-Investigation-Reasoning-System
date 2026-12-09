import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate, useParams } from 'react-router'

import { ErrorNotice } from '../../components/ErrorNotice'
import { Panel } from '../../components/Panel'
import { buttonSecondary } from '../../components/styles'
import { errorMessage } from '../../services/api'
import { fetchInvestigation, updateInvestigation } from '../../services/investigations'
import type { InvestigationDetail, InvestigationInput, InvestigationUpdate } from '../../types/investigation'
import { InvestigationForm } from './InvestigationForm'

function changedFields(original: InvestigationDetail, values: InvestigationInput): InvestigationUpdate {
  const changes: InvestigationUpdate = {}
  if (values.title !== original.title) changes.title = values.title
  if (values.description !== original.description) changes.description = values.description
  if (values.investigation_type !== original.investigation_type) {
    changes.investigation_type = values.investigation_type
  }
  if (values.priority !== original.priority) changes.priority = values.priority
  return changes
}

export function EditInvestigationPage() {
  const { investigationId = '' } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const detailUrl = `/investigations/${investigationId}`

  const investigation = useQuery({
    queryKey: ['investigations', 'detail', investigationId],
    queryFn: ({ signal }) => fetchInvestigation(investigationId, signal),
  })
  const mutation = useMutation({
    mutationFn: (changes: InvestigationUpdate) => updateInvestigation(investigationId, changes),
    onSuccess: async (updated) => {
      queryClient.setQueryData(['investigations', 'detail', investigationId], updated)
      await queryClient.invalidateQueries({ queryKey: ['investigations'] })
      void navigate(detailUrl)
    },
  })

  if (investigation.isPending) {
    return <p className="text-sm text-ink-muted">Loading investigation…</p>
  }
  if (investigation.isError) {
    return (
      <div className="mx-auto max-w-3xl space-y-4">
        <ErrorNotice title="Could not load investigation" message={errorMessage(investigation.error)} />
        <Link to="/investigations" className="text-sm text-primary hover:underline">
          ← Back to investigations
        </Link>
      </div>
    )
  }

  const data = investigation.data
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <Link to={detailUrl} className="text-xs text-primary hover:underline">
          ← {data.case_reference}
        </Link>
        <h1 className="mt-1 text-xl font-semibold text-ink">Edit investigation</h1>
        <p className="mt-1 font-mono text-xs text-ink-muted">{data.case_reference}</p>
      </div>

      {!data.permissions.can_edit ? (
        <Panel title="Editing unavailable">
          <p className="text-sm text-ink-muted">
            {data.is_archived
              ? 'This investigation is archived and read-only. Restore it to make changes.'
              : 'This investigation is closed. Reopen it from the overview before editing its details.'}
          </p>
          <Link to={detailUrl} className={`${buttonSecondary} mt-3`}>
            Back to overview
          </Link>
        </Panel>
      ) : (
        <Panel title="Case details" description="Status is changed from the overview page.">
          <InvestigationForm
            initial={{
              title: data.title,
              description: data.description,
              investigation_type: data.investigation_type,
              priority: data.priority,
            }}
            submitLabel="Save changes"
            pendingLabel="Saving…"
            isPending={mutation.isPending}
            error={mutation.error}
            onSubmit={(values) => {
              const changes = changedFields(data, values)
              if (Object.keys(changes).length === 0) void navigate(detailUrl)
              else mutation.mutate(changes)
            }}
            secondaryAction={
              <Link to={detailUrl} className={buttonSecondary}>
                Cancel
              </Link>
            }
          />
        </Panel>
      )}
    </div>
  )
}
