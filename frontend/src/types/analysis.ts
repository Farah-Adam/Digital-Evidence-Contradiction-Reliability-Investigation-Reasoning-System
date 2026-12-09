/** Mirrors backend/app/schemas/analysis.py. */
import type { UserSummary } from './investigation'

export const FINDING_STATUSES = [
  'unresolved',
  'under_investigation',
  'explained',
  'confirmed_conflict',
  'dismissed',
  'insufficient_evidence',
] as const
export type FindingStatus = (typeof FINDING_STATUSES)[number]
export const STATUSES_REQUIRING_NOTE: FindingStatus[] = [
  'explained',
  'confirmed_conflict',
  'dismissed',
  'insufficient_evidence',
]

export const FINDING_TYPES = [
  'temporal_ordering_conflict',
  'temporal_ordering_indeterminate',
  'attribute_conflict',
  'evidence_dependency',
  'unsupported_claim',
] as const
export type FindingType = (typeof FINDING_TYPES)[number]
export type FindingPriority = 'high' | 'medium' | 'low'

export interface AnalysisRun {
  id: string
  sequence_number: number
  started_by: UserSummary
  started_at: string
  completed_at: string
  rule_versions: Record<string, string>
  event_count: number
  summary: {
    candidates?: number
    new_findings?: number
    refreshed_findings?: number
    no_longer_detected?: number
    by_type?: Record<string, number>
    r1_pair_classification?: Record<string, Record<string, number>>
    dependency_links?: number
  }
}

export interface FindingSummary {
  id: string
  finding_reference: string
  rule_id: string
  rule_version: string
  definition_id: string
  finding_type: FindingType
  priority: FindingPriority
  title: string
  status: FindingStatus
  still_detected: boolean
  evidence_ids: string[]
  created_at: string
  updated_at: string
  reviewed_by: UserSummary | null
  reviewed_at: string | null
}

export interface FindingEventRef {
  id: string
  evidence_id: string
  evidence_reference: string
  evidence_filename: string
  source_record_ref: string
  raw_record: string
  event_type: string | null
  timestamp_original: string | null
  timestamp_utc: string | null
  ts_earliest: string | null
  ts_latest: string | null
  timezone_basis: string
  timezone_assumption: string | null
  clock_uncertainty_seconds: number | null
  actor: string | null
  device: string | null
  source_ip: string | null
  target: string | null
  session_id: string | null
  correlation_id: string | null
}

export interface FindingReview {
  id: string
  from_status: FindingStatus | null
  to_status: FindingStatus | null
  note: string
  reviewer: UserSummary
  created_at: string
}

export interface FindingDetail extends FindingSummary {
  explanation: string
  observed: Record<string, unknown>
  event_ids: string[]
  hypothesis_id: string | null
  limitations: string[]
  uncertainty: string
  possible_explanations: string[]
  resolution_note: string | null
  first_detected_run_id: string
  last_detected_run_id: string
  events: FindingEventRef[]
  evidence: { id: string; evidence_reference: string; original_filename: string; sha256: string }[]
  reviews: FindingReview[]
  missing_event_ids: string[]
  automated_notice: string
}

export interface FindingListResponse {
  items: FindingSummary[]
  total: number
}

export const RELATIONSHIP_TYPES = ['duplicate_of', 'derived_from', 'shared_source', 'dependent_on'] as const
export type RelationshipType = (typeof RELATIONSHIP_TYPES)[number]

export interface Relationship {
  id: string
  investigation_id: string
  source_evidence_id: string
  related_evidence_id: string
  source_reference: string
  related_reference: string
  relationship_type: RelationshipType
  rationale: string
  created_by: UserSummary
  created_at: string
}

export const RELIABILITY_DIMENSIONS = {
  provenance: ['documented', 'partial', 'unknown'],
  integrity: ['verified', 'not_verified', 'unknown'],
  completeness: ['complete', 'partial', 'unknown'],
  timestamp_quality: ['known', 'uncertain', 'unknown'],
  context: ['sufficient', 'limited', 'unknown'],
  corroboration: ['independent', 'possibly_dependent', 'none', 'unknown'],
} as const
export type ReliabilityDimension = keyof typeof RELIABILITY_DIMENSIONS

export interface ReliabilityAssessment {
  id: string
  evidence_id: string
  provenance: string
  integrity: string
  completeness: string
  timestamp_quality: string
  context: string
  corroboration: string
  reasons: Record<ReliabilityDimension, string>
  limitations: string
  assessed_by: UserSummary
  assessed_at: string
}

export interface ReliabilityOverview {
  evidence_id: string
  current: ReliabilityAssessment | null
  history: ReliabilityAssessment[]
}

export interface ReliabilitySuggestion {
  evidence_id: string
  dimensions: Record<ReliabilityDimension, { suggested: string; basis: string }>
  dependency_links: Relationship[]
  notice: string
}

export interface RuleInfo {
  id: string
  name: string
  version: string
  description: string
  required_input: string
  comparison_method: string
  conditions: string[]
  output: string
  limitations: string[]
  definitions: { id: string; title: string; rationale?: string }[]
}
