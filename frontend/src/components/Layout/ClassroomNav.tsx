import { useState } from 'react'
import { BookOpen, Compass, LogIn, LogOut, Menu, Presentation, User, X } from 'lucide-react'
import type { UserProfile } from '../../types/auth'
import type { AppView } from '../../types/dashboard'
import type { HealthStatus } from '../../types/document'

interface ClassroomNavProps {
  activeView: AppView
  hasActiveClassroom: boolean
  activeDocumentTitle?: string
  documentCount: number
  health: HealthStatus | null
  healthError: string
  currentUser?: UserProfile | null
  authRequired?: boolean
  onOpenAuth?: () => void
  onSignOut?: () => void
  onSelectView: (view: AppView) => void
}

export function ClassroomNav({
  activeView,
  hasActiveClassroom,
  activeDocumentTitle,
  documentCount,
  health,
  healthError,
  currentUser = null,
  authRequired = false,
  onOpenAuth,
  onSignOut,
  onSelectView,
}: ClassroomNavProps) {
  const [mobileOpen, setMobileOpen] = useState(false)
  const isReady = health?.status === 'ok' && health?.database === 'ok'

  const navItems: Array<{
    id: AppView
    label: string
    icon: typeof Compass
    badge?: string
  }> = [
    { id: 'explore', label: 'Explore', icon: Compass },
    {
      id: 'classroom',
      label: 'Classroom',
      icon: Presentation,
      badge: hasActiveClassroom ? 'Active' : undefined,
    },
    {
      id: 'library',
      label: 'Study Materials',
      icon: BookOpen,
      badge: documentCount > 0 ? String(documentCount) : undefined,
    },
  ]

  function handleSelect(view: AppView) {
    onSelectView(view)
    setMobileOpen(false)
  }

  return (
    <header className="sticky top-0 z-30 border-b border-[#e5dfd2] bg-[#f6f4ee]/92 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-[1380px] items-center justify-between gap-4 px-4 sm:px-6 lg:px-10">
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            onClick={() => handleSelect('explore')}
            className="flex shrink-0 cursor-pointer items-center gap-2.5 border-0 bg-transparent p-0 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#b85d38]"
          >
            <span
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#2d3b31] text-base text-[#f2a679]"
              aria-hidden="true"
            >
              ✳
            </span>
            <div className="min-w-0">
              <span className="block whitespace-nowrap font-serif text-lg font-medium tracking-[-0.02em] text-[#1f241d]">
                AI Learning Studio
              </span>
            </div>
          </button>

          {activeView === 'classroom' && activeDocumentTitle && (
            <span className="hidden max-w-[260px] truncate border-l border-[#ded8ca] pl-3 font-mono text-[11px] text-[#6d7064] xl:inline">
              {activeDocumentTitle}
            </span>
          )}
        </div>

        <nav
          aria-label="Primary navigation"
          className="hidden items-center gap-1 rounded-full border border-[#e3ddd0] bg-[#fcfbf7] p-1 md:flex"
        >
          {navItems.map((item) => {
            const Icon = item.icon
            const isActive = activeView === item.id
            return (
              <button
                key={item.id}
                type="button"
                aria-current={isActive ? 'page' : undefined}
                onClick={() => handleSelect(item.id)}
                className={`inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-full px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#b85d38] ${
                  isActive
                    ? 'bg-[#2d3b31] text-[#fcfbf7]'
                    : 'text-[#4d5247] hover:bg-[#efece3] hover:text-[#1f241d]'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span>{item.label}</span>
                {item.badge && (
                  <span
                    className={`rounded-full px-1.5 py-0.5 font-mono text-[10px] ${
                      isActive
                        ? 'bg-white/15 text-[#fcfbf7]'
                        : 'bg-[#efece3] text-[#6d7064]'
                    }`}
                  >
                    {item.badge}
                  </span>
                )}
              </button>
            )
          })}
        </nav>

        <div className="flex items-center gap-2.5">
          {currentUser ? (
            <div className="hidden items-center gap-1.5 rounded-full border border-[#e3ddd0] bg-[#fcfbf7] px-2.5 py-1 text-xs text-[#2d3b31] sm:inline-flex">
              <User className="h-3.5 w-3.5 text-[#436b4f]" />
              <span className="max-w-[120px] truncate font-medium">
                {currentUser.display_name || currentUser.email}
              </span>
              {onSignOut && (
                <button
                  type="button"
                  onClick={onSignOut}
                  aria-label="Sign out"
                  title="Sign out"
                  className="cursor-pointer rounded-full p-1 text-[#787c70] hover:bg-[#efece3] hover:text-[#1f241d]"
                >
                  <LogOut className="h-3 w-3" />
                </button>
              )}
            </div>
          ) : (
            onOpenAuth &&
            !authRequired && (
              <button
                type="button"
                onClick={onOpenAuth}
                className="hidden cursor-pointer items-center gap-1.5 rounded-full border border-[#ded8ca] bg-[#fcfbf7] px-3 py-1.5 text-xs font-medium text-[#3c4036] hover:border-[#2d3b31] sm:inline-flex"
              >
                <LogIn className="h-3.5 w-3.5" />
                <span>Sign in</span>
              </button>
            )
          )}

          <div
            className="inline-flex shrink-0 items-center gap-2 whitespace-nowrap rounded-full border border-[#e3ddd0] bg-[#fcfbf7] px-3 py-1.5 font-mono text-[11px] text-[#5e6257]"
            title={healthError || 'Connected to FastAPI and SQLite backend'}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                isReady
                  ? 'bg-[#436b4f]'
                  : healthError
                    ? 'bg-[#b4483a]'
                    : 'animate-pulse bg-[#c7954b]'
              }`}
            />
            <span className="hidden lg:inline">
              {isReady ? 'SQLite ready' : healthError ? 'Backend offline' : 'Connecting…'}
            </span>
          </div>

          <button
            type="button"
            aria-label={mobileOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={mobileOpen}
            onClick={() => setMobileOpen((prev) => !prev)}
            className="inline-flex cursor-pointer items-center justify-center rounded-lg border border-[#ded8ca] bg-[#fcfbf7] p-2 text-[#1f241d] hover:bg-[#efece3] md:hidden"
          >
            {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <nav
          aria-label="Mobile navigation"
          className="border-t border-[#e5dfd2] bg-[#fcfbf7] px-4 py-3 md:hidden"
        >
          <div className="flex flex-col gap-1">
            {navItems.map((item) => {
              const Icon = item.icon
              const isActive = activeView === item.id
              return (
                <button
                  key={item.id}
                  type="button"
                  aria-current={isActive ? 'page' : undefined}
                  onClick={() => handleSelect(item.id)}
                  className={`flex w-full cursor-pointer items-center justify-between rounded-xl px-3.5 py-2.5 text-sm font-medium ${
                    isActive
                      ? 'bg-[#2d3b31] text-[#fcfbf7]'
                      : 'text-[#393d34] hover:bg-[#efece3]'
                  }`}
                >
                  <span className="flex items-center gap-2.5">
                    <Icon className="h-4 w-4" />
                    <span>{item.label}</span>
                  </span>
                  {item.badge && (
                    <span className="rounded-full bg-black/10 px-2 py-0.5 font-mono text-[10px]">
                      {item.badge}
                    </span>
                  )}
                </button>
              )
            })}
            {currentUser ? (
              <div className="mt-2 flex items-center justify-between border-t border-[#e5dfd2] pt-2.5 text-xs text-[#2d3b31]">
                <span className="truncate font-medium">
                  Signed in as {currentUser.display_name || currentUser.email}
                </span>
                {onSignOut && (
                  <button
                    type="button"
                    onClick={() => {
                      setMobileOpen(false)
                      onSignOut()
                    }}
                    className="cursor-pointer rounded-lg border border-[#ded8ca] bg-white px-2.5 py-1 text-xs"
                  >
                    Sign out
                  </button>
                )}
              </div>
            ) : (
              onOpenAuth &&
              !authRequired && (
                <button
                  type="button"
                  onClick={() => {
                    setMobileOpen(false)
                    onOpenAuth()
                  }}
                  className="mt-2 flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl border border-[#ded8ca] bg-white px-3.5 py-2 text-xs font-medium text-[#2d3b31]"
                >
                  <LogIn className="h-3.5 w-3.5" />
                  <span>Sign in or Create Account</span>
                </button>
              )
            )}
          </div>
        </nav>
      )}
    </header>
  )
}
