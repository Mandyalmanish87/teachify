import { useRef, useState } from 'react'
import { FileUp, Loader2, Upload } from 'lucide-react'

interface UploadPanelProps {
  busy: boolean
  error: string
  onUpload: (file: File) => Promise<void>
}

const MAX_MB = 30

export function UploadPanel({ busy, error, onUpload }: UploadPanelProps) {
  const inputRef = useRef<HTMLInputElement | null>(null)
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [localError, setLocalError] = useState('')
  const [dragActive, setDragActive] = useState(false)

  function handleFileChoice(candidate: File | null) {
    setLocalError('')
    if (!candidate) {
      setSelectedFile(null)
      return
    }
    if (!candidate.name.toLowerCase().endsWith('.pdf')) {
      setSelectedFile(null)
      setLocalError('Please choose a valid .pdf file.')
      return
    }
    if (candidate.size === 0) {
      setSelectedFile(null)
      setLocalError('The selected PDF file is empty.')
      return
    }
    if (candidate.size > MAX_MB * 1024 * 1024) {
      setSelectedFile(null)
      setLocalError(`PDF exceeds the ${MAX_MB} MB upload limit.`)
      return
    }
    setSelectedFile(candidate)
  }

  async function handleSubmit() {
    if (!selectedFile || busy) return
    setLocalError('')
    await onUpload(selectedFile)
  }

  const displayError = localError || error

  return (
    <section className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-6 shadow-[0_14px_38px_rgba(45,42,33,0.05)]">
      <div className="mb-4 flex items-start justify-between">
        <div>
          <p className="m-0 font-mono text-[10px] tracking-[0.15em] text-[#b85d38]">
            SOURCE MATERIAL · PDF
          </p>
          <h2 className="mt-1.5 mb-0 font-serif text-xl font-medium tracking-[-0.02em] text-[#1f241d]">
            Add study material
          </h2>
        </div>
        <span className="rounded-full border border-[#e3ddd0] bg-[#f4f1e8] px-2.5 py-0.5 font-mono text-[10px] text-[#6d7064]">
          PDF · PyMuPDF
        </span>
      </div>

      <label
        onDragOver={(e) => {
          e.preventDefault()
          setDragActive(true)
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragActive(false)
          handleFileChoice(e.dataTransfer.files?.[0] ?? null)
        }}
        className={`flex min-h-[164px] cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border border-dashed px-5 py-6 text-center transition-colors ${
          dragActive
            ? 'border-[#b85d38] bg-[#f6ece3]'
            : 'border-[#cfc8b8] bg-[#f6f3eb] hover:border-[#b85d38]/70'
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept="application/pdf,.pdf"
          className="hidden"
          onChange={(e) => handleFileChoice(e.target.files?.[0] ?? null)}
        />
        <FileUp className="h-7 w-7 text-[#b85d38]" strokeWidth={1.75} />
        <strong className="max-w-full break-words text-sm font-semibold text-[#1f241d]">
          {selectedFile ? selectedFile.name : 'Choose or drop a textbook, notes, or slides PDF'}
        </strong>
        <span className="text-xs text-[#696d61]">
          {selectedFile
            ? `${(selectedFile.size / 1024 / 1024).toFixed(2)} MB · Ready to extract`
            : 'Extracts page numbers, chapters, and searchable text'}
        </span>
        <small className="font-mono text-[10px] text-[#8d8a7e]">
          Maximum file size: {MAX_MB} MB
        </small>
      </label>

      <button
        type="button"
        disabled={!selectedFile || busy}
        onClick={() => void handleSubmit()}
        className="mt-4 flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-[#2d3b31] px-4 py-3 text-[13px] font-medium text-[#fcfbf7] transition-colors hover:bg-[#222d25] disabled:cursor-not-allowed disabled:opacity-45"
      >
        {busy ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" />
            <span>Extracting pages & structure…</span>
          </>
        ) : (
          <>
            <Upload className="h-4 w-4" />
            <span>Upload & open in classroom</span>
          </>
        )}
      </button>

      {displayError && (
        <div
          role="alert"
          className="mt-3 rounded-xl border border-[#e3c3be] bg-[#fbefed] px-3.5 py-2.5 text-xs text-[#8f2e24]"
        >
          {displayError}
        </div>
      )}
    </section>
  )
}
