import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router'

import { Panel } from '../../components/Panel'
import { buttonSecondary } from '../../components/styles'
import { createInvestigation } from '../../services/investigations'
import type { InvestigationInput } from '../../types/investigation'
import { useCurrentUser } from '../auth/useCurrentUser'
import { InvestigationForm } from './InvestigationForm'

const EMPTY: InvestigationInput = {
  title: '',
  description: '',
  investigation_type: 'unauthorized_access',
  priority: 'medium',
}

export function NewInvestigationPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { data: user } = useCurrentUser()
  const mutation = useMutation({
    mutationFn: createInvestigation,
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: ['investigations'] })
      void navigate(`/investigations/${created.id}`)
    },
  })

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <Link to="/investigations" className="text-xs text-primary hover:underline">
          ← Investigations
        </Link>
        <h1 className="mt-1 text-xl font-semibold text-ink">New investigation</h1>
        <p className="mt-1 text-sm text-ink-muted">
          A case reference is generated automatically when the investigation is saved.
        </p>
      </div>
      <Panel title="Case details">
        <InvestigationForm
          initial={EMPTY}
          submitLabel="Create investigation"
          pendingLabel="Creating…"
          isPending={mutation.isPending}
          error={mutation.error}
          onSubmit={(values) => mutation.mutate(values)}
          context={
            <dl className="grid gap-x-6 gap-y-1 rounded border border-line bg-surface-0 px-3 py-2 text-xs sm:grid-cols-2">
              <div>
                <dt className="inline text-ink-faint">Owner: </dt>
                <dd className="inline text-ink">{user?.display_name ?? '—'} (you)</dd>
              </div>
              <div>
                <dt className="inline text-ink-faint">Initial status: </dt>
                <dd className="inline text-ink">Open</dd>
              </div>
            </dl>
          }
          secondaryAction={
            <Link to="/investigations" className={buttonSecondary}>
              Cancel
            </Link>
          }
        />
      </Panel>
    </div>
  )
}
