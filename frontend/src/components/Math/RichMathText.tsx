import { Fragment, memo, useMemo } from 'react'

import { MathRenderer } from './MathRenderer'
import { parseMathSegments } from './mathUtils'

export interface RichMathTextProps {
  text: string
  className?: string
  inlineOnly?: boolean
}

export const RichMathText = memo(function RichMathText({
  text,
  className = '',
  inlineOnly = false,
}: RichMathTextProps) {
  const segments = useMemo(() => parseMathSegments(text), [text])

  if (!text) return null

  return (
    <span className={`break-words ${className}`}>
      {segments.map((seg, idx) => {
        if (seg.type === 'code') {
          if (seg.fenced) {
            const cleaned = seg.content.replace(/^```[^\n]*\n?/, '').replace(/\n?```$/, '')
            return (
              <code
                key={`code-${idx}`}
                className="my-2 block overflow-x-auto whitespace-pre rounded-lg border border-[#e3ddd0] bg-[#f4f1e8] p-2.5 font-mono text-[11px] text-[#2d3129]"
              >
                {cleaned}
              </code>
            )
          }
          const inlineCode = seg.content.slice(1, -1)
          return (
            <code
              key={`code-${idx}`}
              className="rounded bg-[#f1ede3] px-1 py-0.5 font-mono text-[0.9em] text-[#2d3129]"
            >
              {inlineCode}
            </code>
          )
        }

        if (seg.type === 'math') {
          return (
            <MathRenderer
              key={`math-${idx}`}
              latex={seg.content}
              displayMode={inlineOnly ? false : seg.displayMode}
              className={seg.displayMode && !inlineOnly ? 'my-2' : 'mx-0.5'}
            />
          )
        }

        return <Fragment key={`txt-${idx}`}>{seg.content}</Fragment>
      })}
    </span>
  )
})
