<#
.SYNOPSIS
    Start the Teachify (AI Learning Studio) backend and frontend development servers.
.DESCRIPTION
    Launches FastAPI (uvicorn --reload) and React/Vite (npm run dev) in two separate
    PowerShell terminal windows so logs and errors remain visible, validates prerequisites,
    verifies server readiness, and records launcher PIDs for safe shutdown via stop-dev.ps1.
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

function Fail-Startup {
    param([string]$Message)
    Write-Host ""
    Write-Host "[teachify] ERROR: $Message" -ForegroundColor Red
    exit 1
}

function ConvertTo-PsSingleQuotedLiteral {
    param([string]$Value)
    return "'" + $Value.Replace("'", "''") + "'"
}

function Get-ListeningPortOwner {
    param([int]$Port)
    try {
        $conns = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
        if ($conns) {
            return ($conns | Select-Object -First 1).OwningProcess
        }
    } catch {
        # Fallback for environments without NetTCPIP module
        $lines = netstat -ano 2>$null | Select-String -Pattern "[:.]$Port\s+.*LISTENING\s+(\d+)$"
        foreach ($line in $lines) {
            if ($line.Matches.Count -gt 0) {
                return [int]$line.Matches[0].Groups[1].Value
            }
        }
    }
    return $null
}

function Get-SafeProcessStartUtc {
    param([System.Diagnostics.Process]$Process)
    try {
        return $Process.StartTime.ToUniversalTime().ToString('o')
    } catch {
        return ''
    }
}

# 1. Detect project root from script location
$ProjectRoot = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
if (-not $ProjectRoot -or -not (Test-Path -LiteralPath $ProjectRoot)) {
    Fail-Startup "Could not determine the project root directory."
}

$BackendDir  = Join-Path $ProjectRoot 'backend'
$FrontendDir = Join-Path $ProjectRoot 'frontend'
$StateDir    = Join-Path $ProjectRoot '.dev-state'
$StateFile   = Join-Path $StateDir 'processes.json'

# 2. Verify backend and frontend directories
if (-not (Test-Path -LiteralPath $BackendDir -PathType Container)) {
    Fail-Startup "Backend directory not found at '$BackendDir'. Make sure you run .\start-dev.ps1 from the repository root."
}
$BackendMain = Join-Path (Join-Path $BackendDir 'app') 'main.py'
if (-not (Test-Path -LiteralPath $BackendMain -PathType Leaf)) {
    Fail-Startup "FastAPI entry point not found at '$BackendMain'."
}
if (-not (Test-Path -LiteralPath $FrontendDir -PathType Container)) {
    Fail-Startup "Frontend directory not found at '$FrontendDir'."
}
$PackageJson = Join-Path $FrontendDir 'package.json'
if (-not (Test-Path -LiteralPath $PackageJson -PathType Leaf)) {
    Fail-Startup "Frontend package.json not found at '$PackageJson'."
}
$NodeModulesDir = Join-Path $FrontendDir 'node_modules'
if (-not (Test-Path -LiteralPath $NodeModulesDir -PathType Container)) {
    Fail-Startup "Frontend dependencies are not installed ('$NodeModulesDir' missing). Run 'cd frontend; npm install' first."
}

# 3. Verify Python virtual environment (prefers parent starter .venv, falls back to repo-local paths)
$ParentDir = Split-Path -Parent $ProjectRoot
$VenvCandidates = @(
    (Join-Path $ParentDir '.venv'),
    (Join-Path $BackendDir '.venv'),
    (Join-Path $ProjectRoot '.venv')
)

$VenvDir = $null
$VenvActivate = $null
$VenvPython = $null
foreach ($candidate in $VenvCandidates) {
    $scriptsDir = Join-Path $candidate 'Scripts'
    $act = Join-Path $scriptsDir 'Activate.ps1'
    $py  = Join-Path $scriptsDir 'python.exe'
    if ((Test-Path -LiteralPath $act -PathType Leaf) -and (Test-Path -LiteralPath $py -PathType Leaf)) {
        $VenvDir = $candidate
        $VenvActivate = $act
        $VenvPython = $py
        break
    }
}

if (-not $VenvDir) {
    $tried = ($VenvCandidates -join "', '")
    Fail-Startup "Python virtual environment not found (checked: '$tried'). Create the venv and install backend/requirements.txt first."
}

Write-Step "Checking Python virtual environment at '$VenvDir'..."
& $VenvPython -c "import uvicorn, fastapi" 2>$null
if ($LASTEXITCODE -ne 0) {
    Fail-Startup "The virtual environment at '$VenvDir' is missing uvicorn or fastapi. Activate it and run 'pip install -r backend/requirements.txt'."
}

# 4. Verify Node.js and npm
$NodeCmd = Get-Command node -ErrorAction SilentlyContinue
if (-not $NodeCmd) {
    Fail-Startup "Node.js ('node') is not installed or not on PATH. Install Node.js 18+ and reopen PowerShell."
}
$NpmCmd = Get-Command npm -ErrorAction SilentlyContinue
if (-not $NpmCmd) {
    Fail-Startup "npm ('npm') is not installed or not on PATH. Reinstall Node.js 18+ cleanly."
}

$BackendEnv = Join-Path $BackendDir '.env'
if (-not (Test-Path -LiteralPath $BackendEnv -PathType Leaf)) {
    Write-Warn "backend/.env does not exist yet. Copy backend/.env.example to backend/.env and add GEMINI_API_KEY for AI generation."
}

# 5. Guard against duplicate tracked servers or occupied ports
if (Test-Path -LiteralPath $StateFile -PathType Leaf) {
    try {
        $existingState = Get-Content -LiteralPath $StateFile -Raw | ConvertFrom-Json
        $activeTracked = @()
        foreach ($entry in @($existingState.processes)) {
            if ($entry -and $entry.pid) {
                $p = Get-Process -Id ([int]$entry.pid) -ErrorAction SilentlyContinue
                if ($p -and -not $p.HasExited) {
                    $activeTracked += "$($entry.role) (PID $($entry.pid))"
                }
            }
        }
        if ($activeTracked.Count -gt 0) {
            Fail-Startup ("Teachify dev processes already appear to be running: " + ($activeTracked -join ', ') + ". Run .\stop-dev.ps1 first.")
        }
    } catch {
        # Stale or unreadable state file will be replaced cleanly below
    }
}

$port8000Pid = Get-ListeningPortOwner -Port 8000
if ($port8000Pid) {
    Fail-Startup "Port 8000 is already in use by PID $port8000Pid. Stop that process (or run .\stop-dev.ps1 if Teachify started it) and retry."
}
$port5173Pid = Get-ListeningPortOwner -Port 5173
if ($port5173Pid) {
    Fail-Startup "Port 5173 is already in use by PID $port5173Pid. Stop that process (or run .\stop-dev.ps1 if Teachify started it) and retry."
}

# 6. Prepare runner scripts in .dev-state (space-safe & PS 5.1 / PS 7 compatible)
if (-not (Test-Path -LiteralPath $StateDir -PathType Container)) {
    New-Item -ItemType Directory -Path $StateDir -Force | Out-Null
}

$BackendRunner  = Join-Path $StateDir 'run-backend.ps1'
$FrontendRunner = Join-Path $StateDir 'run-frontend.ps1'

$BackendScriptLines = @(
    "`$ErrorActionPreference = 'Stop'",
    "try { `$Host.UI.RawUI.WindowTitle = 'Teachify Backend (FastAPI :8000)' } catch {}",
    "Write-Host 'Activating Python virtual environment...' -ForegroundColor Cyan",
    ("& " + (ConvertTo-PsSingleQuotedLiteral $VenvActivate)),
    ("Set-Location -LiteralPath " + (ConvertTo-PsSingleQuotedLiteral $BackendDir)),
    "Write-Host 'Starting Teachify FastAPI backend at http://127.0.0.1:8000/ ...' -ForegroundColor Green",
    "python -m uvicorn app.main:app --reload",
    "if (`$LASTEXITCODE -ne 0) { Write-Host ('Backend exited with code ' + `$LASTEXITCODE) -ForegroundColor Red }"
)
$FrontendScriptLines = @(
    "`$ErrorActionPreference = 'Stop'",
    "try { `$Host.UI.RawUI.WindowTitle = 'Teachify Frontend (Vite :5173)' } catch {}",
    ("Set-Location -LiteralPath " + (ConvertTo-PsSingleQuotedLiteral $FrontendDir)),
    "Write-Host 'Starting Teachify Vite frontend at http://localhost:5173/ ...' -ForegroundColor Green",
    "npm run dev",
    "if (`$LASTEXITCODE -ne 0) { Write-Host ('Frontend exited with code ' + `$LASTEXITCODE) -ForegroundColor Red }"
)

# Use Windows PowerShell compatible ASCII/UTF-8 script files
[System.IO.File]::WriteAllLines($BackendRunner,  $BackendScriptLines,  (New-Object System.Text.ASCIIEncoding))
[System.IO.File]::WriteAllLines($FrontendRunner, $FrontendScriptLines, (New-Object System.Text.ASCIIEncoding))

# Select active PowerShell host binary (powershell.exe in 5.1, pwsh.exe in 7+)
$ShellExe = (Get-Process -Id $PID).Path
if (-not $ShellExe -or -not (Test-Path -LiteralPath $ShellExe -PathType Leaf)) {
    $ShellExe = if ($PSVersionTable.PSVersion.Major -ge 6) { 'pwsh.exe' } else { 'powershell.exe' }
}

# 7. Launch backend and frontend in separate open PowerShell windows
Write-Step "Launching backend terminal window..."
try {
    $BackendProc = Start-Process -FilePath $ShellExe -WorkingDirectory $BackendDir -ArgumentList @(
        '-NoExit',
        '-ExecutionPolicy', 'Bypass',
        '-File', ('"' + $BackendRunner + '"')
    ) -PassThru
} catch {
    Fail-Startup "Failed to launch backend terminal window: $($_.Exception.Message)"
}

Write-Step "Launching frontend terminal window..."
try {
    $FrontendProc = Start-Process -FilePath $ShellExe -WorkingDirectory $FrontendDir -ArgumentList @(
        '-NoExit',
        '-ExecutionPolicy', 'Bypass',
        '-File', ('"' + $FrontendRunner + '"')
    ) -PassThru
} catch {
    # Clean up already-launched backend window if frontend launch fails
    if ($BackendProc -and -not $BackendProc.HasExited) {
        Stop-Process -Id $BackendProc.Id -Force -ErrorAction SilentlyContinue
    }
    Fail-Startup "Failed to launch frontend terminal window: $($_.Exception.Message)"
}

Start-Sleep -Milliseconds 300

# Persist tracked root PIDs + creation timestamps so stop-dev.ps1 only stops our own trees
$StatePayload = @{
    projectRoot = $ProjectRoot
    venvDir     = $VenvDir
    startedAt   = (Get-Date).ToUniversalTime().ToString('o')
    processes   = @(
        @{
            role         = 'backend'
            pid          = $BackendProc.Id
            startTimeUtc = Get-SafeProcessStartUtc -Process $BackendProc
            port         = 8000
            runnerScript = $BackendRunner
        },
        @{
            role         = 'frontend'
            pid          = $FrontendProc.Id
            startTimeUtc = Get-SafeProcessStartUtc -Process $FrontendProc
            port         = 5173
            runnerScript = $FrontendRunner
        }
    )
}
$StateJson = $StatePayload | ConvertTo-Json -Depth 5
[System.IO.File]::WriteAllText($StateFile, $StateJson, (New-Object System.Text.ASCIIEncoding))

# 8. Wait for readiness checks on both URLs
Write-Step "Waiting for backend (/api/health) and frontend (localhost:5173) to become ready..."
$BackendReady  = $false
$FrontendReady = $false
$Deadline = (Get-Date).AddSeconds(40)

while ((Get-Date) -lt $Deadline) {
    if ($BackendProc.HasExited) {
        Fail-Startup "Backend PowerShell window exited unexpectedly (exit code $($BackendProc.ExitCode)). Check its terminal output or run .\stop-dev.ps1."
    }
    if ($FrontendProc.HasExited) {
        Fail-Startup "Frontend PowerShell window exited unexpectedly (exit code $($FrontendProc.ExitCode)). Check its terminal output or run .\stop-dev.ps1."
    }

    if (-not $BackendReady) {
        try {
            $resp = Invoke-WebRequest -Uri 'http://127.0.0.1:8000/api/health' -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
            if ($resp.StatusCode -eq 200) {
                $BackendReady = $true
            }
        } catch {}
    }

    if (-not $FrontendReady) {
        foreach ($feUrl in @('http://localhost:5173/', 'http://127.0.0.1:5173/')) {
            try {
                $fResp = Invoke-WebRequest -Uri $feUrl -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
                if ($fResp.StatusCode -eq 200) {
                    $FrontendReady = $true
                    break
                }
            } catch {}
        }
    }

    if ($BackendReady -and $FrontendReady) {
        break
    }
    Start-Sleep -Milliseconds 500
}

Write-Host ""
if ($BackendReady -and $FrontendReady) {
    Write-Ok "Teachify development servers are running!"
} else {
    Write-Warn "Servers launched, though readiness timed out cleanly (BackendReady=$BackendReady, FrontendReady=$FrontendReady). Inspect the two server windows for startup progress."
}

Write-Host ""
Write-Host "  Frontend : http://localhost:5173/" -ForegroundColor White
Write-Host "  Backend  : http://127.0.0.1:8000/" -ForegroundColor White
Write-Host "  API Docs : http://127.0.0.1:8000/docs" -ForegroundColor White
Write-Host ""
Write-Host "  Backend PID  : $($BackendProc.Id) (tracked)" -ForegroundColor Gray
Write-Host "  Frontend PID : $($FrontendProc.Id) (tracked)" -ForegroundColor Gray
Write-Host "  Stop servers : .\stop-dev.ps1" -ForegroundColor Yellow
Write-Host ""
