import type {
  DocumentKnowledgeResponse,
  KnowledgeGraphResponse,
  UnderstandingJobStatus,
} from '../types/knowledge'
import { API_BASE, parseJsonOrThrow } from './client'

export async function getDocumentUnderstandingStatus(
  documentId: string,
): Promise<UnderstandingJobStatus | null> {
  try {
    const response = await fetch(
      `${API_BASE}/api/documents/${encodeURIComponent(documentId)}/understanding`,
    )
    if (!response || response.status === 404) return null
    return await parseJsonOrThrow<UnderstandingJobStatus>(
      response,
      'Failed to load understanding status.',
    )
  } catch {
    return null
  }
}

export async function getDocumentKnowledge(
  documentId: string,
): Promise<DocumentKnowledgeResponse | null> {
  try {
    const response = await fetch(
      `${API_BASE}/api/documents/${encodeURIComponent(documentId)}/knowledge`,
    )
    if (!response || response.status === 404) return null
    return await parseJsonOrThrow<DocumentKnowledgeResponse>(
      response,
      'Failed to load document knowledge structure.',
    )
  } catch (err) {
    if (err instanceof Error && err.message.includes('not been generated')) {
      return null
    }
    throw err
  }
}

export async function understandDocument(
  documentId: string,
  options?: { force?: boolean; resume?: boolean },
): Promise<DocumentKnowledgeResponse> {
  const response = await fetch(
    `${API_BASE}/api/documents/${encodeURIComponent(documentId)}/understand`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        force: options?.force ?? false,
        resume: options?.resume ?? true,
      }),
    },
  )
  return parseJsonOrThrow<DocumentKnowledgeResponse>(
    response,
    'Document understanding analysis failed.',
  )
}

export async function retryDocumentUnderstanding(
  documentId: string,
  force = false,
): Promise<DocumentKnowledgeResponse> {
  const response = await fetch(
    `${API_BASE}/api/documents/${encodeURIComponent(documentId)}/understanding/retry?force=${force ? 'true' : 'false'}`,
    {
      method: 'POST',
    },
  )
  return parseJsonOrThrow<DocumentKnowledgeResponse>(
    response,
    'Retrying document understanding failed.',
  )
}

export async function getDocumentKnowledgeGraph(
  documentId: string,
): Promise<KnowledgeGraphResponse | null> {
  try {
    const response = await fetch(
      `${API_BASE}/api/documents/${encodeURIComponent(documentId)}/knowledge-graph`,
    )
    if (!response || response.status === 404) return null
    return await parseJsonOrThrow<KnowledgeGraphResponse>(
      response,
      'Failed to load prerequisite graph.',
    )
  } catch {
    return null
  }
}
