[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$builder = Join-Path $PSScriptRoot 'ec2\bundle.py'
$python = Join-Path $root 'backend\.venv\Scripts\python.exe'
if (Test-Path -LiteralPath $python -PathType Leaf) {
    & $python -I -B $builder --package
} elseif (Get-Command py.exe -ErrorAction SilentlyContinue) {
    & py.exe -3 -I -B $builder --package
} else {
    & python.exe -I -B $builder --package
}
if ($LASTEXITCODE -ne 0) { throw 'EC2 packaging or inspection failed.' }
$zip = Join-Path $root 'FoodExpress-EC2.zip'
Get-FileHash -LiteralPath $zip -Algorithm SHA256 | Format-List
