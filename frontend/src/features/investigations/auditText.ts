import type { AuditEntry, InvestigationPriority, InvestigationStatus, InvestigationType } from '../../types/investigation'
import { PRIORITY_META, STATUS_META, TYPE_LABELS } from './labels'

const FIELD_LABELS: Record<string, string> = {
  title: 'Title',
  description: 'Description',
  investigation_type: 'Type',
  priority: 'Priority',
}

function valueLabel(field: string, value: unknown): string {
  if (typeof value !== 'string') return String(value)
  if (field === 'priority') return PRIORITY_META[value as InvestigationPriority]?.label ?? value
  if (field === 'investigation_type') return TYPE_LABELS[value as InvestigationType] ?? value
  if (field === 'status') return STATUS_META[value as InvestigationStatus]?.label ?? value
  return `“${value}”`
}

/** One human-readable line per audit entry. Rendered as text (never as HTML). */
export function describeAudit(entry: AuditEntry): string[] {
  const d = entry.details
  switch (entry.action) {
    case 'investigation.created':
      return ['Created the investigation']
    case 'investigation.status_changed':
      return [`Status changed: ${valueLabel('status', d.from)} → ${valueLabel('status', d.to)}`]
    case 'investigation.updated': {
      const changes = (d.changes ?? {}) as Record<string, { from: unknown; to: unknown }>
      return Object.entries(changes).map(([field, change]) =>
        field === 'description'
          ? 'Description updated'
          : `${FIELD_LABELS[field] ?? field}: ${valueLabel(field, change.from)} → ${valueLabel(field, change.to)}`,
      )
    }
    case 'investigation.archived':
      return ['Archived the investigation']
    case 'investigation.restored':
      return ['Restored the investigation from the archive']
    case 'investigation.deleted':
      return ['Permanently deleted the investigation']
    default:
      return [entry.action]
  }
}
