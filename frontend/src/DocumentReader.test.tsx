import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import type { DocumentDetail } from './types/document'

const DOC_ID = 'doc-day4-reader'

const MIXED_DOC: DocumentDetail = {
  document_id: DOC_ID,
  filename: 'Mixed_Lecture.pdf',
  file_size_bytes: 184320,
  page_count: 4,
  extracted_characters: 140,
  section_count: 2,
  has_selectable_text: true,
  heading_source: 'toc',
  text_page_count: 2,
  empty_page_count: 2,
  ocr_needed_page_count: 1,
  extraction_status: 'completed',
  extractor_version: '2.0',
  extracted_at: '2026-12-09T18:00:00Z',
  extraction_error: '',
  metadata: {
    title: 'Signals & Systems Notes',
    author: 'N. Wiener',
    subject: 'Signal Processing',
    creator: 'LaTeX',
    producer: 'xdvipdfmx',
    creation_date: '2026-12-09T10:00:00Z',
    mod_date: '',
  },
  created_at: '2026-12-09T17:55:00Z',
  pages: [
    {
      page_number: 1,
      text: '1. Continuous-Time Signals\nEnergy and power signals defined over time.',
      char_count: 72,
      word_count: 11,
      has_meaningful_text: true,
      needs_ocr: false,
    },
    {
      page_number: 2,
      text: '',
      char_count: 0,
      word_count: 0,
      has_meaningful_text: false,
      needs_ocr: false,
    },
    {
      page_number: 3,
      text: '2. Fourier Transform\nDecomposes waveforms into complex sinusoids.',
      char_count: 68,
      word_count: 9,
      has_meaningful_text: true,
      needs_ocr: false,
    },
    {
      page_number: 4,
      text: '',
      char_count: 0,
      word_count: 0,
      has_meaningful_text: false,
      needs_ocr: true,
    },
  ],
  sections: [
    {
      id: `${DOC_ID}:sec:0`,
      order_index: 0,
      title: '1. Continuous-Time Signals',
      level: 1,
      page_start: 1,
      page_end: 2,
      source: 'toc',
      excerpt: 'Energy and power signals defined over time.',
    },
    {
      id: `${DOC_ID}:sec:1`,
      order_index: 1,
      title: '2. Fourier Transform',
      level: 1,
      page_start: 3,
      page_end: 4,
      source: 'toc',
      excerpt: 'Decomposes waveforms into complex sinusoids.',
    },
  ],
  note: '1 of 4 pages contain images without selectable text; OCR for image pages is planned for a later phase.',
}

const FAILED_DOC: DocumentDetail = {
  ...MIXED_DOC,
  extraction_status: 'failed',
  extraction_error: 'Temporary disk read error while parsing PDF.',
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe('Day 4 PDF Extraction & Document Reader UI', () => {
  it('displays extraction stats, metadata, TOC outline navigation, blank page state, and scanned OCR page notice', async () => {
    const user = userEvent.setup()

    vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
      const url = typeof input === 'string' ? input : input.toString()
      if (url.endsWith('/api/health')) {
        return Promise.resolve(
          jsonResponse({ status: 'ok', app: 'AI Learning Studio', version: '0.2.0', database: 'ok' }),
        )
      }
      if (url.endsWith('/api/documents')) {
        return Promise.resolve(jsonResponse([MIXED_DOC]))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}`)) {
        return Promise.resolve(jsonResponse(MIXED_DOC))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/lessons`)) {
        return Promise.resolve(jsonResponse([]))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/lesson-status`)) {
        return Promise.resolve(
          jsonResponse({
            job_id: null,
            document_id: DOC_ID,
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
      return Promise.resolve(jsonResponse({ detail: 'Not found' }, 404))
    })

    render(<App />)

    await user.click(screen.getByRole('button', { name: /Study Materials/i }))
    expect(await screen.findByText('2/4 text pages')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Read Pages/i }))

    expect(await screen.findByText(/Extracted & Persisted · v2\.0/i)).toBeInTheDocument()
    expect(screen.getByText('2 / 4')).toBeInTheDocument()
    expect(screen.getByText('1 image-only')).toBeInTheDocument()
    expect(screen.getByText(/Producer: xdvipdfmx/i)).toBeInTheDocument()
    expect(screen.getByText('Verified PDF Outline (TOC)')).toBeInTheDocument()

    // Page 1 shows extracted text
    const reader = screen.getByRole('region', { name: /Extracted Page Reader/i })
    expect(within(reader).getByText('PAGE 1 OF 4')).toBeInTheDocument()
    expect(
      within(reader).getByText(/Energy and power signals defined over time\./i),
    ).toBeInTheDocument()

    // Next -> Page 2 blank state
    await user.click(within(reader).getByRole('button', { name: /Next/i }))
    expect(await within(reader).findByText('PAGE 2 OF 4')).toBeInTheDocument()
    expect(within(reader).getByText('Blank / Empty page')).toBeInTheDocument()

    // Clicking outline heading jumps cleanly to Page 3
    const outline = screen.getByRole('region', { name: /Document Outline/i })
    await user.click(within(outline).getByRole('button', { name: /2\. Fourier Transform/i }))
    expect(await within(reader).findByText('PAGE 3 OF 4')).toBeInTheDocument()
    expect(
      within(reader).getByText(/Decomposes waveforms into complex sinusoids\./i),
    ).toBeInTheDocument()

    // Next -> Page 4 scanned/image-only OCR needed notice
    await user.click(within(reader).getByRole('button', { name: /Next/i }))
    expect(await within(reader).findByText('PAGE 4 OF 4')).toBeInTheDocument()
    expect(within(reader).getByText('Image-only · Needs OCR')).toBeInTheDocument()
    expect(
      within(reader).getByText(/contains scanned imagery without selectable text/i),
    ).toBeInTheDocument()
  })

  it('displays extraction failure alert and recovers via Retry Extraction', async () => {
    const user = userEvent.setup()
    let recovered = false

    vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
      const url = typeof input === 'string' ? input : input.toString()
      const method = init?.method ?? 'GET'

      if (url.endsWith('/api/health')) {
        return Promise.resolve(
          jsonResponse({ status: 'ok', app: 'AI Learning Studio', version: '0.2.0', database: 'ok' }),
        )
      }
      if (url.endsWith('/api/documents')) {
        return Promise.resolve(jsonResponse([recovered ? MIXED_DOC : FAILED_DOC]))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}`)) {
        return Promise.resolve(jsonResponse(recovered ? MIXED_DOC : FAILED_DOC))
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/extract`) && method === 'POST') {
        recovered = true
        return Promise.resolve(
          jsonResponse({
            document_id: DOC_ID,
            filename: MIXED_DOC.filename,
            metadata: MIXED_DOC.metadata,
            total_pages: 4,
            text_page_count: 2,
            empty_page_count: 2,
            ocr_needed_page_count: 1,
            extracted_characters: 140,
            has_selectable_text: true,
            heading_source: 'toc',
            section_count: 2,
            extraction_status: 'completed',
            extractor_version: '2.0',
            extracted_at: '2026-12-09T18:05:00Z',
            extraction_error: '',
            needs_reextraction: false,
            reused_cached: false,
          }),
        )
      }
      if (url.endsWith(`/api/documents/${DOC_ID}/lessons`)) {
        return Promise.resolve(jsonResponse([]))
      }
      return Promise.resolve(jsonResponse({ detail: 'Not found' }, 404))
    })

    render(<App />)
    await user.click(screen.getByRole('button', { name: /Study Materials/i }))
    expect(await screen.findByText('Extraction failed')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Read Pages/i }))
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(/Temporary disk read error while parsing PDF/i)

    await user.click(screen.getByRole('button', { name: /Retry Extraction/i }))
    expect(await screen.findByText(/Extracted & Persisted · v2\.0/i)).toBeInTheDocument()
  })
})
