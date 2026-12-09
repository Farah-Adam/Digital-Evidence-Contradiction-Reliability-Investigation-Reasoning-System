import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { Link, useSearchParams } from 'react-router'

import { ErrorNotice } from '../../components/ErrorNotice'
import { FolderIcon, PlusIcon, SearchIcon } from '../../components/Icons'
import { Panel } from '../../components/Panel'
import { buttonPrimary, buttonSecondary, inputBase, labelBase } from '../../components/styles'
import { errorMessage } from '../../services/api'
import { fetchInvestigationStats, listInvestigations } from '../../services/investigations'
import {
  type ArchivedFilter,
  INVESTIGATION_PRIORITIES,
  INVESTIGATION_STATUSES,
  INVESTIGATION_TYPES,
  type InvestigationPriority,
  type InvestigationQuery,
  type InvestigationStatus,
  type InvestigationType,
} from '../../types/investigation'
import { ArchivedBadge, InvestigationStatusBadge, PriorityBadge } from './Badges'
import { formatUtc, PRIORITY_META, STATUS_META, TYPE_LABELS } from './labels'

const PAGE_SIZE = 25
const ARCHIVED_OPTIONS: { value: ArchivedFilter; label: string }[] = [
  { value: 'exclude', label: 'Active only' },
  { value: 'include', label: 'All' },
  { value: 'only', label: 'Archived' },
]

function pick<T extends string>(value: string | null, allowed: readonly T[]): T | undefined {
  return allowed.find((option) => option === value)
}

function useFilters() {
  const [params, setParams] = useSearchParams()
  const query: InvestigationQuery = {
    status: pick<InvestigationStatus>(params.get('status'), INVESTIGATION_STATUSES),
    priority: pick<InvestigationPriority>(params.get('priority'), INVESTIGATION_PRIORITIES),
    investigation_type: pick<InvestigationType>(params.get('type'), INVESTIGATION_TYPES),
    q: params.get('q')?.trim() || undefined,
    archived: pick<ArchivedFilter>(params.get('archived'), ['exclude', 'include', 'only']),
    offset: Math.max(0, Number.parseInt(params.get('offset') ?? '0', 10) || 0),
    limit: PAGE_SIZE,
  }

  function update(changes: Record<string, string | undefined>) {
    setParams((current) => {
      const nextParams = new URLSearchParams(current)
      for (const [key, value] of Object.entries(changes)) {
        if (value) nextParams.set(key, value)
        else nextParams.delete(key)
      }
      if (!('offset' in changes)) nextParams.delete('offset')
      return nextParams
    })
  }

  return { query, update, hasFilters: [...params.keys()].some((k) => k !== 'offset') }
}

const STAT_COLORS = ['border-primary/20', 'border-kind-automated/20', 'border-success/20', 'border-critical/20']

function StatsRow() {
  const stats = useQuery({
    queryKey: ['investigations', 'stats'],
    queryFn: ({ signal }) => fetchInvestigationStats(signal),
  })
  if (stats.isError || !stats.data) return null
  const data = stats.data

  const tiles = [
    { label: 'Active investigations', value: data.total_active, to: '/investigations' },
    { label: STATUS_META.in_progress.label, value: data.by_status.in_progress, to: '/investigations?status=in_progress' },
    { label: STATUS_META.open.label, value: data.by_status.open, to: '/investigations?status=open' },
    { label: `${PRIORITY_META.critical.label} priority`, value: data.by_priority.critical, to: '/investigations?priority=critical' },
  ]

  return (
    <ul aria-label="Investigation summary" className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {tiles.map((tile, i) => (
        <li key={tile.label}>
          <Link
            to={tile.to}
            className={`block rounded-xl border ${STAT_COLORS[i]} bg-surface-1 px-4 py-4 shadow-sm transition-all hover:shadow-md`}
          >
            <p className="font-mono text-2xl font-bold text-ink">{tile.value ?? 0}</p>
            <p className="mt-0.5 text-xs text-ink-muted">{tile.label}</p>
          </Link>
        </li>
      ))}
    </ul>
  )
}

function FilterBar({ filters }: { filters: ReturnType<typeof useFilters> }) {
  const { query, update, hasFilters } = filters
  const [search, setSearch] = useState(query.q ?? '')

  function onSearch(event: FormEvent) {
    event.preventDefault()
    update({ q: search.trim() || undefined })
  }

  const selectClass = `${inputBase} py-2`
  return (
    <div className="space-y-3">
      <div className="grid gap-3 md:grid-cols-[minmax(0,2fr)_repeat(4,minmax(0,1fr))]">
        <form role="search" onSubmit={onSearch} className="space-y-1">
          <label htmlFor="filter-q" className={labelBase}>Search</label>
          <div className="flex gap-2">
            <div className="relative flex-1">
              <SearchIcon size={15} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-ink-faint" />
              <input
                id="filter-q"
                type="search"
                value={search}
                maxLength={200}
                placeholder="Search cases..."
                onChange={(e) => setSearch(e.target.value)}
                className={`${inputBase} pl-8`}
              />
            </div>
            <button type="submit" className={buttonSecondary}>Search</button>
          </div>
        </form>

        <div className="space-y-1">
          <label htmlFor="filter-status" className={labelBase}>Status</label>
          <select
            id="filter-status"
            value={query.status ?? ''}
            onChange={(e) => update({ status: e.target.value || undefined })}
            className={selectClass}
          >
            <option value="">All statuses</option>
            {INVESTIGATION_STATUSES.map((s) => (
              <option key={s} value={s}>{STATUS_META[s].label}</option>
            ))}
          </select>
        </div>

        <div className="space-y-1">
          <label htmlFor="filter-priority" className={labelBase}>Priority</label>
          <select
            id="filter-priority"
            value={query.priority ?? ''}
            onChange={(e) => update({ priority: e.target.value || undefined })}
            className={selectClass}
          >
            <option value="">All</option>
            {INVESTIGATION_PRIORITIES.map((p) => (
              <option key={p} value={p}>{PRIORITY_META[p].label}</option>
            ))}
          </select>
        </div>

        <div className="space-y-1">
          <label htmlFor="filter-type" className={labelBase}>Type</label>
          <select
            id="filter-type"
            value={query.investigation_type ?? ''}
            onChange={(e) => update({ type: e.target.value || undefined })}
            className={selectClass}
          >
            <option value="">All types</option>
            {INVESTIGATION_TYPES.map((t) => (
              <option key={t} value={t}>{TYPE_LABELS[t]}</option>
            ))}
          </select>
        </div>

        <div className="space-y-1">
          <label htmlFor="filter-archived" className={labelBase}>Archive</label>
          <select
            id="filter-archived"
            value={query.archived ?? 'exclude'}
            onChange={(e) =>
              update({ archived: e.target.value === 'exclude' ? undefined : e.target.value })
            }
            className={selectClass}
          >
            {ARCHIVED_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>{o.label}</option>
            ))}
          </select>
        </div>
      </div>

      {hasFilters ? (
        <button
          type="button"
          className="text-xs font-medium text-primary hover:underline"
          onClick={() => {
            setSearch('')
            update({ q: undefined, status: undefined, priority: undefined, type: undefined, archived: undefined })
          }}
        >
          Clear all filters
        </button>
      ) : null}
    </div>
  )
}

export function InvestigationsPage() {
  const filters = useFilters()
  const { query, update, hasFilters } = filters
  const list = useQuery({
    queryKey: ['investigations', 'list', query],
    queryFn: ({ signal }) => listInvestigations(query, signal),
    placeholderData: keepPreviousData,
  })

  const offset = query.offset ?? 0
  const total = list.data?.total ?? 0
  const items = list.data?.items ?? []

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-ink">Investigations</h1>
          <p className="mt-1 text-sm text-ink-muted">
            Manage your forensic investigation cases.
          </p>
        </div>
        <Link to="/investigations/new" className={buttonPrimary}>
          <PlusIcon size={16} /> New investigation
        </Link>
      </div>

      <StatsRow />

      <Panel title="All cases">
        <div className="space-y-4">
          <FilterBar key={query.q ?? ''} filters={filters} />

          {list.isError ? (
            <ErrorNotice title="Could not load investigations" message={errorMessage(list.error)} />
          ) : list.isPending ? (
            <p className="py-6 text-center text-sm text-ink-muted">Loading investigations...</p>
          ) : items.length === 0 ? (
            <div className="py-12 text-center">
              <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-surface-2">
                <FolderIcon size={32} className="text-ink-faint" />
              </div>
              <p className="mt-4 text-sm font-medium text-ink">
                {hasFilters ? 'No investigations match these filters.' : 'No investigations yet.'}
              </p>
              {!hasFilters ? (
                <Link to="/investigations/new" className="mt-3 inline-flex items-center gap-1.5 text-sm font-medium text-primary hover:underline">
                  Create the first investigation
                </Link>
              ) : null}
            </div>
          ) : (
            <div className="-mx-4 overflow-x-auto">
              <table className="w-full min-w-[36rem] text-sm">
                <thead>
                  <tr className="border-b border-line text-left text-xs uppercase tracking-wide text-ink-faint">
                    <th scope="col" className="px-4 py-3 font-semibold">Ref</th>
                    <th scope="col" className="px-2 py-3 font-semibold">Title</th>
                    <th scope="col" className="px-2 py-3 font-semibold">Status</th>
                    <th scope="col" className="px-2 py-3 font-semibold">Priority</th>
                    <th scope="col" className="hidden px-2 py-3 font-semibold md:table-cell">Owner</th>
                    <th scope="col" className="hidden px-4 py-3 font-semibold md:table-cell">Updated</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {items.map((item) => (
                    <tr key={item.id} className="transition-colors hover:bg-surface-2/60">
                      <td className="whitespace-nowrap px-4 py-3 font-mono text-xs text-ink-muted">
                        {item.case_reference}
                      </td>
                      <td className="px-2 py-3">
                        <Link
                          to={`/investigations/${item.id}`}
                          className="font-medium text-ink hover:text-primary hover:underline"
                        >
                          {item.title}
                        </Link>
                        {item.is_archived ? (
                          <span className="mt-1 block"><ArchivedBadge /></span>
                        ) : null}
                      </td>
                      <td className="px-2 py-3">
                        <InvestigationStatusBadge status={item.status} />
                      </td>
                      <td className="px-2 py-3">
                        <PriorityBadge priority={item.priority} />
                      </td>
                      <td className="hidden px-2 py-3 text-ink-muted md:table-cell">
                        {item.owner.display_name}
                      </td>
                      <td className="hidden whitespace-nowrap px-4 py-3 font-mono text-xs text-ink-muted md:table-cell">
                        {formatUtc(item.updated_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {total > 0 ? (
            <nav aria-label="Pagination" className="flex items-center justify-between gap-3 text-xs text-ink-muted">
              <p>
                Showing {offset + 1}–{Math.min(offset + items.length, total)} of {total}
              </p>
              <div className="flex gap-2">
                <button
                  type="button"
                  className={buttonSecondary}
                  disabled={offset === 0}
                  onClick={() => update({ offset: String(Math.max(0, offset - PAGE_SIZE)) || undefined })}
                >
                  Previous
                </button>
                <button
                  type="button"
                  className={buttonSecondary}
                  disabled={offset + PAGE_SIZE >= total}
                  onClick={() => update({ offset: String(offset + PAGE_SIZE) })}
                >
                  Next
                </button>
              </div>
            </nav>
          ) : null}
        </div>
      </Panel>
    </div>
  )
}
