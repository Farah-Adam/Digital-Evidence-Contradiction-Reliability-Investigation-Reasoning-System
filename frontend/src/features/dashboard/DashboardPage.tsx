import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'

import {
  ArrowRightIcon,
  FolderIcon,
  PlusIcon,
  ShieldIcon,
  UploadIcon,
  SearchIcon,
  FileTextIcon,
} from '../../components/Icons'
import { Panel } from '../../components/Panel'
import { buttonPrimary, buttonSecondary } from '../../components/styles'
import { fetchInvestigationStats, listInvestigations } from '../../services/investigations'
import { useCurrentUser } from '../auth/useCurrentUser'
import { InvestigationStatusBadge, PriorityBadge } from '../investigations/Badges'
import { formatUtc, TYPE_LABELS } from '../investigations/labels'

function WelcomeBanner() {
  const { data: user } = useCurrentUser()
  return (
    <div className="relative overflow-hidden rounded-2xl border border-primary/20 bg-primary/5 p-8">
      <div className="absolute -right-8 -top-8 h-40 w-40 rounded-full bg-primary/5" />
      <div className="absolute -right-4 bottom-0 h-24 w-24 rounded-full bg-primary/5" />
      <div className="relative">
        <p className="text-sm font-medium text-primary">Welcome back</p>
        <h1 className="mt-1 text-2xl font-bold text-ink">
          {user ? user.display_name : 'Investigator'}
        </h1>
        <p className="mt-2 max-w-lg text-sm leading-relaxed text-ink-muted">
          DCRIS helps you analyze digital evidence, detect contradictions, and build traceable
          investigation reports.
        </p>
        <div className="mt-5 flex flex-wrap gap-3">
          <Link to="/investigations/new" className={buttonPrimary}>
            <PlusIcon size={16} /> New investigation
          </Link>
          <Link to="/investigations" className={buttonSecondary}>
            <FolderIcon size={16} /> View all cases
          </Link>
        </div>
      </div>
    </div>
  )
}

function QuickStats() {
  const stats = useQuery({
    queryKey: ['investigations', 'stats'],
    queryFn: ({ signal }) => fetchInvestigationStats(signal),
  })
  if (stats.isError || !stats.data) return null
  const data = stats.data

  const tiles = [
    { label: 'Active cases', value: data.total_active, icon: FolderIcon, to: '/investigations', accent: 'border-primary/20 [&_.icon]:bg-primary/10 [&_.icon]:text-primary' },
    { label: 'In progress', value: data.by_status.in_progress ?? 0, icon: SearchIcon, to: '/investigations?status=in_progress', accent: 'border-kind-automated/20 [&_.icon]:bg-kind-automated/10 [&_.icon]:text-kind-automated' },
    { label: 'On hold', value: data.by_status.on_hold ?? 0, icon: ShieldIcon, to: '/investigations?status=on_hold', accent: 'border-warning/20 [&_.icon]:bg-warning/10 [&_.icon]:text-warning' },
  ]

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
      {tiles.map((tile) => (
        <Link
          key={tile.label}
          to={tile.to}
          className={`group flex items-center gap-4 rounded-xl border bg-surface-1 p-5 shadow-sm transition-all hover:shadow-md ${tile.accent}`}
        >
          <div className="icon rounded-xl p-3 transition-transform group-hover:scale-110">
            <tile.icon size={22} />
          </div>
          <div>
            <p className="font-mono text-3xl font-bold text-ink">{tile.value}</p>
            <p className="text-sm text-ink-muted">{tile.label}</p>
          </div>
        </Link>
      ))}
    </div>
  )
}

function RecentCases() {
  const list = useQuery({
    queryKey: ['investigations', 'list', { limit: 5 }],
    queryFn: ({ signal }) => listInvestigations({ limit: 5 }, signal),
  })

  if (list.isPending) {
    return (
      <Panel title="Recent investigations">
        <p className="text-sm text-ink-muted">Loading...</p>
      </Panel>
    )
  }

  if (list.isError || !list.data?.items.length) {
    return (
      <Panel title="Recent investigations">
        <div className="py-10 text-center">
          <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-surface-2">
            <FolderIcon size={32} className="text-ink-faint" />
          </div>
          <p className="mt-4 text-sm font-medium text-ink">No investigations yet</p>
          <p className="mt-1 text-xs text-ink-faint">
            Create your first investigation to get started.
          </p>
          <Link to="/investigations/new" className={`${buttonPrimary} mt-5`}>
            <PlusIcon size={16} /> Create investigation
          </Link>
        </div>
      </Panel>
    )
  }

  return (
    <Panel
      title="Recent investigations"
      actions={
        <Link
          to="/investigations"
          className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
        >
          View all <ArrowRightIcon size={14} />
        </Link>
      }
    >
      <ul className="divide-y divide-line">
        {list.data.items.map((item) => (
          <li key={item.id} className="py-3 first:pt-0 last:pb-0">
            <Link
              to={`/investigations/${item.id}`}
              className="group -mx-4 block rounded-lg px-4 py-2 transition-all hover:bg-surface-2"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="font-medium text-ink transition-colors group-hover:text-primary">
                    {item.title}
                  </p>
                  <p className="mt-0.5 text-xs text-ink-faint">
                    {TYPE_LABELS[item.investigation_type]} · {item.case_reference} ·{' '}
                    {formatUtc(item.updated_at)}
                  </p>
                </div>
                <div className="flex shrink-0 gap-2">
                  <InvestigationStatusBadge status={item.status} />
                  <PriorityBadge priority={item.priority} />
                </div>
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </Panel>
  )
}

function WorkflowGuide() {
  const steps = [
    {
      icon: PlusIcon,
      title: 'Create a case',
      description: 'Start a new investigation with a title and description.',
    },
    {
      icon: UploadIcon,
      title: 'Upload evidence',
      description: 'Add CSV, JSON, or TXT files. Originals are hashed and stored safely.',
    },
    {
      icon: SearchIcon,
      title: 'Analyze findings',
      description: 'Run analysis to detect contradictions and review the results.',
    },
    {
      icon: FileTextIcon,
      title: 'Generate report',
      description: 'Create a traceable report linking evidence to your conclusions.',
    },
  ]

  return (
    <Panel title="How it works" description="Follow these steps for each investigation.">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {steps.map((step, i) => (
          <div key={step.title} className="rounded-lg border border-line bg-surface-0/50 p-4">
            <div className="mb-3 flex h-9 w-9 items-center justify-center rounded-lg bg-primary/10 text-sm font-bold text-primary">
              {i + 1}
            </div>
            <p className="text-sm font-semibold text-ink">{step.title}</p>
            <p className="mt-1 text-xs leading-relaxed text-ink-muted">{step.description}</p>
          </div>
        ))}
      </div>
    </Panel>
  )
}

export function DashboardPage() {
  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <WelcomeBanner />
      <QuickStats />
      <RecentCases />
      <WorkflowGuide />
    </div>
  )
}
