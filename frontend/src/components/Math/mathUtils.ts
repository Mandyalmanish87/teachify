export const MAX_LATEX_INPUT_LENGTH = 2000
export const MAX_BRACE_DEPTH = 14
export const MAX_NESTED_OPS = 24

const DANGEROUS_COMMAND_RE =
  /\\(?:url|href|includegraphics|htmlClass|htmlId|htmlStyle|htmlData|write18|input|include|catcode|def|gdef|edef|xdef|let|newread|openin|read|readline)\b/i

const DANGEROUS_HTML_RE =
  /<\s*\/?\s*(?:script|svg|iframe|object|embed|style|img|html|body|div|span|a)\b|javascript\s*:|on[a-z]+\s*=/i

const UNICODE_REPLACEMENTS: Array<[RegExp, string]> = [
  [/\u2212/g, '-'],
  [/\u00a0/g, ' '],
  [/\u2264/g, '\\le '],
  [/\u2265/g, '\\ge '],
  [/\u2260/g, '\\neq '],
  [/\u2248/g, '\\approx '],
  [/\u00b1/g, '\\pm '],
  [/\u00d7/g, '\\times '],
  [/\u00f7/g, '\\div '],
  [/\u00b7/g, '\\cdot '],
  [/\u2192/g, '\\to '],
  [/\u03b1/g, '\\alpha '],
  [/\u03b2/g, '\\beta '],
  [/\u03b3/g, '\\gamma '],
  [/\u03b4/g, '\\delta '],
  [/\u03b5/g, '\\epsilon '],
  [/\u03b8/g, '\\theta '],
  [/\u03bb/g, '\\lambda '],
  [/\u03bc/g, '\\mu '],
  [/\u03c0/g, '\\pi '],
  [/\u03c1/g, '\\rho '],
  [/\u03c3/g, '\\sigma '],
  [/\u03c6/g, '\\varphi '],
  [/\u03c9/g, '\\omega '],
  [/\u0394/g, '\\Delta '],
  [/\u03a9/g, '\\Omega '],
  [/\u03a3/g, '\\Sigma '],
  [/\u03a0/g, '\\Pi '],
  [/\u221e/g, '\\infty '],
]

export interface NormalizedLatexResult {
  original: string
  normalized: string
  valid: boolean
  errorReason: string | null
}

/**
 * Conservatively strip balanced outer math delimiters (e.g. `\[...\]` or `\(...\)`)
 * while preserving the underlying mathematical notation verbatim.
 */
export function stripBalancedMathDelimiters(raw: string): string {
  const trimmed = raw.trim()
  if (trimmed.startsWith('\\[') && trimmed.endsWith('\\]') && trimmed.length > 4) {
    return trimmed.slice(2, -2).trim()
  }
  if (trimmed.startsWith('\\(') && trimmed.endsWith('\\)') && trimmed.length > 4) {
    return trimmed.slice(2, -2).trim()
  }
  if (trimmed.startsWith('$$') && trimmed.endsWith('$$') && trimmed.length > 4) {
    return trimmed.slice(2, -2).trim()
  }
  return trimmed
}

export function validateLatexSafety(input: string): string | null {
  if (!input || !input.trim()) {
    return 'Expression is empty.'
  }
  if (input.length > MAX_LATEX_INPUT_LENGTH) {
    return `Expression exceeds maximum length (${MAX_LATEX_INPUT_LENGTH} characters).`
  }
  if (DANGEROUS_COMMAND_RE.test(input)) {
    return 'Expression contains disallowed TeX macro or active link command.'
  }
  if (DANGEROUS_HTML_RE.test(input)) {
    return 'Expression contains disallowed HTML or script content.'
  }

  let depth = 0
  let maxDepth = 0
  for (let i = 0; i < input.length; i += 1) {
    const ch = input[i]
    if (ch === '\\') {
      i += 1
      continue
    }
    if (ch === '{') {
      depth += 1
      if (depth > maxDepth) maxDepth = depth
      if (maxDepth > MAX_BRACE_DEPTH) {
        return `Expression exceeds maximum brace nesting depth (${MAX_BRACE_DEPTH}).`
      }
    } else if (ch === '}') {
      depth -= 1
      if (depth < 0) {
        return 'Expression contains unmatched closing brace.'
      }
    }
  }
  if (depth !== 0) {
    return 'Expression contains unclosed brace.'
  }

  const nestedOpCount = (input.match(/\\(?:frac|dfrac|tfrac|sqrt|begin)\b/g) || []).length
  if (nestedOpCount > MAX_NESTED_OPS) {
    return 'Expression exceeds maximum nested operator complexity.'
  }

  return null
}

/**
 * Deterministic, meaning-preserving normalization for PDF/AI LaTeX expressions before KaTeX rendering.
 * Never alters signs, subscripts, coefficients, or variable names.
 */
export function prepareLatexForKatex(raw: string): NormalizedLatexResult {
  const original = raw ?? ''
  const unwrapped = stripBalancedMathDelimiters(original)
  if (!unwrapped) {
    return {
      original,
      normalized: '',
      valid: false,
      errorReason: 'Expression is empty.',
    }
  }

  let normalized = unwrapped
  for (const [pattern, replacement] of UNICODE_REPLACEMENTS) {
    normalized = normalized.replace(pattern, replacement)
  }
  normalized = normalized.replace(/[ \t]{2,}/g, ' ').trim()

  const safetyError = validateLatexSafety(normalized)
  if (safetyError) {
    return {
      original,
      normalized,
      valid: false,
      errorReason: safetyError,
    }
  }

  return {
    original,
    normalized,
    valid: true,
    errorReason: null,
  }
}

export type MathSegment =
  | { type: 'text'; content: string }
  | { type: 'code'; content: string; fenced: boolean }
  | { type: 'math'; content: string; raw: string; displayMode: boolean }

const CODE_OR_URL_RE = /```[\s\S]*?```|`[^`\n]+`|https?:\/\/[^\s<>\])"']+/g

const MATH_CONTENT_SIGNAL_RE = /[\\_^=<>+\-*/]|\\(?:alpha|beta|gamma|delta|theta|lambda|mu|pi|rho|sigma|varphi|omega|frac|sqrt|int|sum|cdot|times)\b/

function isPlausibleSingleDollarMath(inner: string, rawFull: string, textBefore: string, textAfter: string): boolean {
  if (!inner || inner.length > 240 || /\n/.test(inner)) return false
  if (/^\s|\s$/.test(inner)) return false
  // Currency like "$100" or "$5.50" or two currency tokens "$10 and $20"
  if (/^\d[\d,.]*$/.test(inner.trim())) return false
  if (/^\d[\d,.]*\s+[A-Za-z]{2,}/.test(inner.trim())) return false
  // Shell variables like $HOME, $PATH, or $API_KEY (keep single-letter math subscripts like $R_2$ or $I_C$)
  if (/^(?:[A-Z]{2,}(?:_[A-Z0-9]+)*|_[A-Z0-9_]+)$/.test(inner.trim())) return false
  // Word glued immediately to "$" (like "foo$bar$")
  if (/[A-Za-z0-9]$/.test(textBefore) && !textBefore.endsWith('\\')) return false
  if (/^[A-Za-z]/.test(textAfter)) return false
  void rawFull
  return MATH_CONTENT_SIGNAL_RE.test(inner) || /^[A-Za-z]$/.test(inner.trim())
}

function parsePlainChunkForMath(chunk: string): MathSegment[] {
  const out: MathSegment[] = []
  let cursor = 0

  while (cursor < chunk.length) {
    // 1. Block display math \[ ... \]
    const blockIdx = chunk.indexOf('\\[', cursor)
    // 2. Display math $$ ... $$
    const ddollarIdx = chunk.indexOf('$$', cursor)
    // 3. Inline math \( ... \)
    const inlineIdx = chunk.indexOf('\\(', cursor)
    // 4. Conservative single-dollar $...$
    let dollarIdx = -1
    let scan = cursor
    while (scan < chunk.length) {
      const idx = chunk.indexOf('$', scan)
      if (idx === -1) break
      if (chunk[idx - 1] === '\\') {
        scan = idx + 1
        continue
      }
      if (chunk[idx + 1] === '$') {
        scan = idx + 2
        continue
      }
      dollarIdx = idx
      break
    }

    const candidates: Array<{ idx: number; kind: 'block' | 'ddollar' | 'inline' | 'dollar' }> = []
    if (blockIdx !== -1) candidates.push({ idx: blockIdx, kind: 'block' })
    if (ddollarIdx !== -1) candidates.push({ idx: ddollarIdx, kind: 'ddollar' })
    if (inlineIdx !== -1) candidates.push({ idx: inlineIdx, kind: 'inline' })
    if (dollarIdx !== -1) candidates.push({ idx: dollarIdx, kind: 'dollar' })

    if (candidates.length === 0) {
      out.push({ type: 'text', content: chunk.slice(cursor) })
      break
    }

    candidates.sort((a, b) => a.idx - b.idx)
    const next = candidates[0]
    if (next.idx > cursor) {
      out.push({ type: 'text', content: chunk.slice(cursor, next.idx) })
    }

    if (next.kind === 'block') {
      const end = chunk.indexOf('\\]', next.idx + 2)
      if (end === -1) {
        out.push({ type: 'text', content: chunk.slice(next.idx, next.idx + 2) })
        cursor = next.idx + 2
        continue
      }
      const raw = chunk.slice(next.idx, end + 2)
      const inner = chunk.slice(next.idx + 2, end).trim()
      if (!inner) {
        out.push({ type: 'text', content: raw })
      } else {
        out.push({ type: 'math', content: inner, raw, displayMode: true })
      }
      cursor = end + 2
      continue
    }

    if (next.kind === 'ddollar') {
      const end = chunk.indexOf('$$', next.idx + 2)
      if (end === -1) {
        out.push({ type: 'text', content: chunk.slice(next.idx, next.idx + 2) })
        cursor = next.idx + 2
        continue
      }
      const raw = chunk.slice(next.idx, end + 2)
      const inner = chunk.slice(next.idx + 2, end).trim()
      if (!inner) {
        out.push({ type: 'text', content: raw })
      } else {
        out.push({ type: 'math', content: inner, raw, displayMode: true })
      }
      cursor = end + 2
      continue
    }

    if (next.kind === 'inline') {
      const end = chunk.indexOf('\\)', next.idx + 2)
      if (end === -1) {
        out.push({ type: 'text', content: chunk.slice(next.idx, next.idx + 2) })
        cursor = next.idx + 2
        continue
      }
      const raw = chunk.slice(next.idx, end + 2)
      const inner = chunk.slice(next.idx + 2, end).trim()
      if (!inner) {
        out.push({ type: 'text', content: raw })
      } else {
        out.push({ type: 'math', content: inner, raw, displayMode: false })
      }
      cursor = end + 2
      continue
    }

    // Single `$...$` fallback check
    let close = -1
    let closeScan = next.idx + 1
    while (closeScan < chunk.length) {
      const idx = chunk.indexOf('$', closeScan)
      if (idx === -1) break
      if (chunk[idx - 1] === '\\') {
        closeScan = idx + 1
        continue
      }
      if (chunk[idx + 1] === '$') {
        close = -1
        break
      }
      close = idx
      break
    }

    if (close === -1) {
      out.push({ type: 'text', content: '$' })
      cursor = next.idx + 1
      continue
    }

    const raw = chunk.slice(next.idx, close + 1)
    const inner = chunk.slice(next.idx + 1, close)
    const before = chunk.slice(Math.max(0, next.idx - 4), next.idx)
    const after = chunk.slice(close + 1, close + 5)

    if (isPlausibleSingleDollarMath(inner, raw, before, after)) {
      out.push({ type: 'math', content: inner.trim(), raw, displayMode: false })
      cursor = close + 1
    } else {
      out.push({ type: 'text', content: '$' })
      cursor = next.idx + 1
    }
  }

  return out
}

/**
 * Split tutor/explanation prose into plain text, code spans/blocks, and inline/display math expressions.
 * Excludes code blocks, URLs, currency figures, shell variables, and unclosed delimiters.
 */
export function parseMathSegments(text: string): MathSegment[] {
  if (!text) return []

  const segments: MathSegment[] = []
  let lastIndex = 0
  CODE_OR_URL_RE.lastIndex = 0

  let match: RegExpExecArray | null
  while ((match = CODE_OR_URL_RE.exec(text)) !== null) {
    if (match.index > lastIndex) {
      segments.push(...parsePlainChunkForMath(text.slice(lastIndex, match.index)))
    }
    const token = match[0]
    if (token.startsWith('http://') || token.startsWith('https://')) {
      segments.push({ type: 'text', content: token })
    } else {
      segments.push({
        type: 'code',
        content: token,
        fenced: token.startsWith('```'),
      })
    }
    lastIndex = match.index + token.length
  }

  if (lastIndex < text.length) {
    segments.push(...parsePlainChunkForMath(text.slice(lastIndex)))
  }

  return segments
}
