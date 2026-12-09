import type {
  AIProviderStatus,
  GroundedAnswerRequest,
  GroundedAnswerResponse,
} from '../types/qa'
import { API_BASE, parseJsonOrThrow } from './client'

export async function fetchAIStatus(): Promise<AIProviderStatus> {
  const response = await fetch(`${API_BASE}/api/ai/status`)
  return parseJsonOrThrow<AIProviderStatus>(
    response,
    'Failed to inspect AI provider status.',
  )
}

export async function askDocumentQuestion(
  payload: GroundedAnswerRequest,
  signal?: AbortSignal,
): Promise<GroundedAnswerResponse> {
  const response = await fetch(`${API_BASE}/api/ai/ask`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  })
  return parseJsonOrThrow<GroundedAnswerResponse>(
    response,
    'Failed to generate grounded AI explanation.',
  )
}
