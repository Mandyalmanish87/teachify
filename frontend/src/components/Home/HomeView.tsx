import {
  Activity,
  AlertCircle,
  ArrowRight,
  Atom,
  Bookmark,
  BookOpen,
  BookOpenCheck,
  BrainCircuit,
  ChevronDown,
  Clock,
  FileText,
  FlaskConical,
  History,
  Microscope,
  Pencil,
  Presentation,
  RefreshCw,
  Sigma,
  Code2,
  Target,
} from 'lucide-react'
import { useState } from 'react'
import type { ComposerMode, DocumentWithLessonCount } from '../../types/dashboard'
import type { DocumentDetail } from '../../types/document'
import type { LessonSummary } from '../../types/lesson'
import type { LessonHistoryRecord, SavedLessonRecord } from '../../types/studyRecords'
import { formatBytes, formatShortDate } from '../../utils/format'
import { QuestionComposer } from './QuestionComposer'

interface HomeViewProps {
  documents: DocumentWithLessonCount[]
  allLessons: LessonSummary[]
  savedLessons?: SavedLessonRecord[]
  lessonHistory?: LessonHistoryRecord[]
  selectedDocId: string
  loading: boolean
  error: string
  uploading: boolean
  uploadProgress?: number | null
  maxUploadMb?: number
  uploadError: string
  lastUploaded?: DocumentDetail | null
  onRetry: () => void
  onSelectDocId: (documentId: string) => void
  onStartLearning: (params: {
    question: string
    mode: ComposerMode
    documentId: string | null
  }) => void
  onUploadPdf: (file: File) => Promise<DocumentDetail | null>
  onDismissUploadSuccess: () => void
  onOpenLessonInClassroom: (documentId: string, lessonId: string, subTab?: string) => void
  onOpenDocumentInClassroom: (documentId: string) => void
  onOpenLibrary: (tab?: 'documents' | 'saved' | 'notes' | 'history') => void
}

export function HomeView({
  documents,
  allLessons,
  savedLessons = [],
  lessonHistory = [],
  selectedDocId,
  loading,
  error,
  uploading,
  uploadProgress = null,
  maxUploadMb = 30,
  uploadError,
  lastUploaded = null,
  onRetry,
  onSelectDocId,
  onStartLearning,
  onUploadPdf,
  onDismissUploadSuccess,
  onOpenLessonInClassroom,
  onOpenDocumentInClassroom,
  onOpenLibrary,
}: HomeViewProps) {
  const [openFaq, setOpenFaq] = useState<number | null>(0)
  const topicCount = allLessons.reduce((count, lesson) => count + lesson.topic_count, 0)
  const studyVisits = lessonHistory.reduce((count, item) => count + item.open_count, 0)
  const resumeRecord = lessonHistory[0]
  const resumeLesson = resumeRecord
    ? {
        title: resumeRecord.lesson_title,
        onResume: () =>
          onOpenLessonInClassroom(
            resumeRecord.document_id,
            resumeRecord.lesson_id,
            resumeRecord.sub_tab,
          ),
      }
    : allLessons[0]
      ? {
          title: allLessons[0].subject,
          onResume: () =>
            onOpenLessonInClassroom(allLessons[0].document_id, allLessons[0].lesson_id),
        }
      : null

  return (
    <div className="als-home als-landing space-y-14 pb-8">
      <section className="als-hero als-landing-hero">
        <div className="als-hero-copy">
          <p className="als-eyebrow m-0 font-mono text-[11px] tracking-[0.16em] uppercase">
            A little more <span>·</span> aha! <span>·</span> in every lesson
          </p>
          <h1 className="als-hero-title">
            Stuck on a concept?<br />Let’s <em>break it down</em> together.
          </h1>
          <p className="als-hero-description">
            Your AI study companion explains, draws, and practices with you—until it clicks.
          </p>
          <a className="als-hero-cta" href="#start-learning">Find your aha moment <ArrowRight size={17} /></a>
        </div>
        <div className="als-hero-art als-notebook-art" aria-label="A student learning beside a hand-drawn math whiteboard">
          <svg viewBox="0 0 620 430" role="img" aria-hidden="true">
            <path className="art-spark" d="M518 48v27m-13-14h27m-23-10-9-9m18 27 9 9" />
            <rect className="art-board" x="130" y="46" width="430" height="222" rx="18" transform="rotate(-3 130 46)" />
            <path className="art-ink" d="M175 203h155M199 222V104m2 101c23-9 25-64 48-64 19 0 17 42 38 42 10 0 20-12 27-30M380 164h78m-78 23h65" />
            <text className="art-equation" x="365" y="125">d/dx x² = 2x</text>
            <path className="art-highlight" d="M363 143c46 5 99-4 146-1" />
            <path className="art-plant" d="M103 366V258m0 59c-36-7-45-38-42-53 27 1 43 18 42 53m0-20c30-17 34-40 27-55-23 8-34 25-27 55m0 72c-33-2-48-22-49-39 28-1 45 11 49 39m0-12c29-13 39-34 36-50-24 5-37 22-36 50" />
            <path className="art-hoodie" d="M280 344c3-42 20-68 47-74l30-8 29 9c28 10 46 38 51 73l5 48H264z" />
            <path className="art-face" d="M331 243c-9-18-5-46 7-59 17-19 50-15 61 5 8 15 5 42-4 57-8 13-21 23-34 22-14-1-24-12-30-25z" />
            <path className="art-ink" d="M328 212c-5-27 9-48 36-50 19-1 38 13 39 33-12-1-20-8-25-15-10 16-27 24-50 24m17 21 3 2m29-3 3 2m-22 14c7 5 14 5 20 0m-39 41 23 26 24-26m-24 26v75" />
            <rect className="art-laptop" x="247" y="326" width="180" height="95" rx="10" />
            <path className="art-book" d="M167 376h81v39h-81a12 12 0 0 1 0-39zm-13 13h94m-94 7h94" />
            <path className="art-cup" d="M478 360h43v48h-43zM521 371h12a12 12 0 0 1 0 24h-12" />
            <path className="art-ink" d="M492 346c-11-12 10-16 1-30m20 30c-11-12 10-16 1-30" />
            <path className="art-table" d="M133 421h414" />
          </svg>
        </div>
      </section>

      <section className="als-learning-panel" id="start-learning">
        <div className="als-mode-intro"><span className="als-handwritten">What are we learning today?</span><span>Pick a path, ask away.</span></div>
          <QuestionComposer
            documents={documents}
            selectedDocId={selectedDocId}
            uploading={uploading}
            uploadProgress={uploadProgress}
            maxUploadMb={maxUploadMb}
            uploadError={uploadError}
            lastUploaded={lastUploaded}
            onSelectDocId={onSelectDocId}
            onStartLearning={onStartLearning}
            onUploadPdf={onUploadPdf}
            onOpenUploadedDocument={onOpenDocumentInClassroom}
            onDismissUploadSuccess={onDismissUploadSuccess}
          />
      </section>

      <div className="als-dashboard-grid als-landing-dashboard">
        <div className="als-dashboard-main">
          <section className="als-demo-section" id="features">
            <div className="als-section-heading"><span className="als-handwritten">From “huh?” to <mark>“aha!”</mark></span><p>Bring the question. We’ll work through it together.</p></div>
            <div className="als-demo-grid">
              <div className="als-demo-copy"><p>See an idea take shape. Your AI tutor builds a clear explanation with sketches, examples, and the right amount of detail.</p><ul><li><span>✓</span> Ask questions like you would with a patient tutor</li><li><span>✓</span> Follow each step and see why it works</li><li><span>✓</span> Practice until you feel ready</li><li><span>✓</span> Ground lessons in your own notes and PDFs</li></ul></div>
              <div className="als-diagram-card" aria-label="Projectile motion lesson diagram"><div className="als-diagram-title">Projectile motion</div><svg viewBox="0 0 500 240" aria-hidden="true"><path d="M68 196V54m0 142h337M70 58c72-2 123 15 172 52s86 67 154 75"/><path className="als-diagram-dash" d="M70 57c96 1 183 26 326 128"/><circle cx="70" cy="57" r="10"/><circle className="als-diagram-end" cx="396" cy="185" r="9"/><path d="M54 62h28m-24 0v129m-10-5 10 5 9-5m27 8h310m-5-8 5 8-5 8"/><text x="39" y="130">h</text><text x="230" y="223">R</text><text className="als-diagram-equation" x="235" y="76">x = u cos θ · t</text><text className="als-diagram-equation" x="235" y="108">y = u sin θ · t − ½gt²</text></svg></div>
            </div>
          </section>
          <section className="als-subject-section" id="subjects"><div className="als-section-heading"><span className="als-handwritten">Curiosity has no subject</span><p>Choose a subject to get your first question flowing.</p></div><div className="als-subject-chips"><a href="#start-learning"><Sigma/>Mathematics</a><a href="#start-learning"><Atom/>Physics</a><a href="#start-learning"><FlaskConical/>Chemistry</a><a href="#start-learning"><Microscope/>Biology</a><a href="#start-learning"><Code2/>Computer science</a></div></section>
          <section className="als-feature-section"><div className="als-section-heading"><span className="als-handwritten">A study buddy for the tricky bits</span></div><div className="als-feature-grid"><article><span className="als-feature-icon blue"><BrainCircuit/></span><h3>Explain & visualize</h3><p>Turn hard-to-picture topics into simple explanations, diagrams, and worked examples.</p></article><article><span className="als-feature-icon lilac"><Target/></span><h3>Practice & prepare</h3><p>Build confidence with guided questions, practice quizzes, and revision paths.</p></article><article><span className="als-feature-icon yellow"><Pencil/></span><h3>Homework help</h3><p>Work through assignments one step at a time and understand the approach.</p></article></div></section>
          <section className="als-faq-section" id="faq"><div className="als-section-heading"><span className="als-handwritten">Good questions, answered</span></div><div className="als-faq-grid">{[['Is this meant to do my homework for me?','It is here to help you understand the steps and ideas, so you can solve the next one with confidence.'],['Can I use my own notes, photos, or PDFs?','Yes. Upload a PDF to ground lessons and citations in your own study material.'],['Can I learn in short sessions?','Absolutely. Ask one small question, follow the steps, and pick up where you left off.'],['What subjects can I study?','Explore mathematics, physics, chemistry, biology, computer science, and more.']].map(([q,a],i)=><details key={q} open={openFaq===i}><summary onClick={(e)=>{e.preventDefault();setOpenFaq((current)=>current===i?null:i)}}>{q}<ChevronDown size={16}/></summary><p>{a}</p></details>)}</div></section>
        </div>

        <aside className="als-dashboard-rail" aria-label="Learning overview">
          <section className="als-journey-card">
            <div className="als-rail-title"><span className="als-rail-icon"><Activity size={17} /></span><h2>Your Learning Journey</h2></div>
            <div className="als-stat-row"><span><FileText size={15} /> PDFs analyzed</span><strong>{documents.length}</strong></div>
            <div className="als-stat-row"><span><BookOpenCheck size={15} /> Lessons created</span><strong>{allLessons.length}</strong></div>
            <div className="als-stat-row"><span><Sigma size={15} /> Concepts covered</span><strong>{topicCount}</strong></div>
            <div className="als-stat-row"><span><History size={15} /> Study visits</span><strong>{studyVisits}</strong></div>
          </section>

          <section className="als-continue-card">
            <div className="als-rail-title"><span className="als-continue-play"><ArrowRight size={16} /></span><h2>Continue Learning</h2></div>
            {resumeLesson ? (
              <div className="als-resume-content">
                <span className="als-resume-file"><FileText size={23} /></span>
                <div className="als-resume-copy"><strong>{resumeLesson.title}</strong><span>Saved lesson</span></div>
                <button type="button" aria-label={`Resume ${resumeLesson.title}`} onClick={resumeLesson.onResume}><ArrowRight size={17} /></button>
              </div>
            ) : documents[0] ? (
              <div className="als-resume-empty">
                <span>Start a lesson from your uploaded PDFs.</span>
                <button type="button" onClick={() => onOpenDocumentInClassroom(documents[0].document_id)}>Prepare a lesson <ArrowRight size={15} /></button>
              </div>
            ) : (
              <div className="als-resume-empty"><span>Your next lesson starts with a question or PDF.</span><span className="als-empty-hint">Add a document or ask for an explanation above.</span></div>
            )}
          </section>
        </aside>
      </div>

      {error && (
        <div
          role="alert"
          className="mx-auto flex max-w-[960px] flex-wrap items-center justify-between gap-3 rounded-xl border border-[#e3c3be] bg-[#fbefed] px-4 py-3 text-xs text-[#8f2e24]"
        >
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#d6a39c] bg-white px-3 py-1.5 font-medium text-[#7c231a] hover:bg-[#f7dedb]"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        </div>
      )}

      <section className="als-home-library mx-auto max-w-[1120px] space-y-10 border-t border-[#e5dfd2] pt-10" id="your-learning">
        {(lessonHistory.length > 0 || savedLessons.length > 0) && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-end justify-between gap-2">
              <div>
                <p className="m-0 font-mono text-[10px] tracking-[0.14em] text-[#7a7e72] uppercase">
                  RECENT ACTIVITY & BOOKMARKS
                </p>
                <h2 className="mt-1 mb-0 font-serif text-2xl font-medium text-[#1f241d]">
                  Recently viewed
                </h2>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {savedLessons.length > 0 && (
                  <button
                    type="button"
                    onClick={() => onOpenLibrary('saved')}
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#dfd9cc] bg-[#fcfbf7] px-3.5 py-1.5 font-mono text-[11px] text-[#4d5247] hover:border-[#2d3b31]/40 hover:text-[#1f241d]"
                  >
                    <Bookmark className="h-3 w-3 text-[#b85d38]" />
                    <span>Saved Lessons ({savedLessons.length})</span>
                  </button>
                )}
                {lessonHistory.length > 0 && (
                  <button
                    type="button"
                    onClick={() => onOpenLibrary('history')}
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#dfd9cc] bg-[#fcfbf7] px-3.5 py-1.5 font-mono text-[11px] text-[#4d5247] hover:border-[#2d3b31]/40 hover:text-[#1f241d]"
                  >
                    <History className="h-3 w-3 text-[#355c37]" />
                    <span>View History ({lessonHistory.length})</span>
                  </button>
                )}
              </div>
            </div>

            {lessonHistory.length > 0 && (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
                {lessonHistory.slice(0, 3).map((item) => (
                  <article
                    key={item.id}
                    className="flex items-center justify-between gap-3 rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] px-4 py-3.5 transition-colors hover:border-[#c8bfad]"
                  >
                    <div className="min-w-0">
                      <span className="inline-flex items-center gap-1 font-mono text-[10px] text-[#787c70]">
                        <Clock className="h-3 w-3" />
                        {formatShortDate(item.last_accessed_at)} · {item.open_count}{' '}
                        {item.open_count === 1 ? 'visit' : 'visits'}
                      </span>
                      <h3 className="mt-0.5 truncate font-serif text-base font-medium text-[#1f241d]">
                        {item.lesson_title}
                      </h3>
                      <p className="m-0 truncate text-[11px] text-[#5c6155]">
                        {item.document_title}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        onOpenLessonInClassroom(item.document_id, item.lesson_id, item.sub_tab)
                      }
                      className="inline-flex shrink-0 cursor-pointer items-center gap-1 rounded-xl bg-[#2d3b31] px-3 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24]"
                    >
                      <span>Resume</span>
                      <ArrowRight className="h-3 w-3" />
                    </button>
                  </article>
                ))}
              </div>
            )}
          </div>
        )}

        <div>
          <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
            <div>
              <p className="m-0 font-mono text-[10px] tracking-[0.14em] text-[#7a7e72] uppercase">
                SAVED CLASSROOMS
              </p>
              <h2 className="mt-1 mb-0 font-serif text-2xl font-medium text-[#1f241d]">
                Continue learning
              </h2>
            </div>
            {allLessons.length > 0 && (
              <button
                type="button"
                onClick={() => onOpenLibrary('documents')}
                className="cursor-pointer rounded-full border border-[#dfd9cc] bg-[#fcfbf7] px-3.5 py-1.5 font-mono text-[11px] text-[#4d5247] hover:border-[#2d3b31]/40 hover:text-[#1f241d]"
              >
                All study materials ({documents.length})
              </button>
            )}
          </div>

          {loading ? (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
              {[0, 1, 2].map((idx) => (
                <div
                  key={idx}
                  className="h-40 animate-pulse rounded-2xl border border-[#e5dfd2] bg-[#fcfbf7]"
                />
              ))}
            </div>
          ) : allLessons.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-[#d8d2c3] bg-[#fcfbf7]/80 p-8 text-center">
              <Presentation className="mx-auto h-6 w-6 text-[#9c998d]" />
              <p className="mt-2.5 mb-1 text-sm font-medium text-[#2d3129]">
                No whiteboard lessons saved yet
              </p>
              <p className="m-0 text-xs text-[#696d61]">
                Ask a question above or choose an uploaded PDF to generate your first structured
                teaching path.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
              {allLessons.slice(0, 6).map((lesson) => (
                <article
                  key={lesson.lesson_id}
                  className="flex flex-col justify-between rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5 transition-colors hover:border-[#c8bfad]"
                >
                  <div>
                    <div className="flex flex-wrap items-center gap-2 font-mono text-[10px] text-[#787c70]">
                      <span className="rounded bg-[#f1ece0] px-2 py-0.5 text-[#8a4d2c] uppercase">
                        {lesson.document_type.replace(/_/g, ' ')}
                      </span>
                      <span>
                        {lesson.topic_count} {lesson.topic_count === 1 ? 'topic' : 'topics'}
                      </span>
                      <span>·</span>
                      <span>{formatShortDate(lesson.created_at)}</span>
                    </div>

                    <h3 className="mt-2.5 mb-1.5 line-clamp-2 font-serif text-lg font-medium text-[#1f241d]">
                      {lesson.subject}
                    </h3>

                    <p className="m-0 line-clamp-2 text-xs leading-relaxed text-[#5c6155]">
                      {lesson.overview}
                    </p>
                  </div>

                  <div className="mt-4 flex items-center justify-between gap-3 border-t border-[#ede8dc] pt-3.5">
                    <span className="truncate font-mono text-[11px] text-[#787c70]">
                      {lesson.document_title}
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        onOpenLessonInClassroom(lesson.document_id, lesson.lesson_id)
                      }
                      className="inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg bg-[#2d3b31] px-3 py-1.5 text-xs font-medium text-[#fcfbf7] transition-colors hover:bg-[#212b24]"
                    >
                      <span>Enter board</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </div>

        <div>
          <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
            <div>
              <p className="m-0 font-mono text-[10px] tracking-[0.14em] text-[#7a7e72] uppercase">
                SOURCE DOCUMENTS
              </p>
              <h2 className="mt-1 mb-0 font-serif text-2xl font-medium text-[#1f241d]">
                Recently uploaded PDFs
              </h2>
            </div>
            {documents.length > 0 && (
              <button
                type="button"
                onClick={() => onOpenLibrary('documents')}
                className="cursor-pointer rounded-full border border-[#dfd9cc] bg-[#fcfbf7] px-3.5 py-1.5 font-mono text-[11px] text-[#4d5247] hover:border-[#2d3b31]/40 hover:text-[#1f241d]"
              >
                Manage library
              </button>
            )}
          </div>

          {loading ? (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {[0, 1].map((idx) => (
                <div
                  key={idx}
                  className="h-32 animate-pulse rounded-2xl border border-[#e5dfd2] bg-[#fcfbf7]"
                />
              ))}
            </div>
          ) : documents.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-[#d8d2c3] bg-[#fcfbf7]/80 p-8 text-center">
              <FileText className="mx-auto h-6 w-6 text-[#9c998d]" />
              <p className="mt-2.5 mb-1 text-sm font-medium text-[#2d3129]">
                No PDFs uploaded yet
              </p>
              <p className="m-0 text-xs text-[#696d61]">
                Use &ldquo;Upload PDF / Notes&rdquo; above to add lecture notes, chapters, or
                textbooks.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {documents.slice(0, 4).map((doc) => {
                const title = doc.metadata.title || doc.filename
                const lessonCount = doc.lessons.length

                return (
                  <article
                    key={doc.document_id}
                    className="flex flex-col justify-between rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5 transition-colors hover:border-[#c8bfad]"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <BookOpen className="h-4 w-4 shrink-0 text-[#b85d38]" />
                          <h3 className="m-0 truncate text-base font-semibold text-[#1f241d]">
                            {title}
                          </h3>
                        </div>
                        <p className="mt-1.5 mb-0 flex flex-wrap gap-x-3 gap-y-1 font-mono text-[11px] text-[#787c70]">
                          <span>{doc.page_count} pages</span>
                          <span>{doc.section_count} sections</span>
                          <span>{formatBytes(doc.file_size_bytes)}</span>
                          <span>{formatShortDate(doc.created_at)}</span>
                        </p>
                      </div>
                      <span className="shrink-0 rounded-full border border-[#e3ddd0] bg-[#f4f1e8] px-2.5 py-0.5 font-mono text-[10px] text-[#5e6257]">
                        {lessonCount} {lessonCount === 1 ? 'lesson' : 'lessons'}
                      </span>
                    </div>

                    <div className="mt-4 flex flex-wrap gap-2 border-t border-[#ede8dc] pt-3.5">
                      <button
                        type="button"
                        onClick={() => onOpenDocumentInClassroom(doc.document_id)}
                        className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#ded8ca] bg-[#f6f3eb] px-3 py-1.5 text-xs font-medium text-[#2d3129] hover:border-[#b85d38]/60 hover:bg-[#efeae0]"
                      >
                        <BookOpen className="h-3.5 w-3.5 text-[#436b4f]" />
                        <span>
                          {lessonCount > 0 ? 'Open in Classroom' : 'Prepare Whiteboard Lesson'}
                        </span>
                      </button>
                      <button
                        type="button"
                        onClick={() => onOpenLibrary('documents')}
                        className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium text-[#5c6155] hover:bg-[#efece3] hover:text-[#1f241d]"
                      >
                        <span>Inspect pages & chapters</span>
                      </button>
                    </div>
                  </article>
                )
              })}
            </div>
          )}
        </div>
      </section>
      <section className="als-landing-cta"><span className="als-handwritten">Ready for your next <mark>aha?</mark></span><p>Bring your question, and we’ll take it one step at a time.</p><a href="#start-learning">Let’s get learning <ArrowRight size={18}/></a></section>
    </div>
  )
}
