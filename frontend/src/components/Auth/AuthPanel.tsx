import { useEffect, useState, type FormEvent } from 'react'
import { AlertCircle, Loader2, Lock, UserPlus, X } from 'lucide-react'
import { loginAccount, registerAccount } from '../../api/auth'
import type { AuthSessionResponse } from '../../types/auth'

interface AuthPanelProps {
  mode?: 'gate' | 'modal'
  onAuthenticated: (session: AuthSessionResponse) => void
  onClose?: () => void
}

export function AuthPanel({
  mode = 'gate',
  onAuthenticated,
  onClose,
}: AuthPanelProps) {
  const [tab, setTab] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (mode !== 'modal' || !onClose) return
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape' && !submitting) {
        onClose?.()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [mode, onClose, submitting])

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (submitting) return
    setSubmitting(true)
    setError('')
    try {
      const session =
        tab === 'login'
          ? await loginAccount({ email: email.trim(), password })
          : await registerAccount({
              email: email.trim(),
              password,
              display_name: displayName.trim(),
            })
      onAuthenticated(session)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.')
    } finally {
      setSubmitting(false)
    }
  }

  const card = (
    <div className="w-full max-w-md rounded-2xl border border-[#ded8ca] bg-[#fcfbf7] p-6 shadow-xl sm:p-7">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="m-0 font-mono text-[10px] tracking-[0.14em] text-[#b85d38] uppercase">
            PRIVATE STUDY WORKSPACE
          </p>
          <h2
            id="auth-panel-heading"
            className="mt-1 mb-0 font-serif text-2xl font-medium text-[#1f241d]"
          >
            {tab === 'login' ? 'Sign in to AI Learning Studio' : 'Create your learner account'}
          </h2>
        </div>

        {mode === 'modal' && onClose && (
          <button
            type="button"
            aria-label="Close sign in dialog"
            onClick={onClose}
            className="cursor-pointer rounded-xl border border-[#ded8ca] bg-white p-1.5 text-[#3c4036] hover:border-[#2d3b31]"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>

      <p className="mt-2 text-xs leading-relaxed text-[#5c6155]">
        Documents, personal notes, lesson history, and quiz attempts remain isolated per user
        account.
      </p>

      <div
        role="tablist"
        aria-label="Authentication mode"
        className="mt-4 inline-flex w-full rounded-xl border border-[#ded8ca] bg-[#f6f4ee] p-1"
      >
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'login'}
          onClick={() => {
            setTab('login')
            setError('')
          }}
          className={`flex-1 cursor-pointer rounded-lg py-1.5 text-xs font-medium transition-colors ${
            tab === 'login' ? 'bg-[#2d3b31] text-[#fcfbf7]' : 'text-[#4d5247]'
          }`}
        >
          Sign In
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'register'}
          onClick={() => {
            setTab('register')
            setError('')
          }}
          className={`flex-1 cursor-pointer rounded-lg py-1.5 text-xs font-medium transition-colors ${
            tab === 'register' ? 'bg-[#2d3b31] text-[#fcfbf7]' : 'text-[#4d5247]'
          }`}
        >
          Create Account
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="mt-4 flex items-start gap-2 rounded-xl border border-[#ebcbc2] bg-[#f8eae6] px-3.5 py-2.5 text-xs text-[#7e3022]"
        >
          <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={(e) => void handleSubmit(e)} className="mt-4 space-y-3.5">
        {tab === 'register' && (
          <div>
            <label
              htmlFor="auth-display-name"
              className="mb-1 block font-mono text-[10px] tracking-[0.08em] text-[#787c70] uppercase"
            >
              Display Name (Optional)
            </label>
            <input
              id="auth-display-name"
              type="text"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="Alex Rivera"
              className="w-full rounded-xl border border-[#ded8ca] bg-white px-3.5 py-2 text-xs text-[#1f241d] focus:border-[#b85d38] focus:outline-none"
            />
          </div>
        )}

        <div>
          <label
            htmlFor="auth-email"
            className="mb-1 block font-mono text-[10px] tracking-[0.08em] text-[#787c70] uppercase"
          >
            Email Address
          </label>
          <input
            id="auth-email"
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="student@university.edu"
            className="w-full rounded-xl border border-[#ded8ca] bg-white px-3.5 py-2 text-xs text-[#1f241d] focus:border-[#b85d38] focus:outline-none"
          />
        </div>

        <div>
          <label
            htmlFor="auth-password"
            className="mb-1 block font-mono text-[10px] tracking-[0.08em] text-[#787c70] uppercase"
          >
            Password {tab === 'register' && '(min 8 characters)'}
          </label>
          <input
            id="auth-password"
            type="password"
            required
            minLength={tab === 'register' ? 8 : 1}
            autoComplete={tab === 'login' ? 'current-password' : 'new-password'}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••"
            className="w-full rounded-xl border border-[#ded8ca] bg-white px-3.5 py-2 text-xs text-[#1f241d] focus:border-[#b85d38] focus:outline-none"
          />
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="inline-flex min-h-[38px] w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-[#2d3b31] px-4 py-2 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24] disabled:opacity-55"
        >
          {submitting ? (
            <>
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              <span>{tab === 'login' ? 'Signing in…' : 'Creating account…'}</span>
            </>
          ) : tab === 'login' ? (
            <>
              <Lock className="h-3.5 w-3.5" />
              <span>Sign In</span>
            </>
          ) : (
            <>
              <UserPlus className="h-3.5 w-3.5" />
              <span>Create Account</span>
            </>
          )}
        </button>
      </form>
    </div>
  )

  if (mode === 'modal') {
    return (
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="auth-panel-heading"
        onClick={(e) => {
          if (e.target === e.currentTarget && !submitting) onClose?.()
        }}
        className="fixed inset-0 z-50 flex items-center justify-center bg-[#1f241d]/35 p-4"
      >
        {card}
      </div>
    )
  }

  return (
    <div className="mx-auto flex max-w-4xl flex-col items-center justify-center py-10">
      {card}
    </div>
  )
}
