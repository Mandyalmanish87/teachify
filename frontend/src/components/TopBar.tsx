import type { HealthStatus } from '../types/document'

interface TopBarProps {
  health: HealthStatus | null
  healthError: string
}

export function TopBar({ health, healthError }: TopBarProps) {
  const isReady = health?.status === 'ok' && health?.database === 'ok'

  return (
    <header className="flex h-20 items-center justify-between border-b border-[#dedbd1]">
      <a
        href="/"
        className="flex items-center gap-2.5 text-lg font-bold tracking-[-0.04em] text-[#272a24] no-underline"
      >
        <span className="text-2xl leading-none text-[#bd653f]" aria-hidden="true">
          ✳
        </span>
        <span>learning studio</span>
      </a>

      <div
        className="inline-flex items-center gap-2 rounded-full border border-[#dedbd1] bg-[#fbfaf6]/80 px-3.5 py-2 font-mono text-[11px] text-[#5e6056]"
        title={healthError || 'Connected to local FastAPI and SQLite backend'}
      >
        <span
          className={`h-2 w-2 rounded-full ${
            isReady
              ? 'bg-[#5a8b58]'
              : healthError
                ? 'bg-[#b4483a]'
                : 'animate-pulse bg-[#c7954b]'
          }`}
        />
        <span>
          {isReady
            ? 'Local workspace · SQLite ready'
            : healthError
              ? 'Backend offline'
              : 'Connecting to backend…'}
        </span>
      </div>
    </header>
  )
}
