import type { CurrentUser } from '../types/auth'
import type {
  InvestigationDetail,
  InvestigationListResponse,
  InvestigationStats,
  InvestigationSummary,
} from '../types/investigation'
import type { ApiCall, ApiReply } from './renderWithProviders'

export const INVESTIGATOR: CurrentUser = {
  id: 'u-1',
  email: 'ana@example.test',
  display_name: 'Ana Investigator',
  role: 'investigator',
}

export const ADMIN: CurrentUser = {
  id: 'u-9',
  email: 'lead@example.test',
  display_name: 'Case Lead',
  role: 'admin',
}

export function makeDetail(overrides: Partial<InvestigationDetail> = {}): InvestigationDetail {
  return {
    id: 'inv-1',
    case_reference: 'DF-2026-0001',
    title: 'Suspected confidential file download',
    description: 'Synthetic demo case.',
    investigation_type: 'data_exfiltration',
    priority: 'high',
    status: 'open',
    owner: { id: INVESTIGATOR.id, display_name: INVESTIGATOR.display_name },
    created_at: '2026-11-27T09:00:00Z',
    updated_at: '2026-11-27T09:30:00Z',
    archived_at: null,
    is_archived: false,
    allowed_status_transitions: ['in_progress', 'on_hold', 'closed'],
    permissions: {
      can_edit: true,
      can_change_status: true,
      can_archive: false,
      can_restore: false,
      can_delete: false,
    },
    ...overrides,
  }
}

export function toSummary(detail: InvestigationDetail): InvestigationSummary {
  return {
    id: detail.id,
    case_reference: detail.case_reference,
    title: detail.title,
    investigation_type: detail.investigation_type,
    priority: detail.priority,
    status: detail.status,
    owner: detail.owner,
    created_at: detail.created_at,
    updated_at: detail.updated_at,
    archived_at: detail.archived_at,
    is_archived: detail.is_archived,
  }
}

export function listOf(...items: InvestigationDetail[]): InvestigationListResponse {
  return { items: items.map(toSummary), total: items.length, limit: 25, offset: 0 }
}

export const STATS: InvestigationStats = {
  total_active: 3,
  by_status: { open: 1, in_progress: 1, on_hold: 1, closed: 0 },
  by_priority: { low: 0, medium: 1, high: 1, critical: 1 },
  archived: 2,
}

/** Reply to /api/auth/me as the given user (or signed out). */
export function meReply(call: ApiCall, user: CurrentUser | null): ApiReply | null {
  if (call.path !== '/api/auth/me') return null
  return user
    ? { status: 200, body: user }
    : { status: 401, body: { detail: 'Authentication required.', code: 'not_authenticated' } }
}
