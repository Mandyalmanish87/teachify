import type { DocumentDetail, DocumentSummary, HealthStatus } from '../types/document'

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') ?? ''

async function parseJsonOrThrow<T>(response: Response, fallbackMessage: string): Promise<T> {
  let payload: unknown = null
  try {
    payload = await response.json()
  } catch {
    if (!response.ok) {
      throw new Error(`${fallbackMessage} (HTTP ${response.status})`)
    }
    throw new Error('Server returned an unreadable response.')
  }

  if (!response.ok) {
    const detail =
      typeof payload === 'object' && payload !== null && 'detail' in payload
        ? String((payload as { detail: unknown }).detail)
        : fallbackMessage
    throw new Error(detail)
  }

  return payload as T
}

export async function fetchHealth(): Promise<HealthStatus> {
  const response = await fetch(`${API_BASE}/api/health`)
  return parseJsonOrThrow<HealthStatus>(response, 'Backend health check failed.')
}

export async function listDocuments(): Promise<DocumentSummary[]> {
  const response = await fetch(`${API_BASE}/api/documents`)
  return parseJsonOrThrow<DocumentSummary[]>(response, 'Failed to load document library.')
}

export async function getDocument(documentId: string): Promise<DocumentDetail> {
  const response = await fetch(`${API_BASE}/api/documents/${encodeURIComponent(documentId)}`)
  return parseJsonOrThrow<DocumentDetail>(response, 'Failed to load document details.')
}

export async function uploadDocument(file: File): Promise<DocumentDetail> {
  const formData = new FormData()
  formData.append('file', file)

  const response = await fetch(`${API_BASE}/api/documents/upload`, {
    method: 'POST',
    body: formData,
  })
  return parseJsonOrThrow<DocumentDetail>(response, 'PDF upload failed.')
}

export async function deleteDocument(documentId: string): Promise<void> {
  const response = await fetch(`${API_BASE}/api/documents/${encodeURIComponent(documentId)}`, {
    method: 'DELETE',
  })
  await parseJsonOrThrow<{ document_id: string; deleted: boolean }>(
    response,
    'Failed to delete document.',
  )
}
