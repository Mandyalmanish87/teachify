import type {
  AuthSessionResponse,
  AuthStatusResponse,
} from '../types/auth'
import { API_BASE, parseJsonOrThrow } from './client'

export async function fetchAuthStatusSafe(): Promise<AuthStatusResponse | null> {
  try {
    const response = await fetch(`${API_BASE}/api/auth/status`, {
      credentials: 'include',
    })
    if (!response.ok) return null
    const data = await response.json()
    if (
      typeof data !== 'object' ||
      data === null ||
      typeof (data as AuthStatusResponse).auth_required !== 'boolean'
    ) {
      return null
    }
    return data as AuthStatusResponse
  } catch {
    return null
  }
}

export async function registerAccount(payload: {
  email: string
  password: string
  display_name?: string
}): Promise<AuthSessionResponse> {
  const response = await fetch(`${API_BASE}/api/auth/register`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return parseJsonOrThrow<AuthSessionResponse>(
    response,
    'Unable to create your account.',
  )
}

export async function loginAccount(payload: {
  email: string
  password: string
}): Promise<AuthSessionResponse> {
  const response = await fetch(`${API_BASE}/api/auth/login`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return parseJsonOrThrow<AuthSessionResponse>(
    response,
    'Invalid email or password.',
  )
}

export async function logoutAccount(): Promise<void> {
  const response = await fetch(`${API_BASE}/api/auth/logout`, {
    method: 'POST',
    credentials: 'include',
  })
  await parseJsonOrThrow<{ logged_out: boolean }>(
    response,
    'Failed to sign out cleanly.',
  )
}
