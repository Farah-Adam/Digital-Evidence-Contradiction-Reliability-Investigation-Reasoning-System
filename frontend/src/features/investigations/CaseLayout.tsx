import { useQuery } from '@tanstack/react-query'
import { Link, NavLink, Outlet, useParams } from 'react-router'

import { ErrorNotice } from '../../components/ErrorNotice'
import {
  ActivityIcon,
  BarChartIcon,
  ClipboardIcon,
  EyeIcon,
  FileTextIcon,
  LightbulbIcon,
  ShieldIcon,
  StickyNoteIcon,
} from '../../components/Icons'
import { Panel } from '../../components/Panel'
import { buttonSecondary } from '../../components/styles'
import { ApiError, errorMessage } from '../../services/api'
import { fetchInvestigation } from '../../services/investigations'
import { caseDetailKey } from '../queryKeys'
import { ArchivedBadge, InvestigationStatusBadge, PriorityBadge } from './Badges'

const CASE_TABS: {
  label: string
  path: string
  icon: React.ComponentType<{ size?: number; className?: string }>
}[] = [
  { label: 'Overview', path: '', icon: EyeIcon },
  { label: 'Evidence', path: 'evidence', icon: ShieldIcon },
  { label: 'Events', path: 'events', icon: ActivityIcon },
  { label: 'Findings', path: 'findings', icon: BarChartIcon },
  { label: 'Hypotheses', path: 'hypotheses', icon: LightbulbIcon },
  { label: 'Notes', path: 'notes', icon: StickyNoteIcon },
  { label: 'Reports', path: 'reports', icon: FileTextIcon },
]

export function CaseLayout() {
  const { investigationId = '' } = useParams()
  const investigation = useQuery({
    queryKey: caseDetailKey(investigationId),
    queryFn: ({ signal }) => fetchInvestigation(investigationId, signal),
  })

  if (investigation.isPending) {
    return <p className="text-sm text-ink-muted">Loading investigation...</p>
  }
  if (investigation.isError) {
    const notFound =
      investigation.error instanceof ApiError &&
      (investigation.error.status === 404 || investigation.error.status === 422)
    return (
      <div className="mx-auto max-w-3xl space-y-4">
        {notFound ? (
          <Panel title="Investigation not found">
            <div className="py-8 text-center">
              <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-surface-2">
                <ClipboardIcon size={32} className="text-ink-faint" />
              </div>
              <p className="mt-4 text-sm text-ink-muted">
                It does not exist, was deleted, or you do not have access to it.
              </p>
            </div>
          </Panel>
        ) : (
          <ErrorNotice title="Could not load investigation" message={errorMessage(investigation.error)} />
        )}
        <Link to="/investigations" className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
          Back to investigations
        </Link>
      </div>
    )
  }

  const data = investigation.data
  const base = `/investigations/${data.id}`
  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div>
        <nav aria-label="Breadcrumb" className="text-xs text-ink-faint">
          <Link to="/investigations" className="font-medium text-primary hover:underline">
            Investigations
          </Link>{' '}
          / <span className="font-mono">{data.case_reference}</span>
        </nav>
        <div className="mt-3 flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h1 className="break-words text-2xl font-bold text-ink">{data.title}</h1>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs text-ink-faint">{data.case_reference}</span>
              <InvestigationStatusBadge status={data.status} />
              <PriorityBadge priority={data.priority} />
              {data.is_archived ? <ArchivedBadge /> : null}
            </div>
          </div>
          {data.permissions.can_edit ? (
            <Link to={`${base}/edit`} className={buttonSecondary}>
              Edit details
            </Link>
          ) : null}
        </div>
      </div>

      <nav aria-label="Case sections" className="-mx-4 overflow-x-auto border-b border-line px-4">
        <ul className="flex gap-1">
          {CASE_TABS.map((tab) => (
            <li key={tab.label}>
              <NavLink
                to={tab.path ? `${base}/${tab.path}` : base}
                end={!tab.path}
                className={({ isActive }) =>
                  `flex items-center gap-1.5 whitespace-nowrap border-b-2 px-3.5 py-3 text-sm transition-colors ${
                    isActive
                      ? 'border-primary text-primary font-semibold'
                      : 'border-transparent text-ink-muted hover:text-ink hover:border-line-strong'
                  }`
                }
              >
                <tab.icon size={15} />
                {tab.label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>

      <Outlet context={data} />
    </div>
  )
}
