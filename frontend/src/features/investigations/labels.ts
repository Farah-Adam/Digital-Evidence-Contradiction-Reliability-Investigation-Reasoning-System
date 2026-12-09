import type { StatusTone } from '../../components/StatusBadge'
import type {
  InvestigationPriority,
  InvestigationStatus,
  InvestigationType,
} from '../../types/investigation'

export const STATUS_META: Record<InvestigationStatus, { label: string; tone: StatusTone; icon: string }> = {
  open: { label: 'Open', tone: 'neutral', icon: '○' },
  in_progress: { label: 'In progress', tone: 'primary', icon: '▸' },
  on_hold: { label: 'On hold', tone: 'warning', icon: '‖' },
  closed: { label: 'Closed', tone: 'neutral', icon: '■' },
}

export const PRIORITY_META: Record<
  InvestigationPriority,
  { label: string; tone: StatusTone; icon: string }
> = {
  low: { label: 'Low', tone: 'neutral', icon: '↓' },
  medium: { label: 'Medium', tone: 'primary', icon: '–' },
  high: { label: 'High', tone: 'warning', icon: '↑' },
  critical: { label: 'Critical', tone: 'critical', icon: '‼' },
}

export const TYPE_LABELS: Record<InvestigationType, string> = {
  unauthorized_access: 'Unauthorized access',
  data_exfiltration: 'Data exfiltration',
  account_compromise: 'Account compromise',
  malware: 'Malware',
  insider_threat: 'Insider threat',
  fraud: 'Fraud',
  policy_violation: 'Policy violation',
  other: 'Other',
}

/** Verb-style labels for the status-change buttons. */
export function transitionLabel(from: InvestigationStatus, to: InvestigationStatus): string {
  if (from === 'closed' && to === 'in_progress') return 'Reopen'
  switch (to) {
    case 'in_progress':
      return from === 'on_hold' ? 'Resume work' : 'Start work'
    case 'on_hold':
      return 'Put on hold'
    case 'closed':
      return 'Close investigation'
    case 'open':
      return 'Mark open'
  }
}

/** Timestamps are shown in UTC, explicitly labelled, to avoid local-time ambiguity. */
export function formatUtc(iso: string | null): string {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return `${date.toISOString().slice(0, 16).replace('T', ' ')} UTC`
}
