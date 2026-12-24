$ErrorActionPreference = 'Stop'
foreach ($name in 'web','db') {
    $file = Join-Path $PSScriptRoot "$name.pid"
    if (Test-Path -LiteralPath $file) {
        $record = Get-Content -Raw -LiteralPath $file | ConvertFrom-Json
        $process = Get-Process -Id $record.id -ErrorAction SilentlyContinue
        if ($process -and $process.Path -eq $record.path -and $process.StartTime.ToUniversalTime().Ticks -eq $record.start) {
            if ($name -eq 'web') {
                $children = Get-CimInstance Win32_Process -Filter "ParentProcessId=$($process.Id) AND Name='python.exe'"
                foreach ($child in $children) {
                    if ($child.CommandLine -match '\bapp\.py\b' -and $child.CreationDate -ge $process.StartTime) {
                        Stop-Process -Id $child.ProcessId
                    }
                }
            }
            if (!$process.HasExited) { Stop-Process -InputObject $process }
        }
        Remove-Item -LiteralPath $file
    }
}
