import { useMutation, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { Navigate, useNavigate, useSearchParams } from 'react-router'

import { ErrorNotice } from '../../components/ErrorNotice'
import { buttonPrimary, inputBase, labelBase } from '../../components/styles'
import { errorMessage } from '../../services/api'
import { login } from '../../services/auth'
import { safeNextPath } from './safeNextPath'
import { CURRENT_USER_KEY, useCurrentUser } from './useCurrentUser'

export function LoginPage() {
  const [searchParams] = useSearchParams()
  const next = safeNextPath(searchParams.get('next'))
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const currentUser = useCurrentUser()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')

  const mutation = useMutation({
    mutationFn: () => login(email, password),
    onSuccess: (user) => {
      queryClient.clear()
      queryClient.setQueryData(CURRENT_USER_KEY, user)
      void navigate(next, { replace: true })
    },
    onSettled: () => setPassword(''),
  })

  if (currentUser.data) {
    return <Navigate to={next} replace />
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    mutation.mutate()
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-surface-0 px-4">
      <div className="w-full max-w-sm">
        <div className="mb-8 text-center">
          <div className="mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-2xl bg-primary shadow-lg">
            <svg
              xmlns="http://www.w3.org/2000/svg"
              width="32"
              height="32"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              className="text-white"
            >
              <path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z" />
              <path d="m9 12 2 2 4-4" />
            </svg>
          </div>
          <h1 className="font-mono text-2xl font-bold tracking-widest text-ink">DCRIS</h1>
          <p className="mt-1 text-sm text-ink-muted">
            Digital Forensic Evidence Analysis
          </p>
        </div>
        <form
          onSubmit={onSubmit}
          className="space-y-5 rounded-2xl border border-line bg-surface-1 p-7 shadow-lg"
          aria-label="Sign in"
        >
          <div>
            <h2 className="text-lg font-semibold text-ink">Sign in</h2>
            <p className="mt-0.5 text-xs text-ink-faint">Enter your credentials to access the platform.</p>
          </div>
          {mutation.isError ? (
            <ErrorNotice title="Sign-in failed" message={errorMessage(mutation.error)} />
          ) : null}
          <div className="space-y-1.5">
            <label htmlFor="login-email" className={labelBase}>
              Email
            </label>
            <input
              id="login-email"
              type="email"
              autoComplete="username"
              required
              maxLength={254}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className={inputBase}
              placeholder="you@example.com"
            />
          </div>
          <div className="space-y-1.5">
            <label htmlFor="login-password" className={labelBase}>
              Password
            </label>
            <input
              id="login-password"
              type="password"
              autoComplete="current-password"
              required
              maxLength={256}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={inputBase}
              placeholder="Enter your password"
            />
          </div>
          <button type="submit" className={`${buttonPrimary} w-full`} disabled={mutation.isPending}>
            {mutation.isPending ? 'Signing in...' : 'Sign in'}
          </button>
          <p className="text-center text-[11px] leading-snug text-ink-faint">
            Accounts are created by administrators. Use only synthetic demo data.
          </p>
        </form>
      </div>
    </div>
  )
}
