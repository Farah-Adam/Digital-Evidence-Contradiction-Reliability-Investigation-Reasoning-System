import type {
  AuditEntry,
  InvestigationDetail,
  InvestigationInput,
  InvestigationListResponse,
  InvestigationQuery,
  InvestigationStats,
  InvestigationUpdate,
} from '../types/investigation'
import { getJson, sendJson } from './api'

const BASE = '/investigations'

function toQueryString(query: InvestigationQuery): string {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== '') params.set(key, String(value))
  }
  const text = params.toString()
  return text ? `?${text}` : ''
}

export function listInvestigations(
  query: InvestigationQuery,
  signal?: AbortSignal,
): Promise<InvestigationListResponse> {
  return getJson<InvestigationListResponse>(`${BASE}${toQueryString(query)}`, { signal })
}

export function fetchInvestigationStats(signal?: AbortSignal): Promise<InvestigationStats> {
  return getJson<InvestigationStats>(`${BASE}/stats`, { signal })
}

export function fetchInvestigation(id: string, signal?: AbortSignal): Promise<InvestigationDetail> {
  return getJson<InvestigationDetail>(`${BASE}/${encodeURIComponent(id)}`, { signal })
}

export function fetchInvestigationAudit(id: string, signal?: AbortSignal): Promise<AuditEntry[]> {
  return getJson<AuditEntry[]>(`${BASE}/${encodeURIComponent(id)}/audit`, { signal })
}

export function createInvestigation(input: InvestigationInput): Promise<InvestigationDetail> {
  return sendJson<InvestigationDetail>('POST', BASE, input)
}

export function updateInvestigation(
  id: string,
  changes: InvestigationUpdate,
): Promise<InvestigationDetail> {
  return sendJson<InvestigationDetail>('PATCH', `${BASE}/${encodeURIComponent(id)}`, changes)
}

export function archiveInvestigation(id: string): Promise<InvestigationDetail> {
  return sendJson<InvestigationDetail>('POST', `${BASE}/${encodeURIComponent(id)}/archive`)
}

export function restoreInvestigation(id: string): Promise<InvestigationDetail> {
  return sendJson<InvestigationDetail>('POST', `${BASE}/${encodeURIComponent(id)}/restore`)
}

export function deleteInvestigation(id: string, confirmReference: string): Promise<void> {
  const query = new URLSearchParams({ confirm_reference: confirmReference })
  return sendJson<void>('DELETE', `${BASE}/${encodeURIComponent(id)}?${query.toString()}`)
}
