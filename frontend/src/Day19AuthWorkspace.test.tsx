import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { AuthPanel } from './components/Auth/AuthPanel'

describe('Day 19 Authentication, Private Workspace Gate & Session Flow', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders production AuthPanel gate when auth_required=true and transitions cleanly after login', async () => {
    const user = userEvent.setup()
    let signedIn = false

    const fetchMock = vi.spyOn(window, 'fetch').mockImplementation(async (input) => {
      const url = String(input)
      if (url.endsWith('/api/health')) {
        return new Response(
          JSON.stringify({
            status: 'ok',
            app: 'AI Learning Studio',
            version: '0.2.0',
            database: 'ok',
            max_upload_mb: 30,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.endsWith('/api/auth/status')) {
        return new Response(
          JSON.stringify({
            auth_required: true,
            authenticated: signedIn,
            environment: 'production',
            user: signedIn
              ? {
                  id: 'usr_alice',
                  email: 'alice@example.edu',
                  display_name: 'Alice',
                  is_active: true,
                  created_at: '2026-12-10T00:00:00Z',
                }
              : null,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.endsWith('/api/auth/login')) {
        signedIn = true
        return new Response(
          JSON.stringify({
            authenticated: true,
            auth_required: true,
            user: {
              id: 'usr_alice',
              email: 'alice@example.edu',
              display_name: 'Alice',
              is_active: true,
              created_at: '2026-12-10T00:00:00Z',
            },
            expires_at: '2026-12-17T00:00:00Z',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.endsWith('/api/documents')) {
        return new Response(JSON.stringify([]), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }
      if (
        url.includes('/api/saved-lessons') ||
        url.includes('/api/notes') ||
        url.includes('/api/lesson-history')
      ) {
        return new Response(JSON.stringify([]), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }
      return new Response(JSON.stringify({}), { status: 200 })
    })

    render(<App />)

    // Before login, workspace gate hides private Home/Library calls
    await waitFor(() => {
      expect(screen.getByText(/Sign in to AI Learning Studio/i)).toBeInTheDocument()
    })
    expect(fetchMock.mock.calls.some(([u]) => String(u).endsWith('/api/documents'))).toBe(false)

    // Submit login form
    await user.type(screen.getByLabelText(/Email Address/i), 'alice@example.edu')
    await user.type(screen.getByLabelText(/Password/i), 'AlicePassword123!')
    await user.click(screen.getByRole('button', { name: /Sign In/i }))

    // Workspace loads Alice's account badge and fetches documents
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /Stuck on a concept/i })).toBeInTheDocument()
      expect(screen.getByText('Alice')).toBeInTheDocument()
    })
  })

  it('displays validation error and toggles cleanly between Sign In and Create Account in AuthPanel', async () => {
    const user = userEvent.setup()
    vi.spyOn(window, 'fetch').mockResolvedValue(
      new Response(
        JSON.stringify({ detail: 'Invalid email or password.', code: 'invalid_credentials' }),
        { status: 401, headers: { 'Content-Type': 'application/json' } },
      ),
    )

    render(<AuthPanel mode="modal" onAuthenticated={vi.fn()} onClose={vi.fn()} />)

    await user.type(screen.getByLabelText(/Email Address/i), 'bad@example.com')
    await user.type(screen.getByLabelText(/Password/i), 'wrongpass123')
    await user.click(screen.getByRole('button', { name: /^Sign In$/i }))

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Invalid email or password.')
    })

    await user.click(screen.getByRole('tab', { name: /Create Account/i }))
    expect(screen.getByLabelText(/Display Name/i)).toBeInTheDocument()
  })
})
