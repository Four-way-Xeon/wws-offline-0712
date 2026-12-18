param([Parameter(Mandatory=$true)][string]$ClientRoot,[int]$StopServerPid=0)
$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$client = [IO.Path]::GetFullPath($ClientRoot)
if ($client -ne (Join-Path $root 'client')) { throw 'Unexpected client path' }
$exe = Join-Path $client 'bin\1219756\WorldOfWarships.exe'
$session = Join-Path (Join-Path $root 'network-sessions') ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $session -Force | Out-Null
$game = $null
$watcherStarted = $false
try {
    $guardFile = Join-Path $PSScriptRoot 'NetworkGuard.exe'
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        $guard = Start-Process -FilePath $guardFile -ArgumentList ('"'+$session+'"') -WindowStyle Hidden -PassThru
    } else {
        $guard = Start-Process -FilePath $guardFile -ArgumentList ('"'+$session+'"') -Verb RunAs -WindowStyle Hidden -PassThru
    }
    $readyPath = Join-Path $session 'ready.json'
    $errorPath = Join-Path $session 'error.json'
    $deadline = [datetime]::UtcNow.AddSeconds(25)
    while (-not (Test-Path -LiteralPath $readyPath)) {
        if (Test-Path -LiteralPath $errorPath) { throw (Get-Content -LiteralPath $errorPath -Raw) }
        if ($guard.HasExited) { throw 'Network guard exited before verification.' }
        if ([datetime]::UtcNow -gt $deadline) { throw 'Timed out while verifying independent network isolation.' }
        Start-Sleep -Milliseconds 200
    }
    $ready = Get-Content -LiteralPath $readyPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $probe = $ready.probe | ConvertFrom-Json
    if ($ready.state -ne 'verified' -or $ready.guardPid -ne $guard.Id -or $probe.loopbackCode -ne 0 -or $probe.externalIPv4Code -ne 10013 -or $guard.HasExited) { throw 'Network isolation was not verified.' }
    $start = New-Object Diagnostics.ProcessStartInfo
    $start.FileName = $exe
    $start.WorkingDirectory = Split-Path -Parent $exe
    $start.Arguments = '--apptype high'
    $start.UseShellExecute = $false
    $start.EnvironmentVariables['SteamAppId'] = '552990'
    $start.EnvironmentVariables['SteamGameId'] = '552990'
    $game = [Diagnostics.Process]::Start($start)
    $game.Id | Set-Content -LiteralPath (Join-Path $session 'game.pid') -Encoding ascii
    $game.Id | Set-Content -LiteralPath (Join-Path $root 'client.pid') -Encoding ascii
    $launch = [ordered]@{ stopServerPid=$StopServerPid; gamePid=$game.Id; guardPid=$guard.Id; gameStartUtc=$game.StartTime.ToUniversalTime().ToString('o'); sessionDirectory=$session; state='network-isolated-scene' }
    $launch | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $session 'launch.json') -Encoding utf8
    $launch | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $root 'active-network-session.json') -Encoding utf8
    $shell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $watchFile = Join-Path $PSScriptRoot 'Watch-NetworkGuard.ps1'
    $watcher = Start-Process -FilePath $shell -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -File "'+$watchFile+'" -SessionDirectory "'+$session+'"') -WindowStyle Hidden -PassThru
    $watcher.Id | Set-Content -LiteralPath (Join-Path $session 'watcher.pid') -Encoding ascii
    $watchDeadline = [datetime]::UtcNow.AddSeconds(10)
    while (-not (Test-Path -LiteralPath (Join-Path $session 'watcher-ready.json'))) {
        if ($watcher.HasExited -or [datetime]::UtcNow -gt $watchDeadline) { throw 'Network guard watchdog did not become ready.' }
        Start-Sleep -Milliseconds 100
    }
    $watcherStarted = $true
    Write-Output ('Started isolated client PID '+$game.Id+'; guard '+$guard.Id)
} catch {
    if ($game -and -not $watcherStarted -and -not $game.HasExited) { Stop-Process -Id $game.Id -ErrorAction SilentlyContinue }
    'stop' | Set-Content -LiteralPath (Join-Path $session 'stop.flag') -Encoding ascii
    throw
}


