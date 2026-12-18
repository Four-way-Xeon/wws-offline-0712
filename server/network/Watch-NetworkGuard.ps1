param([Parameter(Mandatory=$true)][string]$SessionDirectory)
$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$session = [IO.Path]::GetFullPath($SessionDirectory)
if (-not $session.StartsWith((Join-Path $root 'network-sessions')+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'Invalid network session path' }
$state = Get-Content -LiteralPath (Join-Path $session 'launch.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$exe = Join-Path $root 'client\bin\1219756\WorldOfWarships.exe'
$game = Get-Process -Id $state.gamePid -ErrorAction Stop
if ($game.Path -ne $exe -or [Math]::Abs(($game.StartTime.ToUniversalTime()-[datetimeoffset]::Parse($state.gameStartUtc).UtcDateTime).TotalSeconds) -gt 1) { throw 'Game identity mismatch' }
try {
    [ordered]@{ watcherPid=$PID; gamePid=$game.Id; guardPid=$state.guardPid; state='watching' } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $session 'watcher-ready.json') -Encoding utf8
    while (-not $game.HasExited) {
        $guard = Get-Process -Id $state.guardPid -ErrorAction SilentlyContinue
        if (-not $guard -or $guard.HasExited -or (Test-Path -LiteralPath (Join-Path $session 'closed.txt'))) {
            if (-not $game.HasExited) {
                Stop-Process -Id $game.Id -ErrorAction Stop
                'Network guard ended; independent game stopped to prevent unprotected operation.' | Set-Content -LiteralPath (Join-Path $session 'watchdog-stop.txt') -Encoding utf8
            }
            break
        }
        Start-Sleep -Milliseconds 500
        $game.Refresh()
    }
} catch {
    $_.Exception.ToString() | Set-Content -LiteralPath (Join-Path $session 'watcher-error.txt') -Encoding utf8
    if (-not $game.HasExited -and $game.Path -eq $exe) { Stop-Process -Id $game.Id -ErrorAction SilentlyContinue }
    throw
} finally {
    $game.Dispose()
    if ($state.stopServerPid -gt 0) {
        $backend=Get-Process -Id $state.stopServerPid -ErrorAction SilentlyContinue
        if ($backend -and $backend.Path -eq (Join-Path $root 'target\debug\wws-local-server.exe') -and
            $backend.StartTime.ToUniversalTime() -le [datetimeoffset]::Parse($state.gameStartUtc).UtcDateTime) {
            Set-Content -LiteralPath (Join-Path $root 'state\stop.flag') -Value 'client-closed' -Encoding ascii
        }
    }
}

