import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import type { DocumentDetail, DocumentSummary } from './types/document'

const NEW_DOC: DocumentDetail = {
  document_id: 'doc-physics-1',
  filename: 'Classical_Mechanics.pdf',
  file_size_bytes: 245760,
  page_count: 18,
  extracted_characters: 9400,
  section_count: 5,
  has_selectable_text: true,
  heading_source: 'toc',
  metadata: {
    title: 'Classical Mechanics Primer',
    author: 'E. Noether',
    subject: 'Physics',
    creator: 'PyMuPDF',
  },
  created_at: '2026-12-09T18:00:00Z',
  pages: [
    {
      page_number: 1,
      text: 'Chapter 1: Conservation Laws and Symmetries.',
      char_count: 45,
      word_count: 6,
    },
  ],
  sections: [
    {
      id: 'doc-physics-1:sec:0',
      order_index: 0,
      title: 'Chapter 1: Conservation Laws',
      level: 1,
      page_start: 1,
      page_end: 1,
      source: 'toc',
      excerpt: 'Conservation Laws and Symmetries.',
    },
  ],
  note: null,
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

class MockXHR {
  static nextScenario:
    | ((instance: MockXHR) => void)
    | null = null

  status = 0
  responseText = ''
  upload = {
    onprogress: null as ((event: ProgressEvent<EventTarget>) => void) | null,
  }
  onload: (() => void) | null = null
  onerror: (() => void) | null = null
  onabort: (() => void) | null = null
  method = ''
  url = ''
  sentBody: unknown = null

  open(method: string, url: string) {
    this.method = method
    this.url = url
  }

  send(body: unknown) {
    this.sentBody = body
    if (MockXHR.nextScenario) {
      MockXHR.nextScenario(this)
    }
  }

  emitProgress(loaded: number, total: number) {
    this.upload.onprogress?.({
      lengthComputable: true,
      loaded,
      total,
    } as ProgressEvent<EventTarget>)
  }

  emitLoad(status: number, body: unknown) {
    this.status = status
    this.responseText = JSON.stringify(body)
    this.onload?.()
  }

  emitError() {
    this.onerror?.()
  }
}

const originalXHR = globalThis.XMLHttpRequest

afterEach(() => {
  globalThis.XMLHttpRequest = originalXHR
  MockXHR.nextScenario = null
  vi.restoreAllMocks()
})

describe('Day 3 Reliable PDF Upload Workflow', () => {
  it('validates invalid and oversized files locally before upload and allows clearing selection', async () => {
    const user = userEvent.setup()
    let xhrCalls = 0
    globalThis.XMLHttpRequest = class extends MockXHR {
      send(body: unknown) {
        xhrCalls += 1
        super.send(body)
      }
    } as unknown as typeof XMLHttpRequest

    vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
      const url = typeof input === 'string' ? input : input.toString()
      if (url.endsWith('/api/health')) {
        return Promise.resolve(
          jsonResponse({
            status: 'ok',
            app: 'AI Learning Studio',
            version: '0.2.0',
            database: 'ok',
            max_upload_mb: 10,
          }),
        )
      }
      if (url.endsWith('/api/documents')) {
        return Promise.resolve(jsonResponse([]))
      }
      return Promise.resolve(jsonResponse({ detail: 'Not found' }, 404))
    })

    render(<App />)

    await user.click(screen.getByRole('button', { name: /Study Materials/i }))
    expect(await screen.findByText(/Maximum permitted size: 10 MB/i)).toBeInTheDocument()

    // Non-PDF dropped onto dropzone is rejected before any network call
    const dropzone = screen.getByRole('region', { name: /PDF file drop zone/i })
    const txtFile = new File(['hello'], 'notes.txt', { type: 'text/plain' })
    fireEvent.drop(dropzone, { dataTransfer: { files: [txtFile] } })
    expect(await screen.findByRole('alert')).toHaveTextContent(
      /Please choose a valid PDF file/i,
    )

    // Oversized PDF exceeding 10 MB backend config is rejected cleanly
    const oversizedFile = new File(['%PDF-1.4'], 'huge.pdf', { type: 'application/pdf' })
    Object.defineProperty(oversizedFile, 'size', { value: 11 * 1024 * 1024 })
    fireEvent.drop(dropzone, { dataTransfer: { files: [oversizedFile] } })
    expect(await screen.findByRole('alert')).toHaveTextContent(
      /PDF exceeds the 10 MB upload limit/i,
    )

    // Valid PDF selected via browse input, then cleared cleanly
    const validFile = new File(['%PDF-1.4 mock'], 'Mechanics.pdf', {
      type: 'application/pdf',
    })
    const input = screen.getByLabelText(/Choose PDF file/i) as HTMLInputElement
    await user.upload(input, validFile)
    expect(screen.getByText('Mechanics.pdf')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Clear selected file/i }))
    expect(screen.queryByText('Mechanics.pdf')).not.toBeInTheDocument()
    expect(xhrCalls).toBe(0)
  })

  it('shows real XHR progress, handles failure + retry preserving selection, updates Study Materials & opens document', async () => {
    const user = userEvent.setup()
    let libraryDocs: DocumentSummary[] = []
    let activeXhr: MockXHR | null = null
    let attempt = 0

    globalThis.XMLHttpRequest = MockXHR as unknown as typeof XMLHttpRequest
    MockXHR.nextScenario = (xhr) => {
      activeXhr = xhr
      attempt += 1
      if (attempt === 1) {
        xhr.emitLoad(422, {
          detail: 'Corrupted PDF trailer.',
          code: 'malformed_pdf',
        })
      } else {
        xhr.emitProgress(55, 100)
      }
    }

    vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
      const url = typeof input === 'string' ? input : input.toString()
      if (url.endsWith('/api/health')) {
        return Promise.resolve(
          jsonResponse({
            status: 'ok',
            app: 'AI Learning Studio',
            version: '0.2.0',
            database: 'ok',
            max_upload_mb: 15,
          }),
        )
      }
      if (url.endsWith('/api/documents')) {
        return Promise.resolve(jsonResponse(libraryDocs))
      }
      if (url.endsWith(`/api/documents/${NEW_DOC.document_id}`)) {
        return Promise.resolve(jsonResponse(NEW_DOC))
      }
      if (url.endsWith(`/api/documents/${NEW_DOC.document_id}/lessons`)) {
        return Promise.resolve(jsonResponse([]))
      }
      if (url.endsWith(`/api/documents/${NEW_DOC.document_id}/lesson-status`)) {
        return Promise.resolve(
          jsonResponse({
            job_id: null,
            document_id: NEW_DOC.document_id,
            status: 'idle',
            stage: 'idle',
            message: 'Idle',
            total_topics: 0,
            completed_topics: 0,
            current_topic_title: '',
            active_model: '',
            resumed_from_partial: false,
            error_code: '',
            error_detail: '',
            lesson_id: null,
            updated_at: '',
          }),
        )
      }
      return Promise.resolve(jsonResponse({ detail: `Unhandled ${url}` }, 404))
    })

    render(<App />)

    await user.click(screen.getByRole('button', { name: /Study Materials/i }))
    expect(await screen.findByText(/Your Study Library/i)).toBeInTheDocument()

    const pdfFile = new File(['%PDF-1.4 valid'], 'Classical_Mechanics.pdf', {
      type: 'application/pdf',
    })
    await user.upload(screen.getByLabelText(/Choose PDF file/i), pdfFile)
    await user.click(screen.getByRole('button', { name: /^Upload PDF$/i }))

    // Attempt 1 error preserves selection and shows Retry Upload
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(/Corrupted PDF trailer\./i)
    expect(screen.getByText('Classical_Mechanics.pdf')).toBeInTheDocument()

    const retryBtn = screen.getByRole('button', { name: /Retry Upload/i })
    await user.click(retryBtn)

    // Attempt 2 shows real XHR upload progress bar while in progress
    const progressBar = await screen.findByRole('progressbar', { name: /Upload progress/i })
    expect(progressBar).toHaveAttribute('aria-valuenow', '55')
    expect(screen.getByRole('button', { name: /Uploading & processing PDF/i })).toBeDisabled()

    // Complete upload response & refresh library without page reload
    libraryDocs = [NEW_DOC]
    act(() => {
      activeXhr!.emitLoad(201, NEW_DOC)
    })

    await waitFor(() => {
      expect(screen.getByText(/Upload complete/i)).toBeInTheDocument()
    })
    expect(screen.getAllByText('Classical Mechanics Primer').length).toBeGreaterThanOrEqual(2)
    expect(screen.getByText(/18 pages · 5 sections/i)).toBeInTheDocument()

    // Open uploaded document from success state into Classroom reader
    await user.click(screen.getByRole('button', { name: /Open Document/i }))
    expect(await screen.findByText('PAGE 1 OF 1')).toBeInTheDocument()
    expect(
      screen.getAllByText(/Conservation Laws and Symmetries\./i).length,
    ).toBeGreaterThanOrEqual(1)
  })
})
