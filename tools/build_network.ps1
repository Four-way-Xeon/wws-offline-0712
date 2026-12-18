$ErrorActionPreference = 'Stop'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$directory = Join-Path $PSScriptRoot '..\server\network'
foreach ($name in @('NetworkGuard', 'NetworkProbe')) {
    $source = Join-Path $directory "$name.cs"
    $target = Join-Path $directory "$name.exe"
    & $compiler /nologo /optimize+ /platform:x64 /reference:System.Web.Extensions.dll "/out:$target" $source
    if ($LASTEXITCODE -ne 0) { throw "Failed to build $name" }
}
