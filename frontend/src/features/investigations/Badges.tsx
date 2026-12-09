import { StatusBadge } from '../../components/StatusBadge'
import type { InvestigationPriority, InvestigationStatus } from '../../types/investigation'
import { PRIORITY_META, STATUS_META } from './labels'

export function InvestigationStatusBadge({ status }: { status: InvestigationStatus }) {
  const meta = STATUS_META[status]
  return <StatusBadge tone={meta.tone} icon={meta.icon} label={meta.label} />
}

export function PriorityBadge({ priority }: { priority: InvestigationPriority }) {
  const meta = PRIORITY_META[priority]
  return <StatusBadge tone={meta.tone} icon={meta.icon} label={`${meta.label} priority`} />
}

export function ArchivedBadge() {
  return <StatusBadge tone="pending" icon="⌂" label="Archived" />
}
