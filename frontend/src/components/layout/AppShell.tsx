import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router'

import { CURRENT_USER_KEY, useCurrentUser } from '../../features/auth/useCurrentUser'
import { logout } from '../../services/auth'
import { FolderIcon, HomeIcon, LogOutIcon, MenuIcon, SettingsIcon } from '../Icons'

interface NavItem {
  label: string
  to: string
  icon: React.ComponentType<{ size?: number }>
}

const NAV_ITEMS: NavItem[] = [
  { label: 'Dashboard', to: '/', icon: HomeIcon },
  { label: 'Investigations', to: '/investigations', icon: FolderIcon },
  { label: 'System', to: '/system', icon: SettingsIcon },
]

function UserMenu() {
  const { data: user } = useCurrentUser()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const signOut = useMutation({
    mutationFn: logout,
    onSettled: () => {
      queryClient.clear()
      queryClient.setQueryData(CURRENT_USER_KEY, null)
      void navigate('/login', { replace: true })
    },
  })

  if (!user) {
    return (
      <Link to="/login" className="text-xs font-medium text-primary hover:underline">
        Sign in
      </Link>
    )
  }
  return (
    <div className="flex min-w-0 items-center gap-3 text-xs">
      <div className="flex min-w-0 items-center gap-2.5">
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-bold text-white shadow-sm">
          {user.display_name.charAt(0).toUpperCase()}
        </div>
        <div className="min-w-0">
          <span className="block truncate text-sm font-medium text-ink">{user.display_name}</span>
          <span className="text-[11px] text-ink-faint">{user.role}</span>
        </div>
      </div>
      <button
        type="button"
        onClick={() => signOut.mutate()}
        disabled={signOut.isPending}
        className="ml-1 inline-flex shrink-0 items-center gap-1 rounded-lg border border-line px-2.5 py-1.5 text-ink-muted transition-colors hover:border-critical/40 hover:text-critical disabled:opacity-50"
        title="Sign out"
      >
        <LogOutIcon size={14} />
        <span className="hidden sm:inline">Sign out</span>
      </button>
    </div>
  )
}

export function AppShell() {
  const [menuOpen, setMenuOpen] = useState(false)
  const location = useLocation()
  const [lastPath, setLastPath] = useState(location.pathname)
  if (lastPath !== location.pathname) {
    setLastPath(location.pathname)
    setMenuOpen(false)
  }

  return (
    <div className="flex min-h-screen">
      {menuOpen ? (
        <div
          aria-hidden="true"
          className="fixed inset-0 z-20 bg-ink/15 backdrop-blur-sm md:hidden"
          onClick={() => setMenuOpen(false)}
        />
      ) : null}
      <aside
        id="primary-sidebar"
        className={`${
          menuOpen ? 'translate-x-0' : '-translate-x-full'
        } fixed inset-y-0 left-0 z-30 flex w-60 shrink-0 flex-col border-r border-line bg-surface-1 transition-transform md:static md:translate-x-0`}
      >
        <div className="px-5 py-6">
          <Link to="/" className="group flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary shadow-sm">
              <ShieldLogo />
            </div>
            <div>
              <p className="font-mono text-lg font-bold tracking-widest text-ink transition-colors group-hover:text-primary">
                DCRIS
              </p>
              <p className="text-[10px] leading-tight text-ink-faint">Digital Forensics</p>
            </div>
          </Link>
        </div>

        <nav aria-label="Primary" className="flex-1 overflow-y-auto px-3 py-2">
          <ul className="space-y-1">
            {NAV_ITEMS.map((item) => (
              <li key={item.label}>
                <NavLink
                  to={item.to}
                  end={item.to === '/'}
                  className={({ isActive }) =>
                    `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-all duration-150 ${
                      isActive
                        ? 'bg-primary/10 text-primary font-semibold shadow-sm'
                        : 'text-ink-muted hover:bg-surface-2 hover:text-ink'
                    }`
                  }
                >
                  <item.icon size={18} />
                  {item.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>

        <div className="border-t border-line px-5 py-4">
          <p className="text-[11px] leading-snug text-ink-faint">
            Decision-support tool. All automated findings require investigator review.
          </p>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 items-center justify-between gap-3 border-b border-line bg-surface-1 px-4 shadow-sm md:px-6">
          <button
            type="button"
            className="rounded-lg border border-line-strong p-2 text-ink-muted hover:bg-surface-2 md:hidden"
            aria-controls="primary-sidebar"
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((open) => !open)}
          >
            <MenuIcon size={18} />
          </button>
          <div className="flex-1" />
          <UserMenu />
        </header>
        <main className="flex-1 px-4 py-6 md:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  )
}

function ShieldLogo() {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      width="20"
      height="20"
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
  )
}
