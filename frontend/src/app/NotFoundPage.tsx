import { Link } from 'react-router'

import { HomeIcon } from '../components/Icons'

export function NotFoundPage() {
  return (
    <div className="mx-auto max-w-xl py-20 text-center">
      <div className="mx-auto flex h-20 w-20 items-center justify-center rounded-2xl bg-surface-2">
        <p className="font-mono text-4xl font-bold text-ink-faint">404</p>
      </div>
      <h1 className="mt-4 text-lg font-semibold text-ink">Page not found</h1>
      <p className="mt-2 text-sm text-ink-muted">
        The page you're looking for doesn't exist or hasn't been implemented yet.
      </p>
      <Link
        to="/"
        className="mt-6 inline-flex items-center gap-1.5 text-sm text-primary hover:underline"
      >
        <HomeIcon size={15} /> Back to dashboard
      </Link>
    </div>
  )
}
