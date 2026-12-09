import type { StatusTone } from '../../components/StatusBadge'
import type { FindingPriority, FindingStatus, FindingType, RelationshipType } from '../../types/analysis'

export const FINDING_STATUS_META: Record<FindingStatus, { label: string; tone: StatusTone; icon: string }> = {
  unresolved: { label: 'Unresolved', tone: 'warning', icon: '○' },
  under_investigation: { label: 'Under investigation', tone: 'primary', icon: '▸' },
  explained: { label: 'Explained', tone: 'ok', icon: '✓' },
  confirmed_conflict: { label: 'Confirmed conflict (investigator)', tone: 'critical', icon: '!' },
  dismissed: { label: 'Dismissed', tone: 'neutral', icon: '–' },
  insufficient_evidence: { label: 'Insufficient evidence', tone: 'neutral', icon: '?' },
}

export const FINDING_TYPE_LABELS: Record<FindingType, string> = {
  temporal_ordering_conflict: 'Temporal ordering conflict',
  temporal_ordering_indeterminate: 'Ordering indeterminate',
  attribute_conflict: 'Attribute conflict',
  evidence_dependency: 'Evidence dependency',
  unsupported_claim: 'Unsupported claim / needs evidence',
}

export const PRIORITY_META: Record<FindingPriority, { label: string; tone: StatusTone; icon: string }> = {
  high: { label: 'Review first', tone: 'critical', icon: '↑' },
  medium: { label: 'Review', tone: 'warning', icon: '–' },
  low: { label: 'Informational', tone: 'neutral', icon: '↓' },
}

export const RELATIONSHIP_LABELS: Record<RelationshipType, string> = {
  duplicate_of: 'is a duplicate of',
  derived_from: 'is derived from',
  shared_source: 'shares a source with',
  dependent_on: 'depends on',
}

export const DIMENSION_LABELS: Record<string, string> = {
  provenance: 'Provenance',
  integrity: 'Integrity',
  completeness: 'Completeness',
  timestamp_quality: 'Timestamp quality',
  context: 'Context',
  corroboration: 'Corroboration',
}

export function levelLabel(value: string): string {
  return value.replace(/_/g, ' ')
}

export const LEVEL_TONE: Record<string, StatusTone> = {
  documented: 'ok',
  verified: 'ok',
  complete: 'ok',
  known: 'ok',
  sufficient: 'ok',
  independent: 'ok',
  partial: 'warning',
  uncertain: 'warning',
  limited: 'warning',
  possibly_dependent: 'warning',
  not_verified: 'critical',
  none: 'critical',
  unknown: 'neutral',
}
