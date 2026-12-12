<#
.SYNOPSIS
    Safely stop only the Teachify backend and frontend processes launched by start-dev.ps1.
.DESCRIPTION
    Reads tracked shell PIDs and start timestamps from .dev-state/processes.json,
    walks each tracked launcher's descendant process tree cleanly via Win32_Process,
    and stops only those processes without affecting unrelated Python or Node.js processes.
#>

[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

function Write-Step {
    param([string]$Message)
    Write-Host "[teachify] $Message" -ForegroundColor Cyan
}

function Write-Ok {
    param([string]$Message)
    Write-Host "[teachify] $Message" -ForegroundColor Green
}

function Write-Warn {
    param([string]$Message)
    Write-Host "[teachify] WARNING: $Message" -ForegroundColor Yellow
}

function Test-RecordedProcessMatches {
    param(
        [int]$ProcessId,
        [string]$ExpectedStartUtc
    )
    $proc = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
    if (-not $proc -or $proc.HasExited) {
        return $false
    }
    if (-not $ExpectedStartUtc) {
        return $true
    }
    try {
        $expected = [DateTime]::Parse($ExpectedStartUtc).ToUniversalTime()
        $actual   = $proc.StartTime.ToUniversalTime()
        return ([Math]::Abs(($actual - $expected).TotalSeconds) -le 5)
    } catch {
        return $true
    }
}

function Get-DescendantProcessIds {
    param(
        [int]$RootPid,
        [object[]]$AllWin32Procs
    )
    # Walk children breadth-first, returning deepest descendants first for clean tree shutdown
    $ordered = New-Object System.Collections.Generic.List[int]
    $queue   = New-Object System.Collections.Generic.Queue[int]
    $seen    = New-Object 'System.Collections.Generic.HashSet[int]'

    $queue.Enqueue($RootPid)
    [void]$seen.Add($RootPid)

    while ($queue.Count -gt 0) {
        $curr = $queue.Dequeue()
        $children = $AllWin32Procs | Where-Object { [int]$_.ParentProcessId -eq $curr }
        foreach ($child in $children) {
            $cpid = [int]$child.ProcessId
            if (-not $seen.Contains($cpid)) {
                [void]$seen.Add($cpid)
                $queue.Enqueue($cpid)
                $ordered.Add($cpid)
            }
        }
    }

    # Reverse children (leaves first), then append RootPid last
    $result = New-Object System.Collections.Generic.List[int]
    for ($i = $ordered.Count - 1; $i -ge 0; $i--) {
        $result.Add($ordered[$i])
    }
    $result.Add($RootPid)
    return $result
}

$ProjectRoot = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
$StateDir    = Join-Path $ProjectRoot '.dev-state'
$StateFile   = Join-Path $StateDir 'processes.json'

if (-not (Test-Path -LiteralPath $StateFile -PathType Leaf)) {
    Write-Warn "No active launcher state found at '$StateFile'. Nothing to stop."
    exit 0
}

try {
    $State = Get-Content -LiteralPath $StateFile -Raw | ConvertFrom-Json
} catch {
    Write-Warn "Could not parse '$StateFile' ($($_.Exception.Message)). Removing stale state file."
    Remove-Item -LiteralPath $StateFile -Force -ErrorAction SilentlyContinue
    exit 0
}

# Snapshot Win32_Process once to trace child trees (python reloader/worker, cmd/node vite)
$Win32Procs = @()
try {
    $Win32Procs = @(Get-CimInstance -ClassName Win32_Process -ErrorAction Stop)
} catch {
    $Win32Procs = @(Get-WmiObject -Class Win32_Process -ErrorAction SilentlyContinue)
}

$StoppedCount = 0
foreach ($entry in @($State.processes)) {
    if (-not $entry -or -not $entry.pid) {
        continue
    }
    $rootPid = [int]$entry.pid
    $role    = [string]$entry.role
    $expectedStart = [string]$entry.startTimeUtc

    if (Test-RecordedProcessMatches -ProcessId $rootPid -ExpectedStartUtc $expectedStart) {
        $treePids = Get-DescendantProcessIds -RootPid $rootPid -AllWin32Procs $Win32Procs
        Write-Step "Stopping $role process tree (PIDs: $($treePids -join ', '))..."
        foreach ($targetPid in $treePids) {
            if ($targetPid -eq $PID) { continue }
            $targetProc = Get-Process -Id $targetPid -ErrorAction SilentlyContinue
            if ($targetProc -and -not $targetProc.HasExited) {
                Stop-Process -Id $targetPid -Force -ErrorAction SilentlyContinue
                $StoppedCount++
            }
        }
    } else {
        Write-Step "Tracked $role launcher (PID $rootPid) already exited."
    }
}

Remove-Item -LiteralPath $StateFile -Force -ErrorAction SilentlyContinue
Write-Ok "Stopped $StoppedCount Teachify launcher process(es). Unrelated Python/Node processes were left untouched."
