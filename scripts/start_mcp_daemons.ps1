# FLOSS/scripts/start_mcp_daemons.ps1 — start OmniRoute + both MCP daemons if not already up.
# Idempotent: PID guard in mcp_daemon.py makes re-runs safe (second launch self-exits).
# Register as a Scheduled Task:
#   schtasks /Create /TN "FLOSS-MCP-Daemons" /TR "powershell -WindowStyle Hidden -File C:\~shit\FLOSS\scripts\start_mcp_daemons.ps1" /SC ONLOGON /RU "MSI\kalis" /RL LIMITED /F

# Use -Only room to start the coordination room. -DryRun previews the selection.
# The scheduled task and other no-argument callers keep the original service set.
[CmdletBinding(PositionalBinding = $false)]
param(
    [string[]]$Only = @('consensus', 'ensemble', 'omniroute'),
    [switch]$DryRun
)

# powershell -File passes comma-separated selections as one string.
$knownDaemons = @('consensus', 'ensemble', 'room', 'omniroute')
$Only = @($Only | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$unknownDaemons = @($Only | Where-Object { $knownDaemons -cnotcontains $_ })
if ($Only.Count -eq 0 -or $unknownDaemons.Count -gt 0) {
    Write-Host "[FLOSS MCP] -Only takes: $($knownDaemons -join ', '). Not understood: $($unknownDaemons -join ', ')"
    exit 2
}

# Resolve the log for the preview and the child process using the same inputs.
$workspace = Split-Path -Parent $PSScriptRoot
if ($Only -contains 'room') {
    $roomRoot = if ($env:COORDINATION_ROOM_ROOT) { $env:COORDINATION_ROOM_ROOT } else { $workspace }
    $roomLog = $env:COORDINATION_ROOM_LOG
    if (-not $roomLog) {
        $checkoutParent = Split-Path -Parent $workspace
        $intakeRoot = if ((Split-Path -Leaf $checkoutParent) -eq '.worktrees') {
            Split-Path -Parent (Split-Path -Parent $checkoutParent)
        } else {
            $checkoutParent
        }
        $roomLog = Join-Path $intakeRoot '.agent-surface\rooms\default\events.jsonl'
    }
    Write-Host "[FLOSS MCP] coordination room log: $roomLog (root $roomRoot)"
}

if ($DryRun) {
    if ($Only -contains 'consensus') {
        Write-Host "[FLOSS MCP] WOULD_START packages.metacoordinator_mcp.server (consensus gateway (:7331))"
    }
    if ($Only -contains 'ensemble') {
        Write-Host "[FLOSS MCP] WOULD_START packages.reasoning_ensemble.mcp_server (reasoning ensemble (:7332))"
    }
    if ($Only -contains 'room') {
        Write-Host "[FLOSS MCP] WOULD_START packages.coordination_room.server (coordination room (:7334))"
    }
    if ($Only -contains 'omniroute') {
        Write-Host "[FLOSS MCP] WOULD_START omniroute (or find it already running)"
    }
    return
}

$env:PYTHONPATH = $workspace
# `$workspace` is the REPOSITORY root here (parent of scripts/), despite the
# name. Aliased so the identity calls below read correctly, and the agent
# directory is resolved the same way mcp_daemon.py and the stop script do.
$repoRoot = $workspace
$flossAgent = if ($env:FLOSS_AGENT_DIR) { $env:FLOSS_AGENT_DIR } else { "$env:USERPROFILE\.floss_agent" }

# Honour an explicit interpreter, then a venv inside the checkout, then PATH.
if ($env:FLOSS_PYTHON) {
    $py = $env:FLOSS_PYTHON
} elseif (Test-Path (Join-Path $workspace "venv\Scripts\python.exe")) {
    $py = Join-Path $workspace "venv\Scripts\python.exe"
} else {
    # `?.` is PowerShell 7.1+. The documented Scheduled Task registers this
    # with `powershell`, which is Windows PowerShell 5.1 -- and 5.1 fails to
    # PARSE the whole file on that operator, so no daemon starts at all.
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    $py = if ($cmd) { $cmd.Source } else { $null }
}
if (-not $py -or -not (Test-Path $py)) {
    Write-Error "[FLOSS MCP] No usable Python found. Set FLOSS_PYTHON to an interpreter, or create $workspace\venv."
    exit 1
}

$launchIssues = @()

function Complete-StartupRequests {
    if ($launchIssues.Count -gt 0) {
        Write-Host "[FLOSS MCP] STARTUP INCOMPLETE:"
        foreach ($issue in $launchIssues) {
            Write-Host "[FLOSS MCP]   $issue"
        }
        exit 1
    }
    Write-Host "[FLOSS MCP] Start requests completed: $($Only -join ', '). Port readiness requires a separate check."
}

$modules = [ordered]@{
    consensus = 'packages.metacoordinator_mcp.server'
    ensemble  = 'packages.reasoning_ensemble.mcp_server'
}
foreach ($service in $modules.Keys) {
    if ($Only -contains $service) {
        try {
            Start-Process -WindowStyle Hidden -WorkingDirectory $workspace $py "-m $($modules[$service])" -ErrorAction Stop
        } catch {
            $launchIssues += "$service - launch failed: $($_.Exception.Message)"
        }
    }
}

if ($Only -contains 'room') {
    # Use the shared log from a worktree and honor explicit caller bindings.
    $previousRoot = $env:COORDINATION_ROOM_ROOT
    $previousLog = $env:COORDINATION_ROOM_LOG
    try {
        $env:COORDINATION_ROOM_ROOT = $roomRoot
        $env:COORDINATION_ROOM_LOG = $roomLog
        $roomProc = Start-Process -WindowStyle Hidden -PassThru -WorkingDirectory $workspace $py "-m packages.coordination_room.server" -ErrorAction Stop
    } finally {
        $env:COORDINATION_ROOM_ROOT = $previousRoot
        $env:COORDINATION_ROOM_LOG = $previousLog
    }

    if (-not $roomProc) {
        Write-Error '[FLOSS MCP] Coordination room failed to launch.'
        exit 1
    }
    # A clean immediate exit is how the singleton reports an existing holder.
    Start-Sleep -Milliseconds 1500
    $roomProc.Refresh()
    if ($roomProc.HasExited -and $roomProc.ExitCode -ne 0) {
        Write-Error "[FLOSS MCP] Coordination room exited during startup (code $($roomProc.ExitCode))."
        exit 1
    }
}

if ($Only -notcontains 'omniroute') {
    Complete-StartupRequests
    return
}

function Resolve-OmniRouteServerPid {
    param([int]$RootPid)

    # The npm shim may spawn another shim before starting Node.
    $deadline = (Get-Date).AddSeconds(8)
    while ((Get-Date) -lt $deadline) {
        $frontier = @($RootPid)
        for ($depth = 0; $frontier.Count -gt 0 -and $depth -lt 8; $depth++) {
            $children = @(
                foreach ($parent in $frontier) {
                    Get-CimInstance Win32_Process -Filter "ParentProcessId=$parent" -ErrorAction SilentlyContinue
                }
            )
            $nodes = @($children | Where-Object { $_.Name -eq 'node.exe' })
            if ($nodes.Count -eq 1) { return [int]$nodes[0].ProcessId }
            if ($nodes.Count -gt 1) { return 0 }
            $frontier = @($children | ForEach-Object { [int]$_.ProcessId })
        }
        Start-Sleep -Milliseconds 250
    }
    return 0
}

# Start OmniRoute daemon (port 20128) — model routing + token compression
# Match on the COMMAND LINE, not $_.Path. For an npm-installed OmniRoute the
# process is plain node.exe, so .Path is the Node binary and never contains
# "omniroute". The old filter therefore found nothing every time, and this
# script started ANOTHER OmniRoute on every rerun despite the duplicate
# guard it advertises below. Same root cause as the stop script, opposite
# and equally wrong outcome.
# IDENTITY, NOT COMMAND-LINE MATCHING.
#
# Matching `omniroute` across every node.exe on the host let ANOTHER
# project's OmniRoute satisfy this duplicate guard, so the launcher skipped
# its own startup and then reported all daemons started -- on a different
# port, config and credentials.
#
# Scoping the match to this checkout does not work: `omniroute --no-open`
# produces a command line referencing the globally installed package and
# never the working directory, so a checkout filter matches nothing and
# classifies our own process as foreign. That was tried and it was wrong.
#
# So the PID and creation token are recorded at launch, exactly as
# claim_singleton does for the Python daemons. One mechanism, third caller.
$omniPid = Join-Path $flossAgent 'omniroute.pid'
$omniVerdict = 'UNKNOWN'
if ($py -and (Test-Path $omniPid)) {
    Push-Location $repoRoot
    $out = & $py -m packages.mcp_daemon --check-identity $omniPid 2>$null
    Pop-Location
    $tok = ($out | Select-Object -Last 1)
    if ($tok) { $tok = $tok.ToString().Trim() }
    if ($tok -eq 'OURS' -or $tok -eq 'FOREIGN') { $omniVerdict = $tok }
}
# UNKNOWN IS OCCUPIED, not free.
#
# The stop path and claim_singleton both treat an unverifiable holder as
# still holding; this branch treated it as absent and started a duplicate.
# The duplicate then loses the port bind, but --record-identity has ALREADY
# overwritten the record with its PID -- so when it exits, the original
# OmniRoute is live, untracked, and can no longer be stopped by the
# companion script. Same verdict, three callers, and this was the one that
# read it optimistically.
if ($omniVerdict -eq 'UNKNOWN' -and (Test-Path $omniPid)) {
    $launchIssues += "OmniRoute - existing PID record is unverifiable, not starting a duplicate"
} elseif ($omniVerdict -eq 'OURS') {
    Write-Host "[FLOSS MCP] OmniRoute already running (recorded PID $(Get-Content $omniPid -Raw))"
} else {
    $proc = $null
    try {
        $proc = Start-Process -WindowStyle Hidden -PassThru 'omniroute' '--no-open' -ErrorAction Stop
        if (-not $proc) { $launchIssues += "OmniRoute - launch returned no process" }
    } catch {
        $launchIssues += "OmniRoute - launch failed: $($_.Exception.Message)"
    }
    if ($proc) {
        $recordPid = $proc.Id
        if ($proc.ProcessName -ne 'node') {
            $serverPid = Resolve-OmniRouteServerPid $proc.Id
            if ($serverPid -gt 0) {
                $recordPid = $serverPid
            } else {
                $launchIssues += "OmniRoute - could not identify the OmniRoute Node process under launcher PID $($proc.Id); retaining the launcher for duplicate detection"
            }
        }
        Push-Location $repoRoot
        try {
            $recordOutput = & $py -m packages.mcp_daemon --record-identity $omniPid $recordPid
            $recordExit = $LASTEXITCODE
        } catch {
            $recordExit = 1
        } finally {
            Pop-Location
        }
        $recordToken = $recordOutput | Select-Object -Last 1
        if ($recordExit -eq 0 -and $recordToken -eq 'RECORDED') {
            Write-Host "[FLOSS MCP] OmniRoute launch recorded (PID $recordPid)"
        } else {
            $launchIssues += "OmniRoute PID ${recordPid} - identity recording failed"
        }
    }
}

Complete-StartupRequests
