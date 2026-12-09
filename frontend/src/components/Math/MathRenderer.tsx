import { memo, useLayoutEffect, useMemo, useRef, useState } from 'react'
import katex, { type KatexOptions } from 'katex'

import { prepareLatexForKatex } from './mathUtils'

export interface MathRendererProps {
  latex: string
  displayMode?: boolean
  className?: string
  label?: string
  number?: string | number
  strict?: KatexOptions['strict']
  onError?: (error: Error, rawLatex: string) => void
  compact?: boolean
  visualOnly?: boolean
}

const DEFAULT_STRICT: KatexOptions['strict'] = (errorCode) => {
  if (errorCode === 'htmlExtension') return 'error'
  if (errorCode === 'unicodeTextInMathMode' || errorCode === 'mathVsTextUnits') return 'ignore'
  return 'ignore'
}

export const MathRenderer = memo(function MathRenderer({
  latex,
  displayMode = false,
  className = '',
  label,
  number,
  strict = DEFAULT_STRICT,
  onError,
  compact = false,
  visualOnly = false,
}: MathRendererProps) {
  const hostRef = useRef<HTMLSpanElement | null>(null)
  const onErrorRef = useRef(onError)
  onErrorRef.current = onError

  const prepared = useMemo(() => prepareLatexForKatex(latex), [latex])
  const renderKey = `${prepared.normalized}::${displayMode ? '1' : '0'}`
  const [renderErrorState, setRenderErrorState] = useState<{ key: string; message: string } | null>(null)

  useLayoutEffect(() => {
    const el = hostRef.current
    if (!prepared.valid) {
      if (el) el.textContent = ''
      const reason = prepared.errorReason || 'Invalid mathematical expression.'
      setRenderErrorState({ key: renderKey, message: reason })
      if (prepared.original.trim()) {
        onErrorRef.current?.(new Error(reason), prepared.original)
      }
      return
    }

    if (!el) return

    try {
      katex.render(prepared.normalized, el, {
        displayMode,
        output: visualOnly ? 'html' : 'htmlAndMathml',
        throwOnError: true,
        trust: false,
        strict,
        macros: {},
        maxExpand: 64,
        maxSize: 20,
      })
      setRenderErrorState((prev) => (prev ? null : prev))
    } catch (err) {
      el.textContent = ''
      const msg = err instanceof Error ? err.message : 'Unable to typeset LaTeX expression.'
      setRenderErrorState({ key: renderKey, message: msg })
      onErrorRef.current?.(err instanceof Error ? err : new Error(msg), prepared.original)
    }
  }, [prepared, renderKey, displayMode, strict])

  const renderError = renderErrorState && renderErrorState.key === renderKey ? renderErrorState.message : null
  const effectiveError = !prepared.valid ? prepared.errorReason : renderError

  // Pure inline math without card wrapper (prose / variable cells)
  if (!displayMode && !label && number === undefined) {
    if (effectiveError) {
      return (
        <code
          role="math"
          aria-hidden={visualOnly || undefined}
          aria-label={label ? `${label}: ${prepared.original}` : prepared.original}
          title={effectiveError}
          className={`inline-block rounded bg-[#f4efe3] px-1.5 py-0.5 font-mono text-[0.9em] text-[#5c3d24] ${className}`}
        >
          {prepared.original}
        </code>
      )
    }

    return (
      <span
        ref={hostRef}
        data-math-renderer="katex"
        data-display-mode="false"
        aria-hidden={visualOnly || undefined}
        aria-label={visualOnly ? undefined : label || prepared.original}
        className={`inline-block max-w-full align-middle ${className}`}
      />
    )
  }

  // Structured textbook equation block (or labeled inline pill) using phrasing span (`block`) to allow safe nesting inside prose
  return (
    <span
      data-math-block="true"
      className={`block rounded-xl border border-[#e3ddd0] bg-[#fcfbf8] ${
        compact ? 'px-2.5 py-1.5' : 'px-3.5 py-2.5'
      } ${className}`}
    >
      {(label || number !== undefined) && (
        <span className="mb-1 flex flex-wrap items-center justify-between gap-2">
          {label ? (
            <span className="font-mono text-[10px] font-medium tracking-[0.06em] text-[#3c6041] uppercase">
              {label}
            </span>
          ) : (
            <span />
          )}
          {number !== undefined && (
            <span className="rounded bg-[#eef3eb] px-1.5 py-0.5 font-mono text-[10px] font-medium text-[#2d4a31]">
              ({number})
            </span>
          )}
        </span>
      )}

      {effectiveError ? (
        <span
          role="math"
          aria-label={label ? `${label}: ${prepared.original}` : prepared.original}
          className="block space-y-1 rounded-lg border border-[#e6d1c3] bg-[#faf2ec] px-2.5 py-2"
        >
          <code className="block break-words font-mono text-xs text-[#4b3122]">
            {prepared.original || '(empty expression)'}
          </code>
          <span className="block font-mono text-[10px] text-[#8a4d2c]">
            Displayed as source notation ({effectiveError})
          </span>
        </span>
      ) : (
        <span
          className={
            displayMode ? 'als-math-display block text-[#1f241d]' : 'block max-w-full overflow-x-auto text-[#1f241d]'
          }
        >
          <span
            ref={hostRef}
            data-math-renderer="katex"
            data-display-mode={displayMode ? 'true' : 'false'}
            aria-label={label ? `${label}: ${prepared.original}` : prepared.original}
            className="block max-w-full"
          />
        </span>
      )}
    </span>
  )
})
