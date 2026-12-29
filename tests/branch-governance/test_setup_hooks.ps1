# Test the actual Windows PowerShell installer without contacting a remote.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$setup = Join-Path $root 'scripts\setup-hooks.ps1'
$work = Join-Path ([System.IO.Path]::GetTempPath()) ("goatech hook test " + [guid]::NewGuid().ToString())
function Check([bool]$condition, [string]$message) {
    if (-not $condition) { throw $message }
}
try {
    New-Item -ItemType Directory -Path $work | Out-Null
    git init -q $work
    Check ($LASTEXITCODE -eq 0) 'git init failed'
    $husky = Join-Path $work '.husky'
    New-Item -ItemType Directory -Force -Path (Join-Path $husky '_') | Out-Null
    $shim = Join-Path $husky '_\pre-push'
    Set-Content -LiteralPath $shim -Value 'unchanged'
    git -C $work config --local core.hooksPath '.husky/_'
    powershell -NoProfile -ExecutionPolicy Bypass -File $setup -TargetRepo $work
    Check ($LASTEXITCODE -eq 2) 'missing dispatcher must report incomplete'
    Check ((Get-Content -LiteralPath $shim -Raw).Trim() -eq 'unchanged') 'Husky shim overwritten'
    Copy-Item -LiteralPath (Join-Path $root 'hooks\husky-pre-push') -Destination (Join-Path $husky 'pre-push')
    powershell -NoProfile -ExecutionPolicy Bypass -File $setup -TargetRepo $work
    Check ($LASTEXITCODE -eq 0) 'Husky installer failed'
    powershell -NoProfile -ExecutionPolicy Bypass -File $setup -TargetRepo $work
    Check ($LASTEXITCODE -eq 0) 'Husky repeat install failed'
    $managed = Join-Path $work '.git\goatech-governance'
    Check ((Get-FileHash (Join-Path $managed 'pre-push')).Hash -eq (Get-FileHash (Join-Path $root 'hooks\pre-push')).Hash) 'managed hook differs'
    Check ((Get-FileHash (Join-Path $managed 'branch-governance-policy.txt')).Hash -eq (Get-FileHash (Join-Path $root 'hooks\branch-governance-policy.txt')).Hash) 'managed policy differs'
    Check ((Get-Content -LiteralPath $shim -Raw).Trim() -eq 'unchanged') 'Husky shim overwritten on reinstall'
    git -C $work config --local core.hooksPath 'other-hooks'
    powershell -NoProfile -ExecutionPolicy Bypass -File $setup -TargetRepo $work
    Check ($LASTEXITCODE -eq 2) 'unknown hooksPath must be untouched'
    Check ((git -C $work config --get core.hooksPath) -eq 'other-hooks') 'unknown hooksPath overwritten'
    git -C $work config --local --unset core.hooksPath
    powershell -NoProfile -ExecutionPolicy Bypass -File $setup -TargetRepo $work
    Check ($LASTEXITCODE -eq 0) 'normal installer failed'
    Check (Test-Path (Join-Path $work '.git\hooks\pre-push')) 'normal hook missing'
    Write-Host 'PASS Windows PowerShell installer'
}
finally {
    if (Test-Path -LiteralPath $work) { Remove-Item -LiteralPath $work -Recurse -Force }
}
