import type {
  DocumentDetail,
  DocumentExtractionInfo,
  DocumentOutlineResponse,
  DocumentPagesResponse,
  DocumentSummary,
  HealthStatus,
} from '../types/document'
import { API_BASE, ApiError, parseJsonOrThrow } from './client'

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

export async function getDocumentExtraction(
  documentId: string,
): Promise<DocumentExtractionInfo> {
  const response = await fetch(
    `${API_BASE}/api/documents/${encodeURIComponent(documentId)}/extraction`,
  )
  return parseJsonOrThrow<DocumentExtractionInfo>(
    response,
    'Failed to load document extraction metadata.',
  )
}

export async function extractDocument(
  documentId: string,
  force = false,
): Promise<DocumentExtractionInfo> {
  const response = await fetch(
    `${API_BASE}/api/documents/${encodeURIComponent(documentId)}/extract`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ force }),
    },
  )
  return parseJsonOrThrow<DocumentExtractionInfo>(
    response,
    'PDF extraction failed.',
  )
}

export async function getDocumentPages(
  documentId: string,
  offset = 0,
  limit = 50,
): Promise<DocumentPagesResponse> {
  const response = await fetch(
    `${API_BASE}/api/documents/${encodeURIComponent(documentId)}/pages?offset=${offset}&limit=${limit}`,
  )
  return parseJsonOrThrow<DocumentPagesResponse>(
    response,
    'Failed to load extracted pages.',
  )
}

export async function getDocumentOutline(
  documentId: string,
): Promise<DocumentOutlineResponse> {
  const response = await fetch(
    `${API_BASE}/api/documents/${encodeURIComponent(documentId)}/outline`,
  )
  return parseJsonOrThrow<DocumentOutlineResponse>(
    response,
    'Failed to load document outline.',
  )
}

export interface UploadDocumentOptions {
  onProgress?: (percent: number) => void
}

export function uploadDocument(
  file: File,
  options?: UploadDocumentOptions,
): Promise<DocumentDetail> {
  return new Promise<DocumentDetail>((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${API_BASE}/api/documents/upload`)
    xhr.withCredentials = true

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total > 0) {
        const percent = Math.min(100, Math.round((event.loaded / event.total) * 100))
        options?.onProgress?.(percent)
      }
    }

    xhr.onload = () => {
      let payload: unknown = null
      try {
        payload = xhr.responseText ? JSON.parse(xhr.responseText) : null
      } catch {
        if (xhr.status < 200 || xhr.status >= 300) {
          reject(new ApiError(`PDF upload failed (HTTP ${xhr.status})`, xhr.status))
          return
        }
        reject(new ApiError('Server returned an unreadable response.', xhr.status || 500))
        return
      }

      if (xhr.status < 200 || xhr.status >= 300) {
        const obj =
          typeof payload === 'object' && payload !== null
            ? (payload as Record<string, unknown>)
            : {}
        const detail = obj.detail ? String(obj.detail) : 'PDF upload failed.'
        const code = obj.code ? String(obj.code) : 'api_error'
        reject(new ApiError(detail, xhr.status, code))
        return
      }

      options?.onProgress?.(100)
      resolve(payload as DocumentDetail)
    }

    xhr.onerror = () => {
      reject(
        new ApiError(
          'Network error while uploading PDF. Please check backend connectivity and retry.',
          0,
          'network_error',
        ),
      )
    }

    xhr.onabort = () => {
      reject(new ApiError('PDF upload was cancelled.', 0, 'upload_aborted'))
    }

    const formData = new FormData()
    formData.append('file', file)
    xhr.send(formData)
  })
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
