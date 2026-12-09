export const API_BASE =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') ?? ''

export class ApiError extends Error {
  status: number
  code: string

  constructor(message: string, status: number, code = 'api_error') {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

export async function parseJsonOrThrow<T>(
  response: Response,
  fallbackMessage: string,
): Promise<T> {
  let payload: unknown = null
  try {
    payload = await response.json()
  } catch {
    if (!response.ok) {
      throw new ApiError(`${fallbackMessage} (HTTP ${response.status})`, response.status)
    }
    throw new ApiError('Server returned an unreadable response.', response.status || 500)
  }

  if (!response.ok) {
    const obj = typeof payload === 'object' && payload !== null ? (payload as Record<string, unknown>) : {}
    const detail = obj.detail ? String(obj.detail) : fallbackMessage
    const code = obj.code ? String(obj.code) : 'api_error'
    throw new ApiError(detail, response.status, code)
  }

  return payload as T
}
