/** Mirrors backend/app/schemas/evidence.py. */
import type { UserSummary } from './investigation'

export const SOURCE_TYPES = [
  'cloud_audit',
  'authentication_log',
  'endpoint_log',
  'browser_history',
  'network_log',
  'email',
  'application_log',
  'other',
] as const
export type SourceType = (typeof SOURCE_TYPES)[number]

export type ProcessingStatus = 'stored' | 'processed' | 'processed_with_warnings' | 'failed'
export type IntegrityStatus = 'verified' | 'mismatch' | 'unavailable'
export type TimezoneBasis = 'explicit_offset' | 'declared_offset' | 'unknown' | 'missing' | 'unparseable'

export interface EvidenceSummary {
  id: string
  investigation_id: string
  evidence_reference: string
  original_filename: string
  source_type: SourceType
  size_bytes: number
  sha256: string
  integrity_status: IntegrityStatus
  processing_status: ProcessingStatus
  event_count: number
  warning_count: number
  uploaded_by: UserSummary
  uploaded_at: string
}

export interface EvidenceDetail extends EvidenceSummary {
  file_extension: string
  declared_media_type: string | null
  description: string
  provenance_notes: string
  declared_utc_offset: string | null
  clock_uncertainty_seconds: number | null
  last_verified_at: string
  parser_name: string | null
  parser_version: string | null
  processed_at: string | null
  rejected_record_count: number
  parse_warnings: string[]
  parse_error: string | null
  storage_area: string
}

export interface EvidenceIntake {
  source_type: SourceType
  description: string
  provenance_notes: string
  utc_offset: string
  /** Empty string means unknown (never treated as zero). */
  clock_uncertainty_seconds: string
}

export interface EvidenceMetadataUpdate {
  description?: string
  provenance_notes?: string
  utc_offset?: string | null
  clock_uncertainty_seconds?: number | null
}

export interface IntegrityCheckResult {
  evidence_id: string
  status: IntegrityStatus
  expected_sha256: string
  computed_sha256: string | null
  checked_at: string
}

export interface EvidencePreview {
  text: string
  truncated: boolean
  total_bytes: number
}

export interface EventSummary {
  id: string
  evidence_id: string
  record_index: number
  source_record_ref: string
  event_type: string | null
  timestamp_original: string | null
  timestamp_utc: string | null
  ts_earliest: string | null
  ts_latest: string | null
  timezone_basis: TimezoneBasis
  precision_seconds: number | null
  clock_uncertainty_seconds: number | null
  actor: string | null
  device: string | null
  source_ip: string | null
  target: string | null
  session_id: string | null
  correlation_id: string | null
  warning_count: number
}

export interface EventDetail extends EventSummary {
  investigation_id: string
  raw_record: string
  timezone_assumption: string | null
  timestamp_quality: 'known' | 'uncertain' | 'unknown'
  attributes: Record<string, unknown>
  warnings: string[]
  parser_version: string
  created_at: string
  evidence_reference: string
  evidence_filename: string
  evidence_source_type: SourceType
}

export interface EventListResponse {
  items: EventSummary[]
  total: number
  limit: number
  offset: number
}

export interface EventQuery {
  evidence_id?: string
  event_type?: string
  timezone_basis?: string
  q?: string
  limit?: number
  offset?: number
}
