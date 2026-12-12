import type {
  ClassroomDeckDetailResponse,
  ClassroomDeckScenesResponse,
  ClassroomRunCreateRequest,
  ClassroomRunEvent,
  ClassroomRunEventsResponse,
  ClassroomRunResponse,
  OutlineConfirmRequest,
} from '../types/classroomRun'
import { API_BASE, ApiError, parseJsonOrThrow } from './client'

export async function createClassroomRun(
  payload: ClassroomRunCreateRequest,
): Promise<ClassroomRunResponse> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (payload.idempotency_key) {
    headers['Idempotency-Key'] = payload.idempotency_key
  }
  const response = await fetch(`${API_BASE}/api/classroom-runs`, {
    method: 'POST',
    credentials: 'include',
    headers,
    body: JSON.stringify(payload),
  })
  return parseJsonOrThrow<ClassroomRunResponse>(
    response,
    'Failed to start classroom generation run.',
  )
}

export async function listClassroomRuns(
  documentId?: string,
): Promise<ClassroomRunResponse[]> {
  const query = documentId ? `?document_id=${encodeURIComponent(documentId)}` : ''
  const response = await fetch(`${API_BASE}/api/classroom-runs${query}`, {
    credentials: 'include',
  })
  return parseJsonOrThrow<ClassroomRunResponse[]>(
    response,
    'Failed to load classroom generation runs.',
  )
}

export async function getClassroomRun(runId: string): Promise<ClassroomRunResponse> {
  const response = await fetch(
    `${API_BASE}/api/classroom-runs/${encodeURIComponent(runId)}`,
    { credentials: 'include' },
  )
  return parseJsonOrThrow<ClassroomRunResponse>(
    response,
    'Failed to fetch classroom generation status.',
  )
}

export async function listClassroomRunEvents(
  runId: string,
  afterSeq = 0,
): Promise<ClassroomRunEventsResponse> {
  const response = await fetch(
    `${API_BASE}/api/classroom-runs/${encodeURIComponent(runId)}/events?after_seq=${encodeURIComponent(String(afterSeq))}`,
    { credentials: 'include' },
  )
  return parseJsonOrThrow<ClassroomRunEventsResponse>(
    response,
    'Failed to load run events.',
  )
}

export async function confirmClassroomOutline(
  runId: string,
  payload: OutlineConfirmRequest,
): Promise<ClassroomRunResponse> {
  const response = await fetch(
    `${API_BASE}/api/classroom-runs/${encodeURIComponent(runId)}/outline/confirm`,
    {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  )
  return parseJsonOrThrow<ClassroomRunResponse>(
    response,
    'Failed to confirm classroom outline.',
  )
}

export async function pauseClassroomRun(runId: string): Promise<ClassroomRunResponse> {
  const response = await fetch(
    `${API_BASE}/api/classroom-runs/${encodeURIComponent(runId)}/pause`,
    {
      method: 'POST',
      credentials: 'include',
    },
  )
  return parseJsonOrThrow<ClassroomRunResponse>(response, 'Failed to pause generation.')
}

export async function resumeClassroomRun(runId: string): Promise<ClassroomRunResponse> {
  const response = await fetch(
    `${API_BASE}/api/classroom-runs/${encodeURIComponent(runId)}/resume`,
    {
      method: 'POST',
      credentials: 'include',
    },
  )
  return parseJsonOrThrow<ClassroomRunResponse>(response, 'Failed to resume generation.')
}

export async function cancelClassroomRun(runId: string): Promise<ClassroomRunResponse> {
  const response = await fetch(
    `${API_BASE}/api/classroom-runs/${encodeURIComponent(runId)}/cancel`,
    {
      method: 'POST',
      credentials: 'include',
    },
  )
  return parseJsonOrThrow<ClassroomRunResponse>(response, 'Failed to cancel generation.')
}

export async function getClassroomDeck(deckId: string): Promise<ClassroomDeckDetailResponse> {
  const response = await fetch(
    `${API_BASE}/api/classroom-decks/${encodeURIComponent(deckId)}`,
    { credentials: 'include' },
  )
  return parseJsonOrThrow<ClassroomDeckDetailResponse>(
    response,
    'Failed to load classroom deck.',
  )
}

export async function getClassroomDeckScenes(
  deckId: string,
): Promise<ClassroomDeckScenesResponse> {
  const response = await fetch(
    `${API_BASE}/api/classroom-decks/${encodeURIComponent(deckId)}/scenes`,
    { credentials: 'include' },
  )
  return parseJsonOrThrow<ClassroomDeckScenesResponse>(
    response,
    'Failed to load classroom scenes.',
  )
}

const STREAM_EVENT_TYPES = [
  'run_created',
  'stage_changed',
  'outline_ready',
  'outline_confirmed',
  'scene_completed',
  'scene_failed',
  'run_paused',
  'run_resumed',
  'run_interrupted',
  'run_failed',
  'run_cancelled',
  'run_completed',
] as const

export interface ClassroomStreamCallbacks {
  initialAfterSeq?: number
  onEvent: (event: ClassroomRunEvent) => void
  onConnectionChange?: (state: 'connected' | 'reconnecting' | 'closed' | 'auth_expired') => void
  onError?: (err: Error) => void
}

/**
 * Subscribe to a run's SSE stream with deduplication by sequence_number,
 * resilient reconnection catch-up, and expired-session detection.
 */
export function subscribeClassroomRunStream(
  runId: string,
  callbacks: ClassroomStreamCallbacks,
): () => void {
  let closed = false
  let lastSeq = callbacks.initialAfterSeq ?? 0
  let reconnectTimer: number | null = null
  let activeSource: EventSource | null = null

  function emitParsedEvent(eventType: string, rawData: string, lastEventId?: string) {
    try {
      const payload = JSON.parse(rawData) as Record<string, unknown>
      const seqCandidate = Number(
        lastEventId && /^\d+$/.test(lastEventId)
          ? lastEventId
          : payload.sequence_number,
      )
      if (!Number.isFinite(seqCandidate) || seqCandidate <= lastSeq) {
        return
      }
      lastSeq = seqCandidate
      callbacks.onEvent({
        id: `sse_${runId}_${seqCandidate}`,
        run_id: runId,
        sequence_number: seqCandidate,
        event_type: eventType,
        payload,
        created_at: new Date().toISOString(),
      })
    } catch {
      // Ignore malformed chunk without terminating live subscription
    }
  }

  async function syncCatchupAndCheckAuth(): Promise<boolean> {
    try {
      const res = await listClassroomRunEvents(runId, lastSeq)
      for (const ev of res.events) {
        if (ev.sequence_number > lastSeq) {
          lastSeq = ev.sequence_number
          callbacks.onEvent(ev)
        }
      }
      if (res.status === 'completed' || res.status === 'failed' || res.status === 'cancelled') {
        callbacks.onConnectionChange?.('closed')
        return false
      }
      return true
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        callbacks.onConnectionChange?.('auth_expired')
        callbacks.onError?.(err)
        return false
      }
      return true
    }
  }

  function connect() {
    if (closed) return
    if (typeof EventSource === 'undefined') {
      callbacks.onConnectionChange?.('closed')
      return
    }

    const url = `${API_BASE}/api/classroom-runs/${encodeURIComponent(runId)}/stream?after_seq=${encodeURIComponent(String(lastSeq))}`
    const source = new EventSource(url, { withCredentials: true })
    activeSource = source

    source.onopen = () => {
      if (!closed) callbacks.onConnectionChange?.('connected')
    }

    for (const typeName of STREAM_EVENT_TYPES) {
      source.addEventListener(typeName, (raw) => {
        const msg = raw as MessageEvent<string>
        emitParsedEvent(typeName, msg.data, msg.lastEventId)
      })
    }

    source.onerror = () => {
      source.close()
      activeSource = null
      if (closed) return
      callbacks.onConnectionChange?.('reconnecting')
      void syncCatchupAndCheckAuth().then((shouldContinue) => {
        if (!closed && shouldContinue) {
          reconnectTimer = window.setTimeout(connect, 1200)
        }
      })
    }
  }

  connect()

  return () => {
    closed = true
    if (reconnectTimer !== null) {
      window.clearTimeout(reconnectTimer)
    }
    if (activeSource) {
      activeSource.close()
      activeSource = null
    }
    callbacks.onConnectionChange?.('closed')
  }
}
