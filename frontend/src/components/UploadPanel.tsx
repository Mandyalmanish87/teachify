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
    <section className="rounded-[13px] border border-[#e4e0d6] bg-[#fbfaf6] p-6 shadow-[0_12px_35px_rgba(80,69,42,0.04)]">
      <div className="mb-4 flex items-start justify-between">
        <div>
          <p className="m-0 font-mono text-[10px] tracking-[0.15em] text-[#a35e40]">
            PHASE 01 · INGESTION
          </p>
          <h2 className="mt-1.5 mb-0 text-xl font-semibold tracking-[-0.03em] text-[#262923]">
            Upload learning material
          </h2>
        </div>
        <span className="font-mono text-[10px] text-[#99978d]">PDF + PyMuPDF</span>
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
        className={`flex min-h-[168px] cursor-pointer flex-col items-center justify-center gap-2 rounded-[9px] border border-dashed px-5 py-6 text-center transition-colors ${
          dragActive
            ? 'border-[#a45d40] bg-[#f5ebe2]'
            : 'border-[#c9c2b3] bg-[#f7f5ef] hover:border-[#a45d40]/70'
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept="application/pdf,.pdf"
          className="hidden"
          onChange={(e) => handleFileChoice(e.target.files?.[0] ?? null)}
        />
        <FileUp className="h-7 w-7 text-[#a45d40]" strokeWidth={1.75} />
        <strong className="max-w-full break-words text-sm font-semibold text-[#262923]">
          {selectedFile ? selectedFile.name : 'Choose or drop a PDF to begin'}
        </strong>
        <span className="text-xs text-[#77786e]">
          {selectedFile
            ? `${(selectedFile.size / 1024 / 1024).toFixed(2)} MB · Ready to extract`
            : 'Extracts page text, metadata & headings'}
        </span>
        <small className="font-mono text-[10px] text-[#aaa69b]">
          Maximum file size: {MAX_MB} MB
        </small>
      </label>

      <button
        type="button"
        disabled={!selectedFile || busy}
        onClick={() => void handleSubmit()}
        className="mt-4 flex w-full cursor-pointer items-center justify-center gap-2 rounded-[7px] bg-[#303c32] px-4 py-3.5 text-[13px] font-medium text-[#fffdf6] transition-opacity hover:bg-[#273129] disabled:cursor-not-allowed disabled:opacity-45"
      >
        {busy ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" />
            <span>Extracting text & headings…</span>
          </>
        ) : (
          <>
            <Upload className="h-4 w-4" />
            <span>Upload and extract PDF</span>
          </>
        )}
      </button>

      {displayError && (
        <div
          role="alert"
          className="mt-3 rounded-[7px] border border-[#e3c3be] bg-[#fbefed] px-3.5 py-2.5 text-xs text-[#8f2e24]"
        >
          {displayError}
        </div>
      )}
    </section>
  )
}
