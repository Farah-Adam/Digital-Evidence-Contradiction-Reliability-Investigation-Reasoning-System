/** Mirrors backend CaseSummary. Optional fields arrive with later phases. */
export interface CaseSummary {
  evidence_count: number
  event_count: number
  evidence_failed: number
  evidence_with_warnings: number
  integrity_problems: number
  findings_unresolved?: number
  findings_total?: number
  hypothesis_count?: number
  note_count?: number
  report_count?: number
}
