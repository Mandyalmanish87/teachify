import type { DocumentDetail, DocumentSummary, HealthStatus } from '../types/document'
import { API_BASE, parseJsonOrThrow } from './client'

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
