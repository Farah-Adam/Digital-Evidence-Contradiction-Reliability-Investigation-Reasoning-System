import { useOutletContext } from 'react-router'

import type { InvestigationDetail } from '../../types/investigation'

export const CASE_TABS: { label: string; path: string }[] = [
  { label: 'Overview', path: '' },
  { label: 'Evidence', path: 'evidence' },
  { label: 'Events', path: 'events' },
  { label: 'Findings', path: 'findings' },
  { label: 'Hypotheses', path: 'hypotheses' },
  { label: 'Notes', path: 'notes' },
  { label: 'Reports', path: 'reports' },
]

export function useCase(): InvestigationDetail {
  return useOutletContext<InvestigationDetail>()
}
