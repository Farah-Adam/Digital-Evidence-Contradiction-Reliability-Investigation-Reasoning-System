/** Mirrors backend/app/schemas/casework.py. */
import type { UserSummary } from './investigation'

export const HYPOTHESIS_STATUSES = [
  'open',
  'under_evaluation',
  'investigator_supported',
  'investigator_not_supported',
  'inconclusive',
] as const
export type HypothesisStatus = (typeof HYPOTHESIS_STATUSES)[number]

export const LINK_ROLES = ['supporting', 'contradicting', 'limiting', 'contextual'] as const
export type LinkRole = (typeof LINK_ROLES)[number]
export type LinkTarget = 'evidence' | 'event' | 'finding'

export type SupportStatus =
  | 'needs_evidence'
  | 'single_source'
  | 'dependent_sources_only'
  | 'multiple_independent_sources'

export interface HypothesisListItem {
  id: string
  hypothesis_reference: string
  title: string
  status: HypothesisStatus
  updated_at: string
  updated_by: UserSummary
  support_status: SupportStatus
  supporting_links: number
  contradicting_links: number
}

export interface HypothesisLink {
  id: string
  role: LinkRole
  target_type: LinkTarget
  target_id: string
  target_label: string
  target_detail: string
  evidence_ids: string[]
  rationale: string
  created_by: UserSummary
  created_at: string
}

export interface SupportAnalysis {
  status: SupportStatus
  supporting_links: number
  contradicting_links: number
  limiting_links: number
  contextual_links: number
  supporting_evidence_items: number
  independent_supporting_sources: number
  dependency_warnings: string[]
  explanation: string
}

export interface HypothesisRevision {
  id: string
  snapshot: Record<string, unknown>
  changed_fields: string[]
  note: string
  changed_by: UserSummary
  changed_at: string
}

export interface HypothesisDetail {
  id: string
  hypothesis_reference: string
  title: string
  status: HypothesisStatus
  updated_at: string
  updated_by: UserSummary
  description: string
  alternative_explanations: string
  assessment: string
  created_by: UserSummary
  created_at: string
  links: HypothesisLink[]
  support: SupportAnalysis
  revisions: HypothesisRevision[]
  notice: string
}

export interface HypothesisUpdate {
  title?: string
  description?: string
  alternative_explanations?: string
  assessment?: string
  status?: HypothesisStatus
  revision_note?: string
}

export const NOTE_KINDS = ['observation', 'question', 'decision', 'conclusion'] as const
export type NoteKind = (typeof NOTE_KINDS)[number]

export interface Note {
  id: string
  kind: NoteKind
  body: string
  hypothesis_id: string | null
  author: UserSummary
  created_at: string
}

export interface Report {
  id: string
  version: number
  report_reference: string
  generator_version: string
  sha256: string
  size_bytes: number
  contents_summary: Record<string, number | boolean>
  generated_by: UserSummary
  generated_at: string
}
