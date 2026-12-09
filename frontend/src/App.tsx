import { useState } from 'react'

type Page = { page_number: number; text: string }
type UploadResult = {
  document_id: string
  filename: string
  page_count: number
  extracted_characters: number
  pages: Page[]
  note?: string | null
}

const API_BASE = 'http://127.0.0.1:8000'

export default function App() {
  const [file, setFile] = useState<File | null>(null)
  const [result, setResult] = useState<UploadResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function upload() {
    if (!file) return
    setBusy(true)
    setError('')
    setResult(null)
    const body = new FormData()
    body.append('file', file)

    try {
      const response = await fetch(`${API_BASE}/api/documents/upload`, {
        method: 'POST',
        body,
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Upload failed.')
      setResult(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="shell">
      <nav className="topbar">
        <a className="brand" href="#"><span className="brand-mark">✳</span> learning studio</a>
        <span className="local-pill"><span /> Local workspace</span>
      </nav>

      <section className="hero">
        <p className="eyebrow">YOUR PERSONAL AI CLASSROOM</p>
        <h1>Turn what you read<br /><em>into what you understand.</em></h1>
        <p className="intro">Bring a PDF. We'll help turn it into lessons, visual explanations and conversations that make ideas click.</p>
      </section>

      <section className="workspace">
        <div className="upload-card">
          <div className="card-heading">
            <div>
              <p className="eyebrow">GET STARTED</p>
              <h2>Bring your learning material</h2>
            </div>
            <span className="step">01 / 04</span>
          </div>

          <label className="dropzone">
            <input
              type="file"
              accept="application/pdf,.pdf"
              onChange={(e) => {
                setFile(e.target.files?.[0] ?? null)
                setResult(null)
                setError('')
              }}
            />
            <span className="file-icon">↥</span>
            <strong>{file ? file.name : 'Choose a PDF to begin'}</strong>
            <span>{file ? `${(file.size / 1024 / 1024).toFixed(2)} MB` : 'Select a file from your device · PDF only'}</span>
            <small>Maximum file size: 30 MB</small>
          </label>

          <button className="primary-button" disabled={!file || busy} onClick={upload}>
            {busy ? 'Reading your document…' : 'Upload and understand PDF'} <span>↗</span>
          </button>
          {error && <p className="error">{error}</p>}
          {result && (
            <div className="result">
              <div className="result-head">
                <span className="success-mark">✓</span>
                <div><strong>Document received</strong><small>{result.filename}</small></div>
              </div>
              <div className="stats">
                <div><strong>{result.page_count}</strong><small>Pages</small></div>
                <div><strong>{result.extracted_characters.toLocaleString()}</strong><small>Characters extracted</small></div>
              </div>
              {result.note && <p className="notice">{result.note}</p>}
              <details>
                <summary>Preview extracted text</summary>
                {result.pages.slice(0, 3).map(page => (
                  <article className="page-preview" key={page.page_number}>
                    <small>PAGE {page.page_number}</small>
                    <p>{page.text || 'No selectable text on this page.'}</p>
                  </article>
                ))}
              </details>
              <p className="next-step">Next milestone: turn this document into a structured lesson plan.</p>
            </div>
          )}
        </div>

        <aside className="side-note">
          <span className="sparkle">✳</span>
          <p className="eyebrow">THE IDEA</p>
          <h3>Not another PDF reader.</h3>
          <p>A learning space where an AI teacher can explain, draw, narrate and check your understanding.</p>
          <div className="feature-list">
            <span>↗ Interactive teaching</span>
            <span>↗ Guided lectures</span>
            <span>↗ Visual explanations</span>
            <span>↗ Knowledge checks</span>
          </div>
          <p className="coming">Your classroom is being built, one milestone at a time.</p>
        </aside>
      </section>
      <footer><span>AI LEARNING STUDIO</span><span>Built for curious minds.</span></footer>
    </main>
  )
}
