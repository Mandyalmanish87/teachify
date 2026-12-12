/**
 * Constrained recursive-descent AST parser & evaluator for mathematical plots.
 * Never uses eval(), new Function(), or dynamic JS execution.
 */

export const MAX_EXPR_LENGTH = 160
export const MAX_EXPR_TOKENS = 80
export const MAX_AST_DEPTH = 10

interface Token {
  kind: 'num' | 'ident' | 'op' | 'lparen' | 'rparen' | 'comma'
  value: string
}

const UNARY_FUNCS: Record<string, (v: number) => number> = {
  sin: Math.sin,
  cos: Math.cos,
  tan: Math.tan,
  exp: Math.exp,
  ln: Math.log,
  log: Math.log10,
  log10: Math.log10,
  sqrt: Math.sqrt,
  abs: Math.abs,
}

const BINARY_FUNCS: Record<string, (a: number, b: number) => number> = {
  min: Math.min,
  max: Math.max,
}

const CONSTANTS: Record<string, number> = {
  pi: Math.PI,
  e: Math.E,
}

const TOKEN_RE = /\s*(?:(\d+(?:\.\d+)?)|([A-Za-z_][A-Za-z0-9_]*)|([+\-*/^(),]))/y

function tokenize(expr: string): Token[] {
  if (!expr || !expr.trim()) {
    throw new Error('Expression cannot be empty.')
  }
  if (expr.length > MAX_EXPR_LENGTH) {
    throw new Error(`Expression exceeds maximum length (${MAX_EXPR_LENGTH}).`)
  }
  if (expr.includes('__') || expr.includes(';') || expr.includes('=')) {
    throw new Error('Expression contains disallowed assignment or statement symbols.')
  }

  const tokens: Token[] = []
  let pos = 0
  while (pos < expr.length) {
    if (/\s/.test(expr[pos])) {
      pos += 1
      continue
    }
    TOKEN_RE.lastIndex = pos
    const m = TOKEN_RE.exec(expr)
    if (!m) {
      throw new Error(`Unsupported character '${expr[pos]}' in expression.`)
    }
    pos = TOKEN_RE.lastIndex
    if (m[1] !== undefined) {
      tokens.push({ kind: 'num', value: m[1] })
    } else if (m[2] !== undefined) {
      tokens.push({ kind: 'ident', value: m[2] })
    } else {
      const op = m[3]
      if (op === '(') tokens.push({ kind: 'lparen', value: op })
      else if (op === ')') tokens.push({ kind: 'rparen', value: op })
      else if (op === ',') tokens.push({ kind: 'comma', value: op })
      else tokens.push({ kind: 'op', value: op })
    }
    if (tokens.length > MAX_EXPR_TOKENS) {
      throw new Error(`Expression exceeds token limit (${MAX_EXPR_TOKENS}).`)
    }
  }
  return tokens
}

export type CompiledMathFn = (x: number) => number
export type CompiledParametricMathFn = (env: Record<string, number>) => number

class AstParser {
  private pos = 0
  private readonly allowedVars: Set<string>
  constructor(
    private readonly tokens: Token[],
    allowedVars: Iterable<string> = ['x'],
  ) {
    this.allowedVars = new Set(allowedVars)
  }

  private peek(): Token | undefined {
    return this.tokens[this.pos]
  }

  private consume(): Token {
    const tok = this.tokens[this.pos]
    this.pos += 1
    return tok
  }

  parseParametric(): CompiledParametricMathFn {
    const fn = this.parseAddSub(0)
    if (this.pos < this.tokens.length) {
      throw new Error(`Unexpected token '${this.tokens[this.pos].value}'.`)
    }
    return fn
  }

  parse(): CompiledMathFn {
    const fn = this.parseParametric()
    return (x: number) => fn({ x })
  }

  private checkDepth(depth: number): void {
    if (depth > MAX_AST_DEPTH) {
      throw new Error(`Expression exceeds nesting limit (${MAX_AST_DEPTH}).`)
    }
  }

  private parseAddSub(depth: number): CompiledParametricMathFn {
    this.checkDepth(depth)
    let left = this.parseMulDiv(depth)
    while (true) {
      const tok = this.peek()
      if (tok && tok.kind === 'op' && (tok.value === '+' || tok.value === '-')) {
        this.consume()
        const right = this.parseMulDiv(depth)
        const prev = left
        left = tok.value === '+' ? (env) => prev(env) + right(env) : (env) => prev(env) - right(env)
      } else {
        break
      }
    }
    return left
  }

  private parseMulDiv(depth: number): CompiledParametricMathFn {
    this.checkDepth(depth)
    let left = this.parsePow(depth)
    while (true) {
      const tok = this.peek()
      if (tok && tok.kind === 'op' && (tok.value === '*' || tok.value === '/')) {
        this.consume()
        const right = this.parsePow(depth)
        const prev = left
        if (tok.value === '*') {
          left = (env) => prev(env) * right(env)
        } else {
          left = (env) => {
            const denom = right(env)
            if (Math.abs(denom) < 1e-12) return Number.NaN
            return prev(env) / denom
          }
        }
      } else {
        break
      }
    }
    return left
  }

  private parsePow(depth: number): CompiledParametricMathFn {
    this.checkDepth(depth)
    const base = this.parseUnary(depth)
    const tok = this.peek()
    if (tok && tok.kind === 'op' && tok.value === '^') {
      this.consume()
      const exp = this.parsePow(depth + 1)
      return (env) => {
        const av = base(env)
        const bv = exp(env)
        if (!Number.isFinite(av) || !Number.isFinite(bv) || Math.abs(bv) > 20) return Number.NaN
        return Math.pow(av, bv)
      }
    }
    return base
  }

  private parseUnary(depth: number): CompiledParametricMathFn {
    this.checkDepth(depth)
    const tok = this.peek()
    if (tok && tok.kind === 'op' && (tok.value === '+' || tok.value === '-')) {
      this.consume()
      const inner = this.parseUnary(depth + 1)
      return tok.value === '-' ? (env) => -inner(env) : inner
    }
    return this.parsePrimary(depth)
  }

  private parsePrimary(depth: number): CompiledParametricMathFn {
    this.checkDepth(depth)
    const tok = this.peek()
    if (!tok) {
      throw new Error('Unexpected end of expression.')
    }
    if (tok.kind === 'num') {
      this.consume()
      const val = Number(tok.value)
      return () => val
    }
    if (tok.kind === 'lparen') {
      this.consume()
      const inner = this.parseAddSub(depth + 1)
      const close = this.peek()
      if (!close || close.kind !== 'rparen') {
        throw new Error('Unclosed parenthesis in expression.')
      }
      this.consume()
      return inner
    }
    if (tok.kind === 'ident') {
      this.consume()
      const next = this.peek()
      if (next && next.kind === 'lparen') {
        this.consume()
        const lower = tok.value.toLowerCase()
        if (lower in UNARY_FUNCS) {
          const arg = this.parseAddSub(depth + 1)
          const close = this.peek()
          if (!close || close.kind !== 'rparen') {
            throw new Error(`Expected ')' after '${tok.value}(...)'.`)
          }
          this.consume()
          const f = UNARY_FUNCS[lower]
          return (env) => {
            const v = f(arg(env))
            return Number.isFinite(v) ? v : Number.NaN
          }
        }
        if (lower in BINARY_FUNCS) {
          const arg1 = this.parseAddSub(depth + 1)
          const comma = this.peek()
          if (!comma || comma.kind !== 'comma') {
            throw new Error(`Expected ',' in '${tok.value}(a, b)'.`)
          }
          this.consume()
          const arg2 = this.parseAddSub(depth + 1)
          const close = this.peek()
          if (!close || close.kind !== 'rparen') {
            throw new Error(`Expected ')' after '${tok.value}(a, b)'.`)
          }
          this.consume()
          const f2 = BINARY_FUNCS[lower]
          return (env) => f2(arg1(env), arg2(env))
        }
        throw new Error(`Unsupported function '${tok.value}'.`)
      }
      if (this.allowedVars.has(tok.value)) {
        const varName = tok.value
        return (env) => {
          const v = env[varName]
          return Number.isFinite(v) ? v : Number.NaN
        }
      }
      const lowerConst = tok.value.toLowerCase()
      if (lowerConst in CONSTANTS) {
        const c = CONSTANTS[lowerConst]
        return () => c
      }
      throw new Error(`Unsupported variable or symbol '${tok.value}'.`)
    }
    throw new Error(`Unexpected token '${tok.value}'.`)
  }
}

export function compileSafeParametricMathExpression(
  expr: string,
  allowedVars: Iterable<string> = ['x'],
): { ok: true; fn: CompiledParametricMathFn } | { ok: false; error: string } {
  try {
    const tokens = tokenize(expr)
    const fn = new AstParser(tokens, allowedVars).parseParametric()
    return { ok: true, fn }
  } catch (err) {
    return {
      ok: false,
      error: err instanceof Error ? err.message : 'Invalid mathematical expression.',
    }
  }
}

export function compileSafeMathExpression(
  expr: string,
): { ok: true; fn: CompiledMathFn } | { ok: false; error: string } {
  try {
    const tokens = tokenize(expr)
    const fn = new AstParser(tokens, ['x']).parse()
    return { ok: true, fn }
  } catch (err) {
    return {
      ok: false,
      error: err instanceof Error ? err.message : 'Invalid mathematical expression.',
    }
  }
}

export interface SampledPoint {
  x: number
  y: number
}

function sampleCompiledFn(
  evalAtX: (x: number) => number,
  xMin: number,
  xMax: number,
  yMin: number,
  yMax: number,
  steps = 140,
): SampledPoint[][] {
  const safeSteps = Math.max(16, Math.min(240, steps))
  const spanY = Math.max(1e-6, yMax - yMin)
  const segments: SampledPoint[][] = []
  let current: SampledPoint[] = []
  let prevY: number | null = null

  for (let i = 0; i <= safeSteps; i += 1) {
    const x = xMin + ((xMax - xMin) * i) / safeSteps
    const y = evalAtX(x)
    const outOfJumpBounds =
      !Number.isFinite(y) ||
      Math.abs(y) > 1e6 ||
      (prevY !== null && Math.abs(y - prevY) > spanY * 2.4)

    if (outOfJumpBounds) {
      if (current.length > 0) {
        segments.push(current)
        current = []
      }
      prevY = Number.isFinite(y) ? y : null
      if (Number.isFinite(y) && Math.abs(y) <= 1e6 && y >= yMin - spanY && y <= yMax + spanY) {
        current.push({ x, y })
      }
    } else {
      current.push({ x, y })
      prevY = y
    }
  }
  if (current.length > 0) segments.push(current)

  return segments
}

export function samplePlotExpression(
  expr: string,
  xMin: number,
  xMax: number,
  yMin: number,
  yMax: number,
  steps = 140,
): { segments: SampledPoint[][]; error: string | null } {
  const compiled = compileSafeMathExpression(expr)
  if (!compiled.ok) {
    return { segments: [], error: compiled.error }
  }
  return { segments: sampleCompiledFn(compiled.fn, xMin, xMax, yMin, yMax, steps), error: null }
}

export function sampleParametricPlotExpression(
  expr: string,
  env: Record<string, number>,
  xMin: number,
  xMax: number,
  yMin: number,
  yMax: number,
  steps = 140,
): { segments: SampledPoint[][]; error: string | null } {
  const allowedVars = [...Object.keys(env), 'x']
  const compiled = compileSafeParametricMathExpression(expr, allowedVars)
  if (!compiled.ok) {
    return { segments: [], error: compiled.error }
  }
  return {
    segments: sampleCompiledFn((x) => compiled.fn({ ...env, x }), xMin, xMax, yMin, yMax, steps),
    error: null,
  }
}
