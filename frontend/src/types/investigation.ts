/** Mirrors backend/app/schemas/investigation.py and app/schemas/audit.py. */

export const INVESTIGATION_STATUSES = ['open', 'in_progress', 'on_hold', 'closed'] as const
export type InvestigationStatus = (typeof INVESTIGATION_STATUSES)[number]

export const INVESTIGATION_PRIORITIES = ['low', 'medium', 'high', 'critical'] as const
export type InvestigationPriority = (typeof INVESTIGATION_PRIORITIES)[number]

export const INVESTIGATION_TYPES = [
  'unauthorized_access',
  'data_exfiltration',
  'account_compromise',
  'malware',
  'insider_threat',
  'fraud',
  'policy_violation',
  'other',
] as const
export type InvestigationType = (typeof INVESTIGATION_TYPES)[number]

export type ArchivedFilter = 'exclude' | 'include' | 'only'

export interface UserSummary {
  id: string
  display_name: string
}

export interface InvestigationSummary {
  id: string
  case_reference: string
  title: string
  investigation_type: InvestigationType
  priority: InvestigationPriority
  status: InvestigationStatus
  owner: UserSummary
  created_at: string
  updated_at: string
  archived_at: string | null
  is_archived: boolean
}

export interface InvestigationPermissions {
  can_edit: boolean
  can_change_status: boolean
  can_archive: boolean
  can_restore: boolean
  can_delete: boolean
}

export interface InvestigationDetail extends InvestigationSummary {
  description: string
  allowed_status_transitions: InvestigationStatus[]
  permissions: InvestigationPermissions
}

export interface InvestigationListResponse {
  items: InvestigationSummary[]
  total: number
  limit: number
  offset: number
}

export interface InvestigationStats {
  total_active: number
  by_status: Record<InvestigationStatus, number>
  by_priority: Record<InvestigationPriority, number>
  archived: number
}

export interface InvestigationInput {
  title: string
  description: string
  investigation_type: InvestigationType
  priority: InvestigationPriority
}

export interface InvestigationUpdate extends Partial<InvestigationInput> {
  status?: InvestigationStatus
}

export interface InvestigationQuery {
  status?: InvestigationStatus
  priority?: InvestigationPriority
  investigation_type?: InvestigationType
  q?: string
  archived?: ArchivedFilter
  offset?: number
  limit?: number
}

export interface AuditEntry {
  id: string
  occurred_at: string
  action: string
  actor: UserSummary | null
  details: Record<string, unknown>
}
