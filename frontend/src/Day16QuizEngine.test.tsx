import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QuizWorkspace } from './components/Quiz/QuizWorkspace'
import type { DocumentSection } from './types/document'
import type {
  DocumentQuizAnalyticsResponse,
  QuizAttemptDetailResponse,
  QuizDetailResponse,
  QuizResultSummary,
  QuizSummary,
} from './types/quiz'

const SECTIONS: DocumentSection[] = [
  {
    id: 'sec_1',
    title: 'Voltage-Divider Bias',
    level: 1,
    page_start: 1,
    page_end: 5,
    order_index: 0,
    source: 'toc',
    excerpt: 'Voltage-divider bias network analysis.',
  },
]

const SAMPLE_QUIZ_SUMMARY: QuizSummary = {
  id: 'quiz_bjt_1',
  document_id: 'doc_quiz_16',
  curriculum_id: 'cur_1',
  lesson_id: 'les_1',
  lecture_id: 'lec_1',
  topic_ids: ['top_1'],
  title: 'Voltage-Divider Bias · Core Quiz',
  description: 'Verified BJT practice quiz.',
  preset: 'quick_5',
  scope: 'lecture',
  difficulty: 'mixed',
  default_mode: 'practice',
  question_count: 5,
  total_points: 8,
  time_limit_seconds: 300,
  negative_marking_enabled: true,
  negative_marking_fraction: 0.25,
  randomize_question_order: false,
  randomize_option_order: true,
  question_types: ['single_choice', 'numerical', 'fill_blank', 'sequence_ordering', 'conceptual_reasoning'],
  focus_prompt: '',
  status: 'ready',
  provider: 'gemini',
  model: 'gemini-3.7-flash',
  generation_note: '',
  attempt_count: 0,
  latest_attempt: null,
  best_accuracy_percent: null,
  created_at: '2026-12-10T01:00:00Z',
  updated_at: '2026-12-10T01:00:00Z',
}

const PUBLIC_QUESTIONS = [
  {
    id: 'qq_1',
    quiz_id: 'quiz_bjt_1',
    order_index: 0,
    question_type: 'single_choice' as const,
    difficulty: 'easy' as const,
    points: 1,
    negative_points: 0.25,
    prompt: 'What voltage drop appears across a forward-biased silicon base-emitter junction?',
    prompt_latex: 'V_{BE} \\approx ?',
    visual_component: null,
    topic_id: 'top_1',
    topic_title: 'Base Loop Fundamentals',
    concept_ids: [],
    equation_ids: [],
    options: [
      { id: 'opt_a', text: '0.7 V' },
      { id: 'opt_b', text: '5.0 V' },
    ],
    blanks: [],
    hint: 'Standard silicon junction turn-on threshold.',
    source_refs: [{ document_id: 'doc_quiz_16', page_number: 2, section_id: 'sec_1', quote_snippet: 'VBE = 0.7 V' }],
    lecture_id: 'lec_1',
    lecture_segment_id: 'seg_1',
  },
  {
    id: 'qq_2',
    quiz_id: 'quiz_bjt_1',
    order_index: 1,
    question_type: 'numerical' as const,
    difficulty: 'medium' as const,
    points: 2,
    negative_points: 0.5,
    prompt: 'Calculate collector current IC for VE = 2.43 V and RE = 1 kOhm.',
    prompt_latex: 'I_E = \\frac{V_E}{R_E}',
    visual_component: null,
    topic_id: 'top_1',
    topic_title: 'Divider Bias Calculations',
    concept_ids: [],
    equation_ids: [],
    options: [],
    blanks: [],
    hint: 'Divide emitter voltage by 1 kOhm.',
    source_refs: [{ document_id: 'doc_quiz_16', page_number: 2, section_id: 'sec_1', quote_snippet: 'IC = 2.43 mA' }],
    lecture_id: 'lec_1',
    lecture_segment_id: 'seg_1',
  },
  {
    id: 'qq_3',
    quiz_id: 'quiz_bjt_1',
    order_index: 2,
    question_type: 'sequence_ordering' as const,
    difficulty: 'medium' as const,
    points: 2,
    negative_points: 0.5,
    prompt: 'Order the steps for Thevenin divider analysis.',
    prompt_latex: null,
    visual_component: null,
    topic_id: 'top_1',
    topic_title: 'Thevenin Reduction',
    concept_ids: [],
    equation_ids: [],
    options: [
      { id: 's2', text: 'Compute RTH = R1 || R2' },
      { id: 's1', text: 'Disconnect transistor base' },
    ],
    blanks: [],
    hint: 'Open the base first.',
    source_refs: [{ document_id: 'doc_quiz_16', page_number: 3, section_id: 'sec_1', quote_snippet: 'Step 1' }],
    lecture_id: 'lec_1',
    lecture_segment_id: 'seg_2',
  },
]

const EMPTY_ANALYTICS: DocumentQuizAnalyticsResponse = {
  document_id: 'doc_quiz_16',
  total_quizzes: 0,
  total_completed_attempts: 0,
  average_accuracy_percent: null,
  best_accuracy_percent: null,
  total_questions_answered: 0,
  recent_attempts: [],
  topic_mastery: [],
  difficulty_mastery: [],
  weak_topics: [],
}

describe('Day 16 Complete Quiz Engine UI', () => {
  beforeEach(() => {
    window.localStorage.clear()
    vi.restoreAllMocks()
  })

  afterEach(() => {
    window.localStorage.clear()
  })

  it('generates quizzes, supports Practice Check Answer & Ordering controls, and handles confidential Assessment reload & results + Tutor handoff', async () => {
    const user = userEvent.setup()
    const onInspectPage = vi.fn()
    const onAskTutor = vi.fn()
    const onJumpToLecture = vi.fn()

    let quizzesList: QuizSummary[] = []
    let activeMode: 'practice' | 'assessment' = 'practice'
    let currentAttemptStatus: 'in_progress' | 'submitted' = 'in_progress'
    let savedMap: Record<string, any> = {}

    const attemptBundle = (): QuizAttemptDetailResponse => ({
      quiz: SAMPLE_QUIZ_SUMMARY,
      attempt: {
        id: activeMode === 'practice' ? 'qa_practice' : 'qa_assess',
        quiz_id: SAMPLE_QUIZ_SUMMARY.id,
        document_id: 'doc_quiz_16',
        mode: activeMode,
        status: currentAttemptStatus,
        parent_attempt_id: null,
        retry_filter: 'all',
        question_ids: PUBLIC_QUESTIONS.map((q) => q.id),
        time_limit_seconds: 300,
        started_at: '2026-12-10T01:00:00Z',
        expires_at: new Date(Date.now() + 300_000).toISOString(),
        remaining_seconds: 299,
        submitted_at: null,
        elapsed_seconds: 0,
        score: null,
        max_score: 5,
        accuracy_percent: null,
        correct_count: 0,
        partial_count: 0,
        wrong_count: 0,
        unanswered_count: 3,
        negative_deductions: 0,
        auto_submitted: false,
        answered_count: Object.keys(savedMap).length,
        flagged_count: 0,
      },
      questions: PUBLIC_QUESTIONS,
      answers: PUBLIC_QUESTIONS.map((q) => ({
        question_id: q.id,
        response: savedMap[q.id]?.response ?? {},
        flagged_for_review: Boolean(savedMap[q.id]?.flagged_for_review),
        checked_in_practice: Boolean(savedMap[q.id]?.checked_in_practice),
        has_answer: Boolean(savedMap[q.id]?.response),
        time_spent_seconds: 0,
        answered_at: null,
        updated_at: '2026-12-10T01:00:00Z',
        is_correct: savedMap[q.id]?.is_correct ?? null,
        is_partial: false,
        earned_points: savedMap[q.id]?.earned_points ?? null,
        grading_method: savedMap[q.id]?.grading_method ?? null,
        grading_feedback: savedMap[q.id]?.grading_feedback ?? null,
        answer_key: savedMap[q.id]?.answer_key ?? null,
        explanation: savedMap[q.id]?.explanation ?? null,
      })),
    })

    const finalizedResults: QuizResultSummary = {
      quiz: SAMPLE_QUIZ_SUMMARY,
      attempt: {
        ...attemptBundle().attempt,
        id: 'qa_assess',
        mode: 'assessment',
        status: 'submitted',
        score: 4.75,
        accuracy_percent: 95.0,
        correct_count: 2,
        partial_count: 0,
        wrong_count: 1,
        unanswered_count: 0,
        negative_deductions: 0.25,
        flagged_count: 1,
      },
      topic_breakdown: [
        {
          topic_id: 'top_1',
          topic_title: 'Divider Bias Calculations',
          question_count: 2,
          correct_count: 2,
          partial_count: 0,
          wrong_count: 0,
          unanswered_count: 0,
          earned_points: 3,
          max_points: 3,
          accuracy_percent: 100,
        },
        {
          topic_id: 'top_2',
          topic_title: 'Thevenin Reduction',
          question_count: 1,
          correct_count: 0,
          partial_count: 0,
          wrong_count: 1,
          unanswered_count: 0,
          earned_points: -0.25,
          max_points: 2,
          accuracy_percent: 0,
        },
      ],
      difficulty_breakdown: [
        { difficulty: 'easy', question_count: 1, correct_count: 1, earned_points: 1, max_points: 1, accuracy_percent: 100 },
        { difficulty: 'medium', question_count: 2, correct_count: 1, earned_points: 1.5, max_points: 4, accuracy_percent: 37.5 },
      ],
      weak_topics: ['Thevenin Reduction'],
      review_items: [
        {
          question: PUBLIC_QUESTIONS[0],
          student_answer: {
            question_id: 'qq_1',
            response: { selected_option_id: 'opt_a' },
            flagged_for_review: false,
            checked_in_practice: false,
            has_answer: true,
            time_spent_seconds: 12,
            updated_at: '2026-12-10T01:02:00Z',
            is_correct: true,
            is_partial: false,
            earned_points: 1,
            grading_method: 'deterministic',
            grading_feedback: 'Correct option selected.',
          },
          answer_key: {
            correct_option_id: 'opt_a',
            correct_option_ids: [],
            expected_answer: '0.7 V',
            accepted_keywords: [],
            min_keyword_matches: 1,
            tolerance: 5,
            tolerance_type: 'percent',
            expected_unit: '',
            accepted_units: [],
            blank_answers: {},
            rubric_points: [],
            correct_order_ids: [],
          },
          explanation: {
            summary: 'A forward-biased silicon BJT has approximately 0.7 V across VBE.',
            reasoning_steps: ['Standard active-mode approximation gives VBE ≈ 0.7 V.'],
            common_misconception: 'Using 0 V makes VE overestimate IE.',
            key_takeaway: 'Use VBE = 0.7 V for silicon BJTs.',
          },
        },
      ],
    }

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString()
      const method = (init?.method ?? 'GET').toUpperCase()

      if (url.endsWith('/api/documents/doc_quiz_16/quizzes')) {
        return new Response(JSON.stringify(quizzesList), { status: 200 })
      }
      if (url.endsWith('/api/documents/doc_quiz_16/quiz-analytics')) {
        return new Response(JSON.stringify(EMPTY_ANALYTICS), { status: 200 })
      }
      if (url.endsWith('/api/quizzes/generate') && method === 'POST') {
        quizzesList = [SAMPLE_QUIZ_SUMMARY]
        const detail: QuizDetailResponse = {
          quiz: SAMPLE_QUIZ_SUMMARY,
          questions: PUBLIC_QUESTIONS,
          attempts: [],
        }
        return new Response(JSON.stringify(detail), { status: 200 })
      }
      if (url.endsWith('/api/quizzes/quiz_bjt_1/attempts') && method === 'POST') {
        const body = JSON.parse(String(init?.body ?? '{}'))
        activeMode = body.mode ?? 'practice'
        currentAttemptStatus = 'in_progress'
        savedMap = {}
        return new Response(JSON.stringify(attemptBundle()), { status: 200 })
      }
      if (url.includes('/api/quiz-attempts/') && url.endsWith('/submit') && method === 'POST') {
        currentAttemptStatus = 'submitted'
        return new Response(JSON.stringify(finalizedResults), { status: 200 })
      }
      if (url.includes('/api/quiz-attempts/') && url.endsWith('/results')) {
        return new Response(JSON.stringify(finalizedResults), { status: 200 })
      }
      if (url.includes('/api/quiz-attempts/') && url.endsWith('/retry') && method === 'POST') {
        activeMode = 'practice'
        currentAttemptStatus = 'in_progress'
        savedMap = {}
        return new Response(JSON.stringify(attemptBundle()), { status: 200 })
      }
      if (url.includes('/api/quiz-attempts/') && url.includes('/answers/') && method === 'PATCH') {
        const qId = url.split('/answers/')[1]
        const body = JSON.parse(String(init?.body ?? '{}'))
        const checkedPractice = Boolean(body.check_answer && activeMode === 'practice')
        savedMap[qId] = {
          response: body.response ?? savedMap[qId]?.response ?? {},
          flagged_for_review: body.flagged_for_review ?? savedMap[qId]?.flagged_for_review ?? false,
          checked_in_practice: checkedPractice,
          is_correct: checkedPractice ? true : null,
          earned_points: checkedPractice ? 1 : null,
          grading_method: checkedPractice ? 'deterministic' : 'pending',
          grading_feedback: checkedPractice ? 'Correct option selected.' : '',
          answer_key: checkedPractice
            ? {
                correct_option_id: 'opt_a',
                correct_option_ids: [],
                expected_answer: '0.7 V',
                accepted_keywords: [],
                min_keyword_matches: 1,
                tolerance: 5,
                tolerance_type: 'percent',
                expected_unit: '',
                accepted_units: [],
                blank_answers: {},
                rubric_points: [],
                correct_order_ids: [],
              }
            : null,
          explanation: checkedPractice
            ? {
                summary: 'Forward silicon VBE drop is approximately 0.7 V.',
                reasoning_steps: ['Read VBE = 0.7 V on page 2.'],
                common_misconception: '',
                key_takeaway: 'Use 0.7 V.',
              }
            : null,
        }
        return new Response(
          JSON.stringify({
            question_id: qId,
            ...savedMap[qId],
            has_answer: true,
            is_partial: false,
            time_spent_seconds: 0,
            updated_at: '2026-12-10T01:01:00Z',
          }),
          { status: 200 },
        )
      }
      if (url.includes('/api/quiz-attempts/')) {
        return new Response(JSON.stringify(attemptBundle()), { status: 200 })
      }
      return new Response('{}', { status: 404 })
    })

    const { unmount } = render(
      <QuizWorkspace
        documentId="doc_quiz_16"
        documentFilename="BJT_Biasing.pdf"
        sections={SECTIONS}
        topics={[]}
        curriculumLessons={[]}
        lectures={[]}
        activeLectureId={null}
        activeCurriculumId={null}
        activeLessonId={null}
        onInspectPage={onInspectPage}
        onAskTutor={onAskTutor}
        onJumpToLecture={onJumpToLecture}
      />,
    )

    // 1. Hub Preset & Generate
    await waitFor(() => {
      expect(screen.getByText(/No completed quiz attempts recorded yet/i)).toBeInTheDocument()
    })
    await user.click(screen.getByRole('button', { name: /Quick Check \(5\)/i }))
    await user.click(screen.getByRole('button', { name: /Generate Quiz/i }))
    await waitFor(() => {
      expect(screen.getByText('Voltage-Divider Bias · Core Quiz')).toBeInTheDocument()
    })

    // 2. Start Practice Mode & Check Answer works with KaTeX + Citation
    await user.click(screen.getByRole('button', { name: /^Practice$/i }))
    await waitFor(() => {
      expect(screen.getByText('Practice Mode')).toBeInTheDocument()
    })
    await user.click(screen.getByLabelText(/0\.7 V/i))
    await user.click(screen.getByRole('button', { name: /Check Answer/i }))
    await waitFor(() => {
      expect(screen.getByTestId('practice-feedback-card')).toBeInTheDocument()
      expect(screen.getByText(/Forward silicon VBE drop/i)).toBeInTheDocument()
    })

    // Navigate to Q2 Numerical & Q3 Sequence Ordering
    await user.click(screen.getByRole('button', { name: /Next Question/i }))
    await waitFor(() => {
      expect(screen.getByLabelText(/Numerical answer value/i)).toBeInTheDocument()
    })
    fireEvent.change(screen.getByLabelText(/Numerical answer value/i), { target: { value: '2.43' } })
    fireEvent.change(screen.getByLabelText(/Numerical answer unit/i), { target: { value: 'mA' } })
    fireEvent.blur(screen.getByLabelText(/Numerical answer unit/i))

    await user.click(screen.getByRole('button', { name: /Next Question/i }))
    await waitFor(() => {
      expect(screen.getByText(/Order the steps/i)).toBeInTheDocument()
    })
    await user.click(screen.getByRole('button', { name: /Move step 2 up/i }))

    // 3. Return to Hub & switch into Assessment Mode (NO Check Answer button, countdown visible!)
    await user.click(screen.getByRole('button', { name: /^Quizzes$/i }))
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /^Assessment$/i })).toBeInTheDocument()
    })
    await user.click(screen.getByRole('button', { name: /^Assessment$/i }))
    await waitFor(() => {
      expect(screen.getByText('Assessment Mode')).toBeInTheDocument()
      expect(screen.getByLabelText('Quiz countdown timer')).toBeInTheDocument()
    })
    expect(screen.queryByRole('button', { name: /Check Answer/i })).not.toBeInTheDocument()

    // Select option on Q1 then simulate browser reload via unmount + remount!
    await user.click(screen.getByLabelText(/0\.7 V/i))
    unmount()

    render(
      <QuizWorkspace
        documentId="doc_quiz_16"
        documentFilename="BJT_Biasing.pdf"
        sections={SECTIONS}
        topics={[]}
        curriculumLessons={[]}
        lectures={[]}
        activeLectureId={null}
        activeCurriculumId={null}
        activeLessonId={null}
        onInspectPage={onInspectPage}
        onAskTutor={onAskTutor}
        onJumpToLecture={onJumpToLecture}
      />,
    )
    await waitFor(() => {
      expect(screen.getByText('Assessment Mode')).toBeInTheDocument()
    })

    // 4. Submit Quiz -> Results Summary -> Answer Review -> Citation + AI Tutor Handoff -> Retry Wrong!
    await user.click(screen.getByRole('button', { name: /Submit Quiz/i }))
    await user.click(screen.getByRole('button', { name: /Confirm & Submit/i }))
    await waitFor(() => {
      expect(screen.getByText(/4\.75 \/ 5/)).toBeInTheDocument()
      expect(screen.getByText(/95%/)).toBeInTheDocument()
      expect(screen.getByText(/Recommended Focus:/i)).toBeInTheDocument()
    })

    await user.click(screen.getByRole('button', { name: /Explain why this answer is correct/i }))
    expect(onAskTutor).toHaveBeenCalledWith(
      expect.stringContaining('Explain step by step why the verified answer'),
    )

    await user.click(screen.getByRole('button', { name: /Open in Lecture/i }))
    expect(onJumpToLecture).toHaveBeenCalledWith('seg_1')

    await user.click(screen.getByRole('button', { name: /Retry Wrong Questions/i }))
    await waitFor(() => {
      expect(screen.getByText('Practice Mode')).toBeInTheDocument()
    })
  })
})
