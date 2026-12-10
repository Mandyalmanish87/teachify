import type {
  DocumentQuizAnalyticsResponse,
  QuizAttemptDetailResponse,
  QuizDetailResponse,
  QuizGenerateRequest,
  QuizMode,
  QuizResultSummary,
  QuizSummary,
  RetryFilter,
  SavedAnswerState,
  StudentAnswerResponse,
} from '../types/quiz'
import { API_BASE, parseJsonOrThrow } from './client'

export async function generateQuiz(
  payload: QuizGenerateRequest,
): Promise<QuizDetailResponse> {
  const response = await fetch(`${API_BASE}/api/quizzes/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return parseJsonOrThrow<QuizDetailResponse>(
    response,
    'Failed to generate grounded quiz.',
  )
}

export async function listDocumentQuizzes(
  documentId: string,
): Promise<QuizSummary[]> {
  const response = await fetch(
    `${API_BASE}/api/documents/${encodeURIComponent(documentId)}/quizzes`,
  )
  return parseJsonOrThrow<QuizSummary[]>(
    response,
    'Failed to load quizzes for this document.',
  )
}

export async function getQuizDetail(quizId: string): Promise<QuizDetailResponse> {
  const response = await fetch(`${API_BASE}/api/quizzes/${encodeURIComponent(quizId)}`)
  return parseJsonOrThrow<QuizDetailResponse>(
    response,
    'Failed to load quiz details.',
  )
}

export async function deleteQuiz(quizId: string): Promise<{ deleted: boolean; quiz_id: string }> {
  const response = await fetch(`${API_BASE}/api/quizzes/${encodeURIComponent(quizId)}`, {
    method: 'DELETE',
  })
  return parseJsonOrThrow<{ deleted: boolean; quiz_id: string }>(
    response,
    'Failed to delete quiz.',
  )
}

export async function startQuizAttempt(
  quizId: string,
  payload: {
    mode?: QuizMode
    time_limit_seconds?: number | null
    randomize_question_order?: boolean
    randomize_option_order?: boolean
    parent_attempt_id?: string | null
    retry_filter?: RetryFilter
  } = {},
): Promise<QuizAttemptDetailResponse> {
  const response = await fetch(
    `${API_BASE}/api/quizzes/${encodeURIComponent(quizId)}/attempts`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  )
  return parseJsonOrThrow<QuizAttemptDetailResponse>(
    response,
    'Failed to start quiz attempt.',
  )
}

export async function getQuizAttempt(
  attemptId: string,
): Promise<QuizAttemptDetailResponse> {
  const response = await fetch(
    `${API_BASE}/api/quiz-attempts/${encodeURIComponent(attemptId)}`,
  )
  return parseJsonOrThrow<QuizAttemptDetailResponse>(
    response,
    'Failed to load quiz attempt.',
  )
}

export async function saveQuizAnswer(
  attemptId: string,
  questionId: string,
  payload: {
    response?: StudentAnswerResponse
    flagged_for_review?: boolean
    check_answer?: boolean
    time_spent_seconds?: number
    use_ai_grading?: boolean
  },
): Promise<SavedAnswerState> {
  const response = await fetch(
    `${API_BASE}/api/quiz-attempts/${encodeURIComponent(attemptId)}/answers/${encodeURIComponent(questionId)}`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  )
  return parseJsonOrThrow<SavedAnswerState>(
    response,
    'Failed to save answer.',
  )
}

export async function submitQuizAttempt(
  attemptId: string,
  payload: { use_ai_grading?: boolean } = {},
): Promise<QuizResultSummary> {
  const response = await fetch(
    `${API_BASE}/api/quiz-attempts/${encodeURIComponent(attemptId)}/submit`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  )
  return parseJsonOrThrow<QuizResultSummary>(
    response,
    'Failed to submit quiz attempt.',
  )
}

export async function getQuizAttemptResults(
  attemptId: string,
): Promise<QuizResultSummary> {
  const response = await fetch(
    `${API_BASE}/api/quiz-attempts/${encodeURIComponent(attemptId)}/results`,
  )
  return parseJsonOrThrow<QuizResultSummary>(
    response,
    'Failed to load quiz results.',
  )
}

export async function retryQuizAttempt(
  attemptId: string,
  payload: {
    retry_filter?: RetryFilter
    mode?: QuizMode
    time_limit_seconds?: number | null
  } = {},
): Promise<QuizAttemptDetailResponse> {
  const response = await fetch(
    `${API_BASE}/api/quiz-attempts/${encodeURIComponent(attemptId)}/retry`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  )
  return parseJsonOrThrow<QuizAttemptDetailResponse>(
    response,
    'Failed to start retry attempt.',
  )
}

export async function fetchDocumentQuizAnalytics(
  documentId: string,
): Promise<DocumentQuizAnalyticsResponse> {
  const response = await fetch(
    `${API_BASE}/api/documents/${encodeURIComponent(documentId)}/quiz-analytics`,
  )
  return parseJsonOrThrow<DocumentQuizAnalyticsResponse>(
    response,
    'Failed to load quiz analytics.',
  )
}
