$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
Get-Command java -ErrorAction Stop | Out-Null
$python = "$PSScriptRoot\backend\.venv\Scripts\python.exe"
if (!(Test-Path $python)) {
    py -3.12 -m venv backend\.venv
    if ($LASTEXITCODE) {throw 'Install Python 3.12 and the Windows Python launcher.'}
}
& $python -m pip install -r backend\requirements.txt
if ($LASTEXITCODE) {throw 'Dependency setup failed.'}
if (!(Test-Path backend\.env)) {
    & $python -c "from pathlib import Path; import secrets; Path('backend/.env').open('x').write(Path('backend/.env.example').read_text().replace('SECRET_KEY=', 'SECRET_KEY='+secrets.token_hex(48)))"
    if ($LASTEXITCODE) {throw 'Environment creation failed.'}
}
Write-Host 'Run .\start_project.ps1 -Seed'
