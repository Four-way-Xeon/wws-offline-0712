param([switch]$ServerOnly,[switch]$ArenaTest,[switch]$Fleet,[switch]$SetLocalLogin,
    [ValidateSet('Auto','Standard','Domination','ArmsRace')][string]$RandomBattle,
      [ValidatePattern('^[A-Za-z0-9_]+$')][string]$BattleMap)
$ErrorActionPreference='Stop'
$root=Join-Path $PSScriptRoot 'server'
$state=Join-Path $root 'state'
$game=Join-Path $root 'client\bin\1219756\WorldOfWarships.exe'
$exe=Join-Path $root 'target\debug\wws-local-server.exe'
$readyPath=Join-Path $state 'ready.json'
$env:WWS0712_UI_TEST=if ($ArenaTest) {'1'} else {'0'}
$env:WWS0712_FLEET=if ($Fleet) {'1'} else {'0'}
if ($Fleet -and $RandomBattle) { throw 'Choose either Fleet or RandomBattle.' }
if ($BattleMap -and (!$RandomBattle -or $RandomBattle -eq 'Auto')) { throw 'BattleMap requires an explicit RandomBattle scenario.' }
$env:WWS0712_RANDOM_BATTLE=if ($RandomBattle) {$RandomBattle} elseif (!$ArenaTest -or $Fleet) {'Auto'} else {''}
$env:WWS0712_BATTLE_MAP=$BattleMap
if (Get-Process -Name WorldOfWarships -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $game }) { throw '1219756 is already running' }
if (((Get-Item -LiteralPath $game).VersionInfo.ProductVersion -replace '[, ]+', '.') -ne '0.7.12.1219756') {throw 'Expected client 1219756'}
[xml]$config=Get-Content -LiteralPath (Join-Path $root 'client\bin\1219756\res_mods\0.7.12.0\scripts_config.xml') -Raw -Encoding UTF8
$masters=$config.SelectNodes('//master')
if ($masters.Count -ne 1 -or $masters[0].addr -ne '127.0.0.1:20712') {throw 'Expected loopback client'}
$runtime=Join-Path $PSScriptRoot 'tools\python2-2.7.18\tools\python.exe'
$loginSetup=Join-Path $PSScriptRoot 'tools\local_login.py'
if ($SetLocalLogin) {
    $loginOptions=@()
    if ($ArenaTest) { $loginOptions+='--test-profile' }
    & $runtime -B -E -s $loginSetup @loginOptions
    if ($LASTEXITCODE -ne 0) { throw 'Local login setup did not complete.' }
    return
}
$verifierName=if ($ArenaTest) {'local-login-test.json'} else {'local-login.json'}
$registerLocal=!(Test-Path -LiteralPath (Join-Path $state $verifierName) -PathType Leaf)
# Install the selection fix once, only after the previous client has exited.
$controls=Get-Content -LiteralPath (Join-Path $state 'native-rts-controls-installed.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($controls.modules -notcontains 'scripts/md4b64024/Features.pyc') {
    & $runtime -B -E -s (Join-Path $PSScriptRoot 'tools\native_rts_controls.py') refresh
    if ($LASTEXITCODE -ne 0) {throw 'Could not refresh native RTS controls.'}
}
& $runtime -B -E -s (Join-Path $root 'native_bootstrap.py')
if ($LASTEXITCODE -ne 0) {throw 'Could not prepare the local profile.'}
$backend=Get-Process -Name wws-local-server -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $exe }
if ($backend -and (Test-Path (Join-Path $state 'stop.flag'))) {
    if (!$backend.WaitForExit(5000)) {throw 'Previous backend is still closing.'}
    $backend=$null
}
$startedHere=!$backend
if ($ArenaTest -and !$startedHere) {throw 'The test scene needs its own 1219756 backend.'}
if ($RandomBattle -and !$startedHere) {throw 'RandomBattle needs its own 1219756 backend.'}
if (!$backend) {
    $flag=Join-Path $state 'stop.flag'
    if (Test-Path -LiteralPath $flag) {Remove-Item -LiteralPath $flag}
    $arguments='"'+$root+'" --native-port-experiment --local-arena'
    if ($registerLocal -and !$ServerOnly) { $arguments+=' --initial-local-signup' }
    $backend=Start-Process -WindowStyle Hidden -FilePath $exe -ArgumentList $arguments -WorkingDirectory $root -PassThru -RedirectStandardError (Join-Path $state 'server.err') -RedirectStandardOutput (Join-Path $state 'server.out')
}
try {
    $deadline=[datetime]::UtcNow.AddSeconds(12)
    $status=$null
    do {
        if ($backend.HasExited) {throw (Get-Content -LiteralPath (Join-Path $state 'server.err') -Raw -Encoding UTF8)}
        Start-Sleep -Milliseconds 200
        # The backend writes UTF-8 without a BOM. Windows PowerShell 5.1
        # otherwise decodes the path using the local ANSI code page.
        if (Test-Path -LiteralPath $readyPath) {
            $status=Get-Content -LiteralPath $readyPath -Raw -Encoding UTF8 | ConvertFrom-Json
        }
        if ([datetime]::UtcNow -gt $deadline) {throw 'Server startup failed'}
    } while ($status.pid -ne $backend.Id)
    if ($status.bind -ne '127.0.0.1:20712' -or $status.baseTransportBind -ne '127.0.0.1:20713') {throw 'Unexpected server endpoint'}
    if (!$status.localArena -or [bool]$status.testProfile -ne [bool]$ArenaTest) {throw 'Unexpected arena mode or save profile'}
} catch {
    if ($startedHere -and !$backend.HasExited) {
        Set-Content -LiteralPath (Join-Path $state 'stop.flag') -Value 'startup-failed' -Encoding ascii
    }
    throw
}
Write-Output "1219756 local backend PID $($backend.Id)"
$workerStatus=Join-Path $state 'worker-ready.json'
$worker=$null
if (Test-Path -LiteralPath $workerStatus) {
    $prior=Get-Content -LiteralPath $workerStatus -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($prior.serverPid -eq $backend.Id -and $prior.startedUnix -eq $status.startedUnix) {
        $worker=Get-Process -Id $prior.pid -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $runtime }
    }
}
if (!$worker) {
    try {
        $worker=Start-Process -WindowStyle Hidden -FilePath $runtime -ArgumentList ('-B -E -s -u "'+(Join-Path $root 'port_worker.py')+'" '+$backend.Id) -WorkingDirectory $root -PassThru -RedirectStandardError (Join-Path $state 'port-worker.err') -RedirectStandardOutput (Join-Path $state 'port-worker.log')
        $deadline=[datetime]::UtcNow.AddSeconds(10)
        do {
            Start-Sleep -Milliseconds 100
            if ($worker.HasExited) { throw (Get-Content (Join-Path $state 'port-worker.err') -Raw) }
            if ([datetime]::UtcNow -gt $deadline) {throw 'Port worker startup timed out'}
            # The departing worker can remove its ready file between Test-Path
            # and Get-Content. Keep waiting for this worker's atomic replacement.
            if (Test-Path -LiteralPath $workerStatus) {
                try { $info=Get-Content -LiteralPath $workerStatus -Raw -Encoding UTF8 | ConvertFrom-Json }
                catch [System.Management.Automation.ItemNotFoundException] { $info=$null }
                catch [System.IO.IOException] { $info=$null }
            }
        } while ($info.pid -ne $worker.Id -or $info.serverPid -ne $backend.Id)
    } catch {
        if ($startedHere) { Set-Content -LiteralPath (Join-Path $state 'stop.flag') -Value 'worker-start-failed' }
        throw
    }
}
Write-Output "1219756 port worker PID $($worker.Id)"
if (!$ServerOnly) {
    try {
        $layoutOptions=@()
        if ($registerLocal) { $layoutOptions+='--register' }
        if ($ArenaTest) { $layoutOptions+='--test-profile' }
        & $runtime -B -E -s (Join-Path $PSScriptRoot 'tools\local_login_layout.py') @layoutOptions
        if ($LASTEXITCODE -ne 0) {throw 'Could not prepare the local login screen.'}
        Copy-Item -LiteralPath (Join-Path $state 'local-login-public.pem') -Destination (Join-Path $root 'client\bin\1219756\res_mods\0.7.12.0\loginapp.pubkey') -Force
        & (Join-Path $root 'network\Start-GuardedGame.ps1') -ClientRoot (Join-Path $root 'client') -StopServerPid $(if ($startedHere) {$backend.Id} else {0})
    } catch {
        if ($startedHere -and !$backend.HasExited) {Set-Content (Join-Path $state 'stop.flag') 'launch-failed'}
        throw
    }
}
