import { useEffect } from 'react'
import {
  BookOpenCheck,
  FolderOpen,
  LayoutDashboard,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  Sparkles,
  X,
} from 'lucide-react'
import type { NavSection } from '../../types/dashboard'

interface SidebarProps {
  activeNav: NavSection
  collapsed: boolean
  mobileOpen: boolean
  documentCount: number
  lessonCount: number
  onSelectNav: (nav: NavSection) => void
  onToggleCollapse: () => void
  onCloseMobile: () => void
}

interface NavItem {
  id: NavSection
  label: string
  icon: typeof LayoutDashboard
  count?: number
}

export function Sidebar({
  activeNav,
  collapsed,
  mobileOpen,
  documentCount,
  lessonCount,
  onSelectNav,
  onToggleCollapse,
  onCloseMobile,
}: SidebarProps) {
  useEffect(() => {
    if (!mobileOpen) return
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onCloseMobile()
    }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [mobileOpen, onCloseMobile])

  const navItems: NavItem[] = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'documents', label: 'My Documents', icon: FolderOpen, count: documentCount },
    { id: 'studio', label: 'My Learning', icon: Sparkles },
    { id: 'lessons', label: 'Recent Lessons', icon: BookOpenCheck, count: lessonCount },
    { id: 'settings', label: 'Settings', icon: Settings },
  ]

  function renderNavContent(isMobileDrawer: boolean) {
    const showLabels = isMobileDrawer || !collapsed

    return (
      <div className="flex h-full flex-col justify-between bg-[#0f1623] text-[#e6edf7]">
        <div>
          <div className="flex h-16 items-center justify-between border-b border-slate-800/80 px-4">
            <button
              type="button"
              onClick={() => {
                onSelectNav('dashboard')
                if (isMobileDrawer) onCloseMobile()
              }}
              className="flex min-w-0 cursor-pointer items-center gap-2.5 rounded-md border-0 bg-transparent p-1 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f]"
            >
              <span
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#e07a5f]/30 bg-[#1a2436] text-lg text-[#e07a5f]"
                aria-hidden="true"
              >
                ✳
              </span>
              {showLabels && (
                <div className="min-w-0">
                  <span className="block truncate text-sm font-semibold tracking-tight text-slate-100">
                    AI Learning Studio
                  </span>
                  <span className="block truncate font-mono text-[10px] text-slate-400">
                    Any PDF. Any subject.
                  </span>
                </div>
              )}
            </button>

            {isMobileDrawer ? (
              <button
                type="button"
                aria-label="Close navigation menu"
                onClick={onCloseMobile}
                className="cursor-pointer rounded-md p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f]"
              >
                <X className="h-4 w-4" />
              </button>
            ) : (
              <button
                type="button"
                aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
                aria-expanded={!collapsed}
                onClick={onToggleCollapse}
                className="cursor-pointer rounded-md p-1.5 text-slate-400 transition-colors hover:bg-slate-800 hover:text-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f]"
                title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              >
                {collapsed ? (
                  <PanelLeftOpen className="h-4 w-4" />
                ) : (
                  <PanelLeftClose className="h-4 w-4" />
                )}
              </button>
            )}
          </div>

          <nav aria-label="Main navigation" className="space-y-1 p-3">
            {navItems.map((item) => {
              const Icon = item.icon
              const isActive = activeNav === item.id
              return (
                <button
                  key={item.id}
                  type="button"
                  aria-current={isActive ? 'page' : undefined}
                  title={!showLabels ? item.label : undefined}
                  onClick={() => {
                    onSelectNav(item.id)
                    if (isMobileDrawer) onCloseMobile()
                  }}
                  className={`flex w-full cursor-pointer items-center justify-between rounded-lg border px-3 py-2.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f] ${
                    isActive
                      ? 'border-[#e07a5f]/35 bg-[#1a2438] text-slate-50'
                      : 'border-transparent bg-transparent text-slate-300 hover:bg-slate-800/60 hover:text-slate-100'
                  }`}
                >
                  <span className="flex min-w-0 items-center gap-3">
                    <Icon
                      className={`h-4 w-4 shrink-0 ${
                        isActive ? 'text-[#e07a5f]' : 'text-slate-400'
                      }`}
                    />
                    {showLabels && <span className="truncate">{item.label}</span>}
                  </span>
                  {showLabels && typeof item.count === 'number' && (
                    <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                      {item.count}
                    </span>
                  )}
                </button>
              )
            })}
          </nav>
        </div>

        {showLabels && (
          <div className="border-t border-slate-800/80 p-3">
            <div className="rounded-lg border border-slate-800 bg-[#131c2c] p-3">
              <p className="m-0 font-mono text-[10px] tracking-[0.12em] text-slate-400">
                ROADMAP · UPCOMING
              </p>
              <ul className="mt-2 mb-0 space-y-1.5 pl-0 list-none text-xs text-slate-400">
                <li className="flex items-center justify-between">
                  <span>Interactive Tutor</span>
                  <span className="font-mono text-[10px] text-slate-500">Upcoming</span>
                </li>
                <li className="flex items-center justify-between">
                  <span>Whiteboard & Math</span>
                  <span className="font-mono text-[10px] text-slate-500">Upcoming</span>
                </li>
                <li className="flex items-center justify-between">
                  <span>Lecture & Quizzes</span>
                  <span className="font-mono text-[10px] text-slate-500">Upcoming</span>
                </li>
              </ul>
            </div>
          </div>
        )}
      </div>
    )
  }

  return (
    <>
      <aside
        className={`hidden shrink-0 border-r border-slate-800/80 transition-[width] duration-200 lg:block ${
          collapsed ? 'w-[72px]' : 'w-64'
        }`}
      >
        <div className="sticky top-0 h-screen overflow-y-auto">
          {renderNavContent(false)}
        </div>
      </aside>

      {mobileOpen && (
        <div
          className="fixed inset-0 z-50 flex lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Mobile navigation"
        >
          <div
            className="fixed inset-0 bg-black/60 backdrop-blur-[1px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div className="relative z-10 h-full w-72 max-w-[85vw] border-r border-slate-800 shadow-2xl">
            {renderNavContent(true)}
          </div>
        </div>
      )}
    </>
  )
}
