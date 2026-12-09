import type {
  AnalysisRun,
  FindingDetail,
  FindingListResponse,
  FindingStatus,
  Relationship,
  RelationshipType,
  ReliabilityAssessment,
  ReliabilityDimension,
  ReliabilityOverview,
  ReliabilitySuggestion,
  RuleInfo,
} from '../types/analysis'
import { getJson, sendJson } from './api'

const enc = encodeURIComponent

export function fetchRules(signal?: AbortSignal): Promise<RuleInfo[]> {
  return getJson<RuleInfo[]>('/analysis/rules', { signal })
}

export function runAnalysis(caseId: string): Promise<AnalysisRun> {
  return sendJson<AnalysisRun>('POST', `/investigations/${enc(caseId)}/analysis`)
}

export function listRuns(caseId: string, signal?: AbortSignal): Promise<AnalysisRun[]> {
  return getJson<AnalysisRun[]>(`/investigations/${enc(caseId)}/analysis/runs`, { signal })
}

export interface FindingQuery {
  status?: string
  finding_type?: string
  priority?: string
  evidence_id?: string
  include_retired?: boolean
  q?: string
}

export function listFindings(caseId: string, query: FindingQuery, signal?: AbortSignal): Promise<FindingListResponse> {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== '') params.set(key, String(value))
  }
  const qs = params.toString()
  return getJson<FindingListResponse>(`/investigations/${enc(caseId)}/findings${qs ? `?${qs}` : ''}`, { signal })
}

export function fetchFinding(id: string, signal?: AbortSignal): Promise<FindingDetail> {
  return getJson<FindingDetail>(`/findings/${enc(id)}`, { signal })
}

export function reviewFinding(id: string, status: FindingStatus | null, note: string): Promise<FindingDetail> {
  return sendJson<FindingDetail>('POST', `/findings/${enc(id)}/reviews`, status ? { status, note } : { note })
}

export function listRelationships(caseId: string, evidenceId?: string, signal?: AbortSignal): Promise<Relationship[]> {
  const qs = evidenceId ? `?evidence_id=${enc(evidenceId)}` : ''
  return getJson<Relationship[]>(`/investigations/${enc(caseId)}/evidence-relationships${qs}`, { signal })
}

export function createRelationship(
  caseId: string,
  body: { source_evidence_id: string; related_evidence_id: string; relationship_type: RelationshipType; rationale: string },
): Promise<Relationship> {
  return sendJson<Relationship>('POST', `/investigations/${enc(caseId)}/evidence-relationships`, body)
}

export function deleteRelationship(id: string): Promise<void> {
  return sendJson<void>('DELETE', `/evidence-relationships/${enc(id)}`)
}

export function fetchReliability(evidenceId: string, signal?: AbortSignal): Promise<ReliabilityOverview> {
  return getJson<ReliabilityOverview>(`/evidence/${enc(evidenceId)}/reliability`, { signal })
}

export function fetchReliabilitySuggestion(evidenceId: string, signal?: AbortSignal): Promise<ReliabilitySuggestion> {
  return getJson<ReliabilitySuggestion>(`/evidence/${enc(evidenceId)}/reliability/suggestion`, { signal })
}

export type AssessmentInput = Record<ReliabilityDimension, string> & {
  reasons: Record<ReliabilityDimension, string>
  limitations: string
}

export function createAssessment(evidenceId: string, body: AssessmentInput): Promise<ReliabilityAssessment> {
  return sendJson<ReliabilityAssessment>('POST', `/evidence/${enc(evidenceId)}/reliability`, body)
}
