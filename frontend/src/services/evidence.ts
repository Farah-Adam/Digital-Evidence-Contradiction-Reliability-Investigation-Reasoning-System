import type {
  EventDetail,
  EventListResponse,
  EventQuery,
  EvidenceDetail,
  EvidenceIntake,
  EvidenceMetadataUpdate,
  EvidencePreview,
  EvidenceSummary,
  IntegrityCheckResult,
} from '../types/evidence'
import { getJson, sendFile, sendJson } from './api'

const enc = encodeURIComponent

export const SUPPORTED_EXTENSIONS = ['.csv', '.json', '.txt'] as const
export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024

export function listEvidence(caseId: string, signal?: AbortSignal): Promise<EvidenceSummary[]> {
  return getJson<EvidenceSummary[]>(`/investigations/${enc(caseId)}/evidence`, { signal })
}

export function uploadEvidence(caseId: string, file: File, intake: EvidenceIntake): Promise<EvidenceDetail> {
  const params = new URLSearchParams({ filename: file.name, source_type: intake.source_type })
  if (intake.description.trim()) params.set('description', intake.description.trim())
  if (intake.provenance_notes.trim()) params.set('provenance_notes', intake.provenance_notes.trim())
  if (intake.utc_offset.trim()) params.set('utc_offset', intake.utc_offset.trim())
  if (intake.clock_uncertainty_seconds.trim()) {
    params.set('clock_uncertainty_seconds', intake.clock_uncertainty_seconds.trim())
  }
  return sendFile<EvidenceDetail>(`/investigations/${enc(caseId)}/evidence?${params.toString()}`, file)
}

export function fetchEvidence(id: string, signal?: AbortSignal): Promise<EvidenceDetail> {
  return getJson<EvidenceDetail>(`/evidence/${enc(id)}`, { signal })
}

export function updateEvidence(id: string, changes: EvidenceMetadataUpdate): Promise<EvidenceDetail> {
  return sendJson<EvidenceDetail>('PATCH', `/evidence/${enc(id)}`, changes)
}

export function verifyEvidence(id: string): Promise<IntegrityCheckResult> {
  return sendJson<IntegrityCheckResult>('POST', `/evidence/${enc(id)}/verify`)
}

export function reprocessEvidence(id: string): Promise<EvidenceDetail> {
  return sendJson<EvidenceDetail>('POST', `/evidence/${enc(id)}/process`)
}

export function fetchEvidencePreview(id: string, signal?: AbortSignal): Promise<EvidencePreview> {
  return getJson<EvidencePreview>(`/evidence/${enc(id)}/preview`, { signal })
}

export function evidenceDownloadUrl(id: string): string {
  return `/api/evidence/${enc(id)}/download`
}

export function listEvents(caseId: string, query: EventQuery, signal?: AbortSignal): Promise<EventListResponse> {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== '') params.set(key, String(value))
  }
  const qs = params.toString()
  return getJson<EventListResponse>(`/investigations/${enc(caseId)}/events${qs ? `?${qs}` : ''}`, { signal })
}

export function fetchEvent(id: string, signal?: AbortSignal): Promise<EventDetail> {
  return getJson<EventDetail>(`/events/${enc(id)}`, { signal })
}
