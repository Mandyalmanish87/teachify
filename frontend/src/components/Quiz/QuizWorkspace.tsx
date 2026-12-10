import { useCallback, useEffect, useState } from 'react'
import {
  deleteQuiz,
  fetchDocumentQuizAnalytics,
  generateQuiz,
  getQuizAttempt,
  getQuizAttemptResults,
  listDocumentQuizzes,
  retryQuizAttempt,
  saveQuizAnswer,
  startQuizAttempt,
  submitQuizAttempt,
} from '../../api/quizzes'
import type { DocumentSection } from '../../types/document'
import type { CurriculumLesson } from '../../types/curriculum'
import type { KnowledgeTopic } from '../../types/knowledge'
import type { LectureSummary } from '../../types/lecture'
import type {
  DocumentQuizAnalyticsResponse,
  QuizAttemptDetailResponse,
  QuizGenerateRequest,
  QuizMode,
  QuizResultSummary,
  QuizSummary,
  RetryFilter,
  StudentAnswerResponse,
} from '../../types/quiz'
import { QuizHubView } from './QuizHubView'
import { QuizPlayerView } from './QuizPlayerView'
import { QuizResultsReviewView } from './QuizResultsReviewView'

interface QuizWorkspaceProps {
  documentId: string
  documentFilename: string
  sections: DocumentSection[]
  topics: KnowledgeTopic[]
  curriculumLessons: CurriculumLesson[]
  lectures: LectureSummary[]
  activeLectureId: string | null
  activeCurriculumId: string | null
  activeLessonId: string | null
  onInspectPage: (pageNumber: number) => void
  onAskTutor: (prompt: string) => void
  onJumpToLecture?: (segmentId?: string | null) => void
}

type ActiveSubView =
  | { kind: 'hub' }
  | { kind: 'attempt'; bundle: QuizAttemptDetailResponse }
  | { kind: 'results'; results: QuizResultSummary }

function storageKeyForDoc(docId: string): string {
  return `ais_quiz_session_${docId}`
}

export function QuizWorkspace({
  documentId,
  documentFilename,
  sections,
  topics,
  curriculumLessons,
  lectures,
  activeLectureId,
  activeCurriculumId,
  activeLessonId,
  onInspectPage,
  onAskTutor,
  onJumpToLecture,
}: QuizWorkspaceProps) {
  const [quizzes, setQuizzes] = useState<QuizSummary[]>([])
  const [analytics, setAnalytics] = useState<DocumentQuizAnalyticsResponse | null>(null)
  const [loading, setLoading] = useState<boolean>(false)
  const [generating, setGenerating] = useState<boolean>(false)
  const [savingQuestionId, setSavingQuestionId] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState<boolean>(false)
  const [error, setError] = useState<string>('')
  const [subView, setSubView] = useState<ActiveSubView>({ kind: 'hub' })

  const persistSession = useCallback(
    (state: { kind: 'attempt' | 'results'; attemptId: string } | null) => {
      try {
        const key = storageKeyForDoc(documentId)
        if (!state) {
          window.localStorage.removeItem(key)
        } else {
          window.localStorage.setItem(key, JSON.stringify(state))
        }
      } catch {
        // Ignore storage unavailable errors
      }
    },
    [documentId],
  )

  const loadHubData = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [quizList, docAnalytics] = await Promise.all([
        listDocumentQuizzes(documentId),
        fetchDocumentQuizAnalytics(documentId),
      ])
      setQuizzes(quizList)
      setAnalytics(docAnalytics)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load quizzes.')
    } finally {
      setLoading(false)
    }
  }, [documentId])

  useEffect(() => {
    let cancelled = false
    setSubView({ kind: 'hub' })

    async function hydrate() {
      await loadHubData()
      try {
        const raw = window.localStorage.getItem(storageKeyForDoc(documentId))
        if (!raw || cancelled) return
        const parsed = JSON.parse(raw) as { kind?: string; attemptId?: string }
        if (!parsed?.attemptId) return
        if (parsed.kind === 'attempt') {
          const bundle = await getQuizAttempt(parsed.attemptId)
          if (cancelled) return
          if (bundle.attempt.status === 'in_progress') {
            setSubView({ kind: 'attempt', bundle })
          } else {
            const res = await getQuizAttemptResults(bundle.attempt.id)
            if (!cancelled) {
              persistSession({ kind: 'results', attemptId: bundle.attempt.id })
              setSubView({ kind: 'results', results: res })
            }
          }
        } else if (parsed.kind === 'results') {
          const res = await getQuizAttemptResults(parsed.attemptId)
          if (!cancelled) setSubView({ kind: 'results', results: res })
        }
      } catch {
        // Stale or deleted attempt ID -> stay safely on Hub
        persistSession(null)
      }
    }

    void hydrate()
    return () => {
      cancelled = true
    }
  }, [documentId, loadHubData, persistSession])

  async function handleGenerateQuiz(req: QuizGenerateRequest) {
    setGenerating(true)
    setError('')
    try {
      await generateQuiz(req)
      await loadHubData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate quiz.')
    } finally {
      setGenerating(false)
    }
  }

  async function handleStartQuiz(quizId: string, mode: QuizMode) {
    setError('')
    try {
      const bundle = await startQuizAttempt(quizId, { mode })
      persistSession({ kind: 'attempt', attemptId: bundle.attempt.id })
      setSubView({ kind: 'attempt', bundle })
      void loadHubData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start quiz attempt.')
    }
  }

  async function handleResumeAttempt(attemptId: string) {
    setError('')
    try {
      const bundle = await getQuizAttempt(attemptId)
      if (bundle.attempt.status === 'in_progress') {
        persistSession({ kind: 'attempt', attemptId: bundle.attempt.id })
        setSubView({ kind: 'attempt', bundle })
      } else {
        const res = await getQuizAttemptResults(bundle.attempt.id)
        persistSession({ kind: 'results', attemptId: bundle.attempt.id })
        setSubView({ kind: 'results', results: res })
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to resume quiz attempt.')
    }
  }

  async function handleViewResults(attemptId: string) {
    setError('')
    try {
      const results = await getQuizAttemptResults(attemptId)
      persistSession({ kind: 'results', attemptId })
      setSubView({ kind: 'results', results })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to open quiz results.')
    }
  }

  async function handleDeleteQuiz(quizId: string) {
    setError('')
    try {
      await deleteQuiz(quizId)
      await loadHubData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete quiz.')
    }
  }

  async function handleSaveAnswer(
    questionId: string,
    payload: {
      response?: StudentAnswerResponse
      flagged_for_review?: boolean
      check_answer?: boolean
    },
  ) {
    if (subView.kind !== 'attempt') return
    const attemptId = subView.bundle.attempt.id
    setSavingQuestionId(questionId)
    setError('')
    try {
      const updatedAns = await saveQuizAnswer(attemptId, questionId, payload)
      setSubView((prev) => {
        if (prev.kind !== 'attempt') return prev
        const existingIdx = prev.bundle.answers.findIndex((a) => a.question_id === questionId)
        const nextAnswers =
          existingIdx >= 0
            ? prev.bundle.answers.map((a, i) => (i === existingIdx ? updatedAns : a))
            : [...prev.bundle.answers, updatedAns]
        return {
          kind: 'attempt',
          bundle: {
            ...prev.bundle,
            answers: nextAnswers,
          },
        }
      })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save answer.')
      // Refresh attempt state in case timer expired on backend
      try {
        const latest = await getQuizAttempt(attemptId)
        if (latest.attempt.status !== 'in_progress') {
          const results = await getQuizAttemptResults(attemptId)
          persistSession({ kind: 'results', attemptId })
          setSubView({ kind: 'results', results })
          void loadHubData()
        }
      } catch {
        // Keep current error notice
      }
    } finally {
      setSavingQuestionId(null)
    }
  }

  async function handleSubmitAttempt(useAiGrading: boolean) {
    if (subView.kind !== 'attempt') return
    const attemptId = subView.bundle.attempt.id
    setSubmitting(true)
    setError('')
    try {
      const results = await submitQuizAttempt(attemptId, { use_ai_grading: useAiGrading })
      persistSession({ kind: 'results', attemptId })
      setSubView({ kind: 'results', results })
      void loadHubData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to submit quiz.')
    } finally {
      setSubmitting(false)
    }
  }

  async function handleRetry(filter: RetryFilter) {
    if (subView.kind !== 'results') return
    setError('')
    try {
      const nextBundle = await retryQuizAttempt(subView.results.attempt.id, {
        retry_filter: filter,
        mode: 'practice',
      })
      persistSession({ kind: 'attempt', attemptId: nextBundle.attempt.id })
      setSubView({ kind: 'attempt', bundle: nextBundle })
      void loadHubData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start retry attempt.')
    }
  }

  function handleBackToHub() {
    persistSession(null)
    setError('')
    setSubView({ kind: 'hub' })
    void loadHubData()
  }

  if (subView.kind === 'attempt') {
    return (
      <QuizPlayerView
        bundle={subView.bundle}
        sections={sections}
        savingQuestionId={savingQuestionId}
        submitting={submitting}
        error={error}
        onSaveAnswer={handleSaveAnswer}
        onSubmitAttempt={handleSubmitAttempt}
        onBackToHub={handleBackToHub}
        onInspectPage={onInspectPage}
      />
    )
  }

  if (subView.kind === 'results') {
    return (
      <QuizResultsReviewView
        results={subView.results}
        sections={sections}
        onBackToHub={handleBackToHub}
        onRetry={handleRetry}
        onInspectPage={onInspectPage}
        onAskTutor={onAskTutor}
        onJumpToLecture={onJumpToLecture}
      />
    )
  }

  return (
    <QuizHubView
      documentId={documentId}
      documentFilename={documentFilename}
      topics={topics}
      curriculumLessons={curriculumLessons}
      lectures={lectures}
      activeLectureId={activeLectureId}
      activeCurriculumId={activeCurriculumId}
      activeLessonId={activeLessonId}
      quizzes={quizzes}
      analytics={analytics}
      loading={loading}
      generating={generating}
      error={error}
      onGenerateQuiz={handleGenerateQuiz}
      onStartQuiz={handleStartQuiz}
      onResumeAttempt={handleResumeAttempt}
      onViewResults={handleViewResults}
      onDeleteQuiz={handleDeleteQuiz}
      onRefresh={loadHubData}
    />
  )
}
