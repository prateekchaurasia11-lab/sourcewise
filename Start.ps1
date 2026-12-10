$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$bundledPython = Get-AppxPackage '*CodexPrimaryRuntime*' -ErrorAction SilentlyContinue |
    Sort-Object { [version]$_.Version } -Descending |
    ForEach-Object { Join-Path $_.InstallLocation 'dependencies/python/python.exe' } |
    Where-Object { Test-Path -LiteralPath $_ } |
    Select-Object -First 1
if ($bundledPython) {
    & $bundledPython app.py
} else {
    python app.py
}
