import { useRef, useState } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  FileText,
  FileUp,
  FolderOpen,
  Loader2,
  RefreshCw,
  Upload,
  X,
} from 'lucide-react'
import type { DocumentDetail } from '../types/document'
import { formatBytes } from '../utils/format'

interface UploadPanelProps {
  busy: boolean
  progress?: number | null
  maxUploadMb?: number
  error: string
  lastUploaded?: DocumentDetail | null
  onUpload: (file: File) => Promise<DocumentDetail | null | void>
  onOpenDocument?: (documentId: string) => void
  onDismissSuccess?: () => void
}

const ALLOWED_PDF_MIME_TYPES = new Set([
  '',
  'application/pdf',
  'application/x-pdf',
  'application/acrobat',
  'applications/vnd.pdf',
  'text/pdf',
  'text/x-pdf',
  'application/octet-stream',
])

export function UploadPanel({
  busy,
  progress = null,
  maxUploadMb = 30,
  error,
  lastUploaded = null,
  onUpload,
  onOpenDocument,
  onDismissSuccess,
}: UploadPanelProps) {
  const inputRef = useRef<HTMLInputElement | null>(null)
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [localError, setLocalError] = useState('')
  const [dragActive, setDragActive] = useState(false)

  function clearInputElement() {
    if (inputRef.current) {
      inputRef.current.value = ''
    }
  }

  function handleFileChoice(candidate: File | null) {
    if (busy) return
    setLocalError('')
    onDismissSuccess?.()

    if (!candidate) {
      setSelectedFile(null)
      clearInputElement()
      return
    }

    const mime = (candidate.type || '').split(';')[0].trim().toLowerCase()
    const hasPdfExtension = candidate.name.toLowerCase().endsWith('.pdf')

    if (!hasPdfExtension || !ALLOWED_PDF_MIME_TYPES.has(mime)) {
      setSelectedFile(null)
      clearInputElement()
      setLocalError('Please choose a valid PDF file (.pdf).')
      return
    }
    if (candidate.size === 0) {
      setSelectedFile(null)
      clearInputElement()
      setLocalError('The selected PDF file is empty.')
      return
    }
    if (candidate.size > maxUploadMb * 1024 * 1024) {
      setSelectedFile(null)
      clearInputElement()
      setLocalError(`PDF exceeds the ${maxUploadMb} MB upload limit.`)
      return
    }

    setSelectedFile(candidate)
  }

  async function handleSubmit() {
    if (!selectedFile || busy) return
    setLocalError('')
    const result = await onUpload(selectedFile)
    if (result) {
      setSelectedFile(null)
      clearInputElement()
    }
  }

  const displayError = localError || error
  const showSuccess = Boolean(lastUploaded && !busy && !displayError && !selectedFile)
  const progressValue =
    typeof progress === 'number' ? Math.max(0, Math.min(100, progress)) : 0

  return (
    <section
      aria-label="Upload PDF study material"
      className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-6 shadow-[0_14px_38px_rgba(45,42,33,0.05)]"
    >
      <div className="mb-4 flex items-start justify-between gap-2">
        <div>
          <p className="m-0 font-mono text-[10px] tracking-[0.15em] text-[#b85d38]">
            SOURCE MATERIAL · PDF
          </p>
          <h2 className="mt-1.5 mb-0 font-serif text-xl font-medium tracking-[-0.02em] text-[#1f241d]">
            Add study material
          </h2>
        </div>
        <span className="shrink-0 rounded-full border border-[#e3ddd0] bg-[#f4f1e8] px-2.5 py-0.5 font-mono text-[10px] text-[#6d7064]">
          Max {maxUploadMb} MB
        </span>
      </div>

      {/* Dropzone container (browse button & keyboard navigation accessible cleanly) */}
      <div
        role="region"
        aria-label="PDF file drop zone"
        onDragOver={(e) => {
          e.preventDefault()
          if (!busy) setDragActive(true)
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragActive(false)
          if (!busy) {
            handleFileChoice(e.dataTransfer.files?.[0] ?? null)
          }
        }}
        className={`flex min-h-[164px] flex-col items-center justify-center gap-2.5 rounded-xl border border-dashed px-5 py-6 text-center transition-colors ${
          busy ? 'opacity-70 ' : ''
        }${
          dragActive
            ? 'border-[#b85d38] bg-[#f6ece3]'
            : 'border-[#cfc8b8] bg-[#f6f3eb]'
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept="application/pdf,.pdf"
          aria-label="Choose PDF file"
          disabled={busy}
          className="hidden"
          onChange={(e) => handleFileChoice(e.target.files?.[0] ?? null)}
        />

        <FileUp className="h-7 w-7 text-[#b85d38]" strokeWidth={1.75} />

        <div className="max-w-full space-y-1">
          <p className="m-0 text-sm font-medium text-[#1f241d]">
            Drop a textbook, lecture deck, or notes PDF here
          </p>
          <p className="m-0 text-xs text-[#696d61]">
            Accepted format: PDF · Maximum permitted size: {maxUploadMb} MB
          </p>
        </div>

        <button
          type="button"
          disabled={busy}
          onClick={() => inputRef.current?.click()}
          className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#cfc8b8] bg-[#fcfbf7] px-4 py-1.5 text-xs font-medium text-[#2d3b31] transition-colors hover:border-[#b85d38] hover:bg-white disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#b85d38]"
        >
          <FolderOpen className="h-3.5 w-3.5 text-[#b85d38]" />
          <span>Browse files</span>
        </button>
      </div>

      {/* Selected file preview state */}
      {selectedFile && (
        <div className="mt-3.5 flex items-center justify-between gap-3 rounded-xl border border-[#ded8ca] bg-[#f8f6f0] px-3.5 py-2.5">
          <div className="flex min-w-0 items-center gap-2.5">
            <FileText className="h-4 w-4 shrink-0 text-[#436b4f]" />
            <div className="min-w-0">
              <p className="m-0 truncate text-xs font-semibold text-[#1f241d]">
                {selectedFile.name}
              </p>
              <p className="m-0 font-mono text-[10px] text-[#6d7064]">
                {formatBytes(selectedFile.size)} · Ready to upload
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={busy}
            aria-label="Clear selected file"
            onClick={() => handleFileChoice(null)}
            className="shrink-0 cursor-pointer rounded-lg p-1 text-[#787c70] transition-colors hover:bg-[#eae5d8] hover:text-[#1f241d] disabled:cursor-not-allowed disabled:opacity-40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#b85d38]"
            title="Remove selected file"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {/* Uploading progress bar state */}
      {busy && (
        <div className="mt-3.5 rounded-xl border border-[#e3dccb] bg-[#f7f3e8] p-3">
          <div className="mb-1.5 flex items-center justify-between text-xs font-medium text-[#2d3129]">
            <span className="inline-flex items-center gap-1.5">
              <Loader2 className="h-3.5 w-3.5 animate-spin text-[#b85d38]" />
              {progressValue < 100
                ? 'Uploading PDF…'
                : 'Validating & extracting pages…'}
            </span>
            <span className="font-mono text-[11px] text-[#6d6a5f]">
              {progressValue}%
            </span>
          </div>
          <div
            role="progressbar"
            aria-label="Upload progress"
            aria-valuenow={progressValue}
            aria-valuemin={0}
            aria-valuemax={100}
            className="h-1.5 w-full overflow-hidden rounded-full bg-[#e6dfd0]"
          >
            <div
              className="h-full rounded-full bg-[#2d3b31] transition-[width] duration-150"
              style={{ width: `${progressValue}%` }}
            />
          </div>
        </div>
      )}

      <button
        type="button"
        disabled={!selectedFile || busy}
        onClick={() => void handleSubmit()}
        className="mt-4 flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-[#2d3b31] px-4 py-3 text-[13px] font-medium text-[#fcfbf7] transition-colors hover:bg-[#222d25] disabled:cursor-not-allowed disabled:opacity-45 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#b85d38]"
      >
        {busy ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" />
            <span>Uploading & processing PDF…</span>
          </>
        ) : (
          <>
            <Upload className="h-4 w-4" />
            <span>Upload PDF</span>
          </>
        )}
      </button>

      {/* Success state with metadata & Open Document */}
      {showSuccess && lastUploaded && (
        <div
          role="status"
          className="mt-3.5 rounded-xl border border-[#cadcc9] bg-[#eef5ed] p-3.5 text-xs text-[#264228]"
        >
          <div className="flex items-start justify-between gap-2">
            <div className="flex min-w-0 items-start gap-2">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#436b4f]" />
              <div className="min-w-0">
                <p className="m-0 font-semibold text-[#1f3721]">
                  Upload complete
                </p>
                <p className="mt-0.5 mb-0 truncate font-medium text-[#2c4b2f]">
                  {lastUploaded.metadata.title || lastUploaded.filename}
                </p>
                <p className="mt-1 mb-0 font-mono text-[10px] text-[#456347]">
                  {lastUploaded.page_count}{' '}
                  {lastUploaded.page_count === 1 ? 'page' : 'pages'} ·{' '}
                  {lastUploaded.section_count}{' '}
                  {lastUploaded.section_count === 1 ? 'section' : 'sections'} ·{' '}
                  {formatBytes(lastUploaded.file_size_bytes)}
                </p>
                {lastUploaded.note && (
                  <p className="mt-1.5 mb-0 text-[11px] text-[#7c5328]">
                    {lastUploaded.note}
                  </p>
                )}
              </div>
            </div>

            {onDismissSuccess && (
              <button
                type="button"
                aria-label="Dismiss upload confirmation"
                onClick={onDismissSuccess}
                className="shrink-0 cursor-pointer rounded p-1 text-[#456347] hover:bg-[#dce9da]"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>

          {onOpenDocument && (
            <div className="mt-3 flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => onOpenDocument(lastUploaded.document_id)}
                className="cursor-pointer rounded-lg bg-[#2d3b31] px-3 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#202a23] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#b85d38]"
              >
                Open Document
              </button>
            </div>
          )}
        </div>
      )}

      {/* Error state with Retry (preserves selectedFile) */}
      {displayError && (
        <div
          role="alert"
          className="mt-3.5 rounded-xl border border-[#e3c3be] bg-[#fbefed] p-3.5 text-xs text-[#8f2e24]"
        >
          <div className="flex items-start gap-2">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#9c3227]" />
            <div className="min-w-0 flex-1">
              <p className="m-0 leading-relaxed">{displayError}</p>
              {selectedFile && !busy && !localError && (
                <button
                  type="button"
                  onClick={() => void handleSubmit()}
                  className="mt-2.5 inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#d6a39c] bg-white px-3 py-1 font-medium text-[#7c231a] hover:bg-[#f7dedb] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#b85d38]"
                >
                  <RefreshCw className="h-3 w-3" />
                  <span>Retry Upload</span>
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
