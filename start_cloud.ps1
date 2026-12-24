param([switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot 'backend\.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) {throw 'Run setup_project.ps1 first.'}
$arguments = @('-B', (Join-Path $PSScriptRoot 'backend\run_cloud.py'))
if ($CheckOnly) { $arguments += '--check' }
& $python @arguments
if ($LASTEXITCODE) {throw 'FoodExpress cloud process failed. Check the message above.'}
