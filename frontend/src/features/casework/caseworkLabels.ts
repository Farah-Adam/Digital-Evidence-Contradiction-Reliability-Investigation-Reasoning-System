import type { StatusTone } from '../../components/StatusBadge'
import type { HypothesisStatus, LinkRole, NoteKind, SupportStatus } from '../../types/casework'

export const HYPOTHESIS_STATUS_META: Record<HypothesisStatus, { label: string; tone: StatusTone; icon: string }> = {
  open: { label: 'Open', tone: 'neutral', icon: '○' },
  under_evaluation: { label: 'Under evaluation', tone: 'primary', icon: '▸' },
  investigator_supported: { label: 'Supported (investigator assessment)', tone: 'ok', icon: '✓' },
  investigator_not_supported: { label: 'Not supported (investigator assessment)', tone: 'critical', icon: '✕' },
  inconclusive: { label: 'Inconclusive', tone: 'warning', icon: '?' },
}

export const SUPPORT_META: Record<SupportStatus, { label: string; tone: StatusTone; icon: string }> = {
  needs_evidence: { label: 'Needs evidence', tone: 'warning', icon: '!' },
  single_source: { label: 'Single source', tone: 'neutral', icon: '1' },
  dependent_sources_only: { label: 'Dependent sources only', tone: 'warning', icon: '≈' },
  multiple_independent_sources: { label: 'Independent sources', tone: 'ok', icon: '✓' },
}

export const ROLE_META: Record<LinkRole, { label: string; tone: StatusTone }> = {
  supporting: { label: 'Supporting', tone: 'ok' },
  contradicting: { label: 'Contradicting', tone: 'critical' },
  limiting: { label: 'Limiting / uncertain', tone: 'warning' },
  contextual: { label: 'Contextual', tone: 'neutral' },
}

export const NOTE_META: Record<NoteKind, { label: string; tone: StatusTone }> = {
  observation: { label: 'Observation', tone: 'neutral' },
  question: { label: 'Open question', tone: 'warning' },
  decision: { label: 'Decision', tone: 'primary' },
  conclusion: { label: 'Investigator conclusion', tone: 'ok' },
}
