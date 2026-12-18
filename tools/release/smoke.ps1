param([Parameter(Mandatory=$true)][string]$Lab)
$ErrorActionPreference='Stop'
$Lab=(Resolve-Path -LiteralPath $Lab).Path
if (!(Test-Path -LiteralPath (Join-Path $Lab '.run-install-tests') -PathType Leaf)) {throw 'Not a private test location'}
$install=Join-Path $Lab 'WWS-Offline-0712'
$server=Join-Path $install 'server'
$state=Join-Path $server 'state'
$log=Join-Path $state 'port-worker.err'
$exe=Join-Path $server 'target\debug\wws-local-server.exe'
$python=Join-Path $install 'tools\python2-2.7.18\tools\python.exe'
$layout=Join-Path $install 'tools\local_login_layout.py'
$mod=Join-Path $server 'client\bin\1219756\res_mods\0.7.12.0'
if (!(Test-Path -LiteralPath "$install\.offline-0712")) {throw 'Not a test installation'}
# Older, independent game branches may have a different server with this same
# executable name. Never stop them. Reject an active client or 0712 server.
$busy=Get-Process -Name WorldOfWarships,wws-local-server -ErrorAction SilentlyContinue | Where-Object {
    $_.ProcessName -eq 'WorldOfWarships' -or !$_.Path -or $_.Path -eq $exe -or
        (Test-Path -LiteralPath (Join-Path (Split-Path -Parent $_.Path) '..\..\client\bin\1219756\WorldOfWarships.exe'))
}
if ($busy) {throw 'A local game or another 0712 server is running'}
if (@([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() |
    Where-Object { $_.Port -in 20712,20713,20714 }).Count) {throw 'A required 0712 port is in use'}
$shortcut=Get-ChildItem -LiteralPath "$Lab\Desktop" -Filter '*.lnk' | Where-Object { $_.Length -gt 256 } | Select-Object -First 1
$ws=New-Object -ComObject WScript.Shell
$link=$ws.CreateShortcut($shortcut.FullName)
if($link.WorkingDirectory -ne $install -or $link.Arguments -ne ('"'+(Join-Path $install 'Start-0712.vbs')+'"') -or !(Test-Path -LiteralPath $link.TargetPath)) {throw 'Bad launch shortcut'}
if(!(Test-Path -LiteralPath (($link.IconLocation -split ',0$')[0]))) {throw 'Bad icon path'}
Write-Output 'PASS shortcut target, icon and working directory'
foreach($register in $true,$false,$true) {
    $options=@()
    if($register){$options+='--register'}
    & $python -B -E -s $layout @options
    if($LASTEXITCODE -ne 0){throw 'Login layout setup failed'}
    $mode=[xml](Get-Content -LiteralPath "$mod\offline-login-mode.xml" -Raw)
    if($mode.offline_login.register -ne $register.ToString() -or $mode.offline_login.qa -ne 'false'){throw 'Incorrect login profile'}
    $screen=Get-Content -LiteralPath "$mod\gui\unbound\login.xml" -Raw -Encoding UTF8
    if ($register -ne $screen.Contains('<text value="IDS_EMAIL_REGISTRATION"/>')) { throw 'Wrong label in registration mode' }
    if($screen.Length -lt 1000){throw 'Empty login screen'}
}
Write-Output 'PASS first registration and returning login modes'
$common=Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
try {
    foreach($tryNo in 1,2) {
        & $common -NoProfile -NonInteractive -ExecutionPolicy Bypass -File (Join-Path $install 'Start-0712.ps1') -ServerOnly
        if($LASTEXITCODE -ne 0){throw 'Cannot run the packaged service'}
        $ready=Get-Content -LiteralPath "$state\ready.json" -Raw -Encoding UTF8 |ConvertFrom-Json
        if(!$ready.nativeIpcDirectory.Contains($install) -or !(Test-Path -LiteralPath $ready.nativeIpcDirectory -PathType Container)){throw 'The UTF-8 native IPC directory did not survive startup'}
        $worker=Get-Content -LiteralPath "$state\worker-ready.json" -Raw -Encoding UTF8|ConvertFrom-Json
        $backend=Get-Process -Id $ready.pid
        $process=Get-Process -Id $worker.pid
        if($backend.Path -ne $exe -or $process.Path -ne $python -or $ready.bind -ne '127.0.0.1:20712' -or $ready.baseTransportBind -ne '127.0.0.1:20713' -or $ready.testProfile){throw 'Unexpected service process, address or test state'}
        if(!(Test-Path -LiteralPath "$state\local-login-public.pem") -or (Test-Path -LiteralPath "$state\local-login.json")) {throw 'Expected fresh runtime credentials with no existing login'}
        Copy-Item -LiteralPath "$state\local-login-public.pem" -Destination "$mod\loginapp.pubkey" -Force
        if(!(Test-Path -LiteralPath "$server\saves\qa-0712.sqlite3")){throw 'Fresh save was not created'}
        $http=New-Object Net.WebClient
        $http.Proxy=$null
        $http.Encoding=[Text.Encoding]::UTF8
        $base='http://127.0.0.1:20714/'
        try {
            foreach($page in 'settings','tech-tree','port.js','port.css','guide','inventory','profile','armory','shop','roster','results') {
                $body=$http.DownloadString($base+$page)
                if($body.Length -lt 350){throw ('Incomplete local page '+$page)}
                if($page -eq 'settings' -and !($body.Contains('玩家资料') -and $body.Contains('XI 级超级战舰'))){throw 'No settings'}
                if($page -eq 'tech-tree') {
                    $table=[regex]::Match($body,'(?s)<table class="superShips">.*?</table>').Value
                    $names=[regex]::Matches($table,'<img src="(/art/s\d+\.png)"')
                    if($names.Count -ne 23 -or !$table.Contains('孔代') -or !$body.Contains('8 个升级槽')){throw 'Incorrect ship count'}
                    foreach($match in $names) {
                        $imageBytes=$http.DownloadData($base.TrimEnd('/')+$match.Groups[1].Value)
                        if($imageBytes.Length -lt 500 -or [BitConverter]::ToString($imageBytes,0,8) -ne '89-50-4E-47-0D-0A-1A-0A'){throw 'Bad ship preview'}
                    }
                }
            }
        } finally {$http.Dispose()}
        if((Get-Item -LiteralPath $log).Length -or (Get-Item -LiteralPath "$state\server.err").Length){throw 'Service logged errors'}
        Write-Output "PASS smoke $tryNo, 11 local pages and 23 images"
        Set-Content -LiteralPath "$state\stop.flag" -Value 'release-testing' -Encoding ascii
        if(!$backend.WaitForExit(10000) -or !$process.WaitForExit(10000)){throw 'Stop timeout'}
        if($backend.ExitCode -is [int] -and $backend.ExitCode -ne 0){throw 'Abnormal service exit'}
    }
} finally {
    $active=Get-Process -Name wws-local-server -ErrorAction SilentlyContinue|Where-Object {$_.Path -eq $exe}
    if($active){ Set-Content -LiteralPath "$state\stop.flag" -Value 'test-shutdown' -Encoding ascii; $null=$active.WaitForExit(10000)}
}
Write-Output 'PASS service restart and clean stop'
