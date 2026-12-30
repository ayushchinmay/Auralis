# Run from the extracted Open Computer Use bundle. No execution policy changes.
[CmdletBinding()]
param([switch] $NoLaunch)

$ErrorActionPreference = 'Stop'
$version = '0.231.0'
$root = Join-Path $env:LOCALAPPDATA 'Open Computer Use'
$legacy = Join-Path $env:LOCALAPPDATA 'SkyFall'
if (-not (Test-Path -LiteralPath $root) -and (Test-Path -LiteralPath (Join-Path $legacy '.owner'))) {
    $root = $legacy
}
$app = Join-Path $root 'app'
$bundle = Join-Path $PSScriptRoot "Open-Computer-Use-$version-Windows-x64-Setup.exe"
$script = Join-Path $PSScriptRoot "Open-Computer-Use-$version-Setup.pyw"
$checksums = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'SHA256SUMS.txt')
foreach ($file in @($bundle, $script)) {
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try {
        $bytes = $algorithm.ComputeHash([IO.File]::ReadAllBytes($file))
        $hash = [BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant()
    } finally { $algorithm.Dispose() }
    if ($checksums -cnotcontains ($hash + '  ' + [IO.Path]::GetFileName($file))) {
        throw 'Setup checksum mismatch. Download the complete verified package again.'
    }
}

function Find-CompatiblePython {
    $probe = 'import sys, tkinter as t; assert sys.version_info >= (3,11) and sys.maxsize > 2**32; w=t.Tk(); w.withdraw(); w.destroy(); print(sys.executable)'
    foreach ($name in @('python.exe', 'python3.exe', 'py.exe')) {
        $candidates = Get-Command $name -CommandType Application -All -ErrorAction SilentlyContinue
        foreach ($item in $candidates) {
            if ($item.Source -like '*\WindowsApps\*' -or $item.Source -like "$PSScriptRoot\*") { continue }
            $options = @('-I', '-B', '-S', '-c', $probe)
            if ($name -eq 'py.exe') { $options = @('-3') + $options }
            try {
                $result = & $item.Source @options 2>$null
                if ($LASTEXITCODE -eq 0 -and $result -is [string] -and
                    [IO.Path]::IsPathRooted($result) -and (Test-Path -LiteralPath $result -PathType Leaf)) {
                    return $result
                }
            } catch { continue }
        }
    }
}

$python = $null
if (-not (Test-Path -LiteralPath (Join-Path $app 'runtime'))) {
    $python = Find-CompatiblePython
}
$action = 'install'
if (Test-Path -LiteralPath $app) {
    $record = Get-Content -LiteralPath (Join-Path $app 'release.json') -Raw | ConvertFrom-Json
    if ([version]$record.version -gt [version]$version) { throw 'A newer Open Computer Use is installed.' }
    $action = if ($record.version -eq $version) { 'status' } else { 'update' }
}
if ($python) {
    Write-Host 'Using existing 64-bit Python with Tk.'
    & $python -I -B -S $script $action
    if ($LASTEXITCODE -ne 0) { throw 'Setup stopped. Close Open Computer Use and verify the current installation.' }
} else {
    if (-not [Environment]::Is64BitOperatingSystem) { throw 'The bundled runtime requires Windows x64.' }
    if ($action -eq 'status' -and -not (Test-Path -LiteralPath (Join-Path $app 'runtime'))) {
        throw 'Python was removed. Use Setup to uninstall and reinstall this version with private Python.'
    }
    Write-Host 'Using private Python and Tk inside Open Computer Use. System Python is unchanged.'
    $job = Start-Process -FilePath $bundle -ArgumentList $action -Wait -PassThru -WindowStyle Hidden
    if ($job.ExitCode -ne 0) { throw 'Setup stopped. Close Open Computer Use and verify the current installation.' }
}
Write-Host "Open Computer Use $version is ready in $app"
if (-not $NoLaunch) {
    if ($python) {
        $windowed = Join-Path (Split-Path -Parent $python) 'pythonw.exe'
        if (-not (Test-Path -LiteralPath $windowed -PathType Leaf)) { $windowed = $python }
        Start-Process -FilePath $windowed -ArgumentList ('-I -B -S "' + (Join-Path $app 'Open Computer Use.pyw') + '"') -WorkingDirectory $app
    } else {
        Start-Process -FilePath (Join-Path $app 'Open Computer Use.exe') -WorkingDirectory $app
    }
}
