import { useState } from 'react'
import {
  Activity,
  BookMarked,
  BookOpen,
  ChevronDown,
  Compass,
  FileText,
  FlaskConical,
  GraduationCap,
  History,
  LogIn,
  LogOut,
  Menu,
  NotebookPen,
  Presentation,
  Sparkles,
  User,
  X,
} from 'lucide-react'
import type { UserProfile } from '../../types/auth'
import type { AppView } from '../../types/dashboard'
import type { HealthStatus } from '../../types/document'
import type { LibraryTab } from '../../types/studyRecords'
import type { ClassroomSubTab } from '../Classroom/ClassroomView'

interface ClassroomNavProps {
  activeView: AppView
  activeClassroomTab: ClassroomSubTab
  activeLibraryTab: LibraryTab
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
  onSelectClassroomTab: (tab: ClassroomSubTab) => void
  onSelectLibraryTab: (tab: LibraryTab) => void
}

export function ClassroomNav({
  activeView,
  activeClassroomTab,
  activeLibraryTab,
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
  onSelectClassroomTab,
  onSelectLibraryTab,
}: ClassroomNavProps) {
  const [mobileOpen, setMobileOpen] = useState(false)
  const [moreOpen, setMoreOpen] = useState(false)
  const isReady = health?.status === 'ok' && health?.database === 'ok'

  const topItems: Array<{ id: AppView; label: string; icon: typeof Compass }> = [
    { id: 'explore', label: 'Home', icon: Compass },
    { id: 'classroom', label: 'Learn', icon: Presentation },
    { id: 'library', label: 'Library', icon: BookOpen },
  ]

  const sidebarItems = [
    {
      label: 'Home', icon: Compass, active: activeView === 'explore',
      select: () => onSelectView('explore'),
    },
    {
      label: 'Concept & Whiteboard', icon: Sparkles,
      active: activeView === 'classroom' && activeClassroomTab === 'whiteboard',
      select: () => { onSelectView('classroom'); onSelectClassroomTab('whiteboard') },
    },
    {
      label: 'From My PDF', icon: FileText,
      active: activeView === 'library' && activeLibraryTab === 'documents',
      select: () => { onSelectView('library'); onSelectLibraryTab('documents') },
      badge: documentCount ? String(documentCount) : undefined,
    },
    {
      label: 'My Library', icon: BookMarked,
      active: activeView === 'library' && activeLibraryTab === 'saved',
      select: () => { onSelectView('library'); onSelectLibraryTab('saved') },
    },
    {
      label: 'Practice & Quiz', icon: FlaskConical,
      active: activeView === 'classroom' && activeClassroomTab === 'quiz',
      select: () => { onSelectView('classroom'); onSelectClassroomTab('quiz') },
    },
    {
      label: 'Notes', icon: NotebookPen,
      active: activeView === 'library' && activeLibraryTab === 'notes',
      select: () => { onSelectView('library'); onSelectLibraryTab('notes') },
    },
    {
      label: 'Progress', icon: Activity,
      active: activeView === 'library' && activeLibraryTab === 'history',
      select: () => { onSelectView('library'); onSelectLibraryTab('history') },
    },
  ]

  function choose(action: () => void) {
    action()
    setMobileOpen(false)
    setMoreOpen(false)
  }

  return (
    <>
      <header className="als-topbar">
        <button
          type="button"
          onClick={() => choose(() => onSelectView('explore'))}
          className="als-brand"
          aria-label="AI Learning Studio home"
        >
          <span className="als-brand-mark" aria-hidden="true"><Sparkles size={20} /></span>
          <span>AI Learning Studio</span>
        </button>

        {activeView === 'classroom' && activeDocumentTitle && (
          <div className="als-active-document" title={activeDocumentTitle}>{activeDocumentTitle}</div>
        )}

        <nav aria-label="Primary navigation" className="als-topnav">
          {topItems.map((item) => {
            const Icon = item.icon
            const active = activeView === item.id
            return (
              <button
                key={item.id}
                type="button"
                aria-current={active ? 'page' : undefined}
                className={`als-topnav-item${active ? ' is-active' : ''}`}
                onClick={() => choose(() => onSelectView(item.id))}
              >
                <Icon size={16} />{item.label}
              </button>
            )
          })}
          {activeView === 'explore' && <div className="als-landing-links"><a href="#features">How it works</a><a href="#subjects">Subjects</a><a href="#faq">FAQ</a></div>}
          <div className="als-more-wrap">
            <button
              type="button"
              className={`als-topnav-item${moreOpen ? ' is-active' : ''}`}
              aria-expanded={moreOpen}
              onClick={() => setMoreOpen((open) => !open)}
            >
              More <ChevronDown size={14} />
            </button>
            {moreOpen && (
              <div className="als-more-menu">
                {sidebarItems.slice(3).map((item) => {
                  const Icon = item.icon
                  return <button key={item.label} type="button" onClick={() => choose(item.select)}><Icon size={15} />{item.label}</button>
                })}
              </div>
            )}
          </div>
        </nav>

        <div className="als-topbar-actions">
          {currentUser ? (
            <div className="als-user-chip">
              <span className="als-avatar"><User size={16} /></span>
              <span className="als-user-name">{currentUser.display_name || currentUser.email}</span>
              {onSignOut && <button type="button" aria-label="Sign out" title="Sign out" onClick={onSignOut}><LogOut size={15} /></button>}
            </div>
          ) : (
            onOpenAuth && !authRequired && (
              <button type="button" className="als-sign-in" onClick={onOpenAuth}><LogIn size={15} /><span>{activeView === 'explore' ? 'Get Started Free' : 'Sign in'}</span></button>
            )
          )}
          <div className="als-health-chip" title={healthError || 'Connected to FastAPI and SQLite backend'}>
            <span className={`als-health-dot${isReady ? ' is-ready' : healthError ? ' is-error' : ' is-loading'}`} />
            <span>{isReady ? 'Workspace ready' : healthError ? 'Backend offline' : 'Connecting…'}</span>
          </div>
          <button
            type="button"
            className="als-mobile-menu"
            aria-label={mobileOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={mobileOpen}
            onClick={() => setMobileOpen((open) => !open)}
          >{mobileOpen ? <X size={19} /> : <Menu size={19} />}</button>
        </div>
      </header>

      {mobileOpen && <button className="als-sidebar-scrim" aria-label="Close navigation menu" onClick={() => setMobileOpen(false)} />}
      <aside className={`als-sidebar${mobileOpen ? ' is-open' : ''}`} aria-label="Workspace navigation">
        <div className="als-sidebar-section-label">WORKSPACE</div>
        <nav className="als-side-nav" aria-label={mobileOpen ? 'Mobile navigation' : 'Learning workspace'}>
          {sidebarItems.map((item) => {
            const Icon = item.icon
            return (
              <button
                key={item.label}
                type="button"
                aria-label={item.label === 'From My PDF' ? 'Study Materials' : undefined}
                aria-current={item.active ? 'page' : undefined}
                className={`als-side-nav-item${item.active ? ' is-active' : ''}`}
                onClick={() => choose(item.select)}
              >
                <Icon size={18} strokeWidth={1.8} />
                <span>{item.label}</span>
                {'badge' in item && item.badge && <span className="als-side-badge">{item.badge}</span>}
              </button>
            )
          })}
        </nav>

        <div className="als-sidebar-spacer" />
        <div className="als-sidebar-bottom">
          <span className="als-sidebar-bottom-icon"><GraduationCap size={17} /></span>
          <div className="als-sidebar-bottom-copy">
            <strong>Personal classroom</strong>
            <span>{hasActiveClassroom ? 'Lesson workspace active' : 'Your learning space'}</span>
          </div>
          <span className={`als-health-dot${isReady ? ' is-ready' : healthError ? ' is-error' : ' is-loading'}`} />
        </div>
        <div className="als-sidebar-footnote">AI LEARNING STUDIO <span>·</span> YOUR STUDY SPACE</div>
      </aside>
    </>
  )
}
