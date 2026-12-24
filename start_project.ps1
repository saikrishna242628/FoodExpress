param([switch]$Seed)
$ErrorActionPreference = 'Stop'
$python = "$PSScriptRoot\backend\.venv\Scripts\python.exe"
$java = (Get-Command java -ErrorAction Stop).Source
if (!(Test-Path $python)) {throw 'Run setup_project.ps1 first.'}
function Test-FoodPort([int]$Port) {
    $socket = [Net.Sockets.TcpClient]::new()
    try { $socket.Connect('127.0.0.1',$Port); return $true } catch { return $false } finally { $socket.Dispose() }
}
function Save-FoodProcess($Process,$Name) {
    @{id=$Process.Id;start=$Process.StartTime.ToUniversalTime().Ticks;path=$Process.Path} | ConvertTo-Json | Set-Content "$PSScriptRoot\$Name.pid"
}
$base = 'http://127.0.0.1:5000'
function Test-FoodSite {
    try {
        $status = Invoke-RestMethod "$base/api/health" -TimeoutSec 6 -ErrorAction Stop
        if (!$status.success -or $status.application -ne 'FoodExpress' -or $status.environment -ne 'development') {return $false}
        $menu = Invoke-RestMethod "$base/api/foods?page=1" -TimeoutSec 15 -ErrorAction Stop
        return ($menu.success -eq $true -and $null -ne $menu.count)
    } catch {return $false}
}

function Stop-TrackedFoodWeb {
    $record = Get-Content -LiteralPath "$PSScriptRoot\web.pid" -Raw | ConvertFrom-Json
    $launcher = Get-Process -Id $record.id -ErrorAction Stop
    $owner = Get-NetTCPConnection -LocalPort 5000 -State Listen -LocalAddress '127.0.0.1' -ErrorAction Stop
    $worker = Get-CimInstance Win32_Process -Filter "ProcessId=$($owner.OwningProcess)"
    if ($launcher.Path -ne $python -or $record.path -ne $python -or
        $launcher.StartTime.ToUniversalTime().Ticks -ne $record.start -or
        $worker.Name -ne 'python.exe' -or $worker.ParentProcessId -ne $launcher.Id -or
        $worker.CommandLine -notmatch '\bapp\.py\b') {
        throw 'Port 5000 belongs to an unverified process. It was left running.'
    }
    Stop-Process -Id $worker.ProcessId -ErrorAction Stop
    if (!$launcher.WaitForExit(8000)) {throw 'Previous Flask launcher did not exit.'}
}

$running = Test-FoodPort 5000
if ($running -and !$Seed -and (Test-FoodSite)) {
    Write-Host "FoodExpress is already running. Open $base/"
    return
}
if ($running -and !(Test-Path -LiteralPath "$PSScriptRoot\web.pid")) {
    throw 'Port 5000 is occupied by an untracked process.'
}
$env:ENVIRONMENT='development'
$env:FLASK_DEBUG='false'
$env:USE_LOCAL_DYNAMODB='true'
$env:SNS_ENABLED='false'
$env:DYNAMODB_ENDPOINT_URL='http://127.0.0.1:8000'
Push-Location "$PSScriptRoot\backend"
try {
    & $python -c "import app, boto3"
    if ($LASTEXITCODE) {throw 'Check .env and run setup_project.ps1.'}
    if (!(Test-FoodPort 8000)) {
        $dbHome = $env:DYNAMODB_HOME
        if (!$dbHome) { $dbHome = Join-Path (Split-Path $PSScriptRoot) 'DynamoDBLocal' }
        if (!(Test-Path "$dbHome\DynamoDBLocal.jar")) {throw 'Set DYNAMODB_HOME to the extracted DynamoDB Local directory.'}
        $db = Start-Process -FilePath $java -ArgumentList '-Djava.library.path=./DynamoDBLocal_lib -jar DynamoDBLocal.jar -sharedDb -port 8000' -WorkingDirectory $dbHome -WindowStyle Hidden -PassThru
        Save-FoodProcess $db 'db'
        for ($i=0; $i -lt 60 -and !(Test-FoodPort 8000); $i++) {Start-Sleep -Milliseconds 500}
        if (!(Test-FoodPort 8000)) {throw 'DynamoDB Local failed to start.'}
    }
    if ($Seed) {
        & $python create_tables.py
    } else {
        & $python -c "from create_tables import verify_schema; verify_schema()"
    }
    if ($LASTEXITCODE) {throw 'Check the existing local DynamoDB tables on port 8000.'}
    if ($Seed) {
        & $python seed_foods.py
        if ($LASTEXITCODE) {throw 'Seeding failed.'}
    }
    if ($running) {
        if (Test-FoodSite) {
            Write-Host "FoodExpress is already running. Open $base/"
            return
        }
        Write-Host 'The menu request failed. Restarting the tracked Flask process.'
        Stop-TrackedFoodWeb
    }
    # Keep the hidden server independent of the console that started it.
    $web = Start-Process -FilePath $python -ArgumentList 'app.py' -WorkingDirectory "$PSScriptRoot\backend" -WindowStyle Hidden -PassThru -RedirectStandardError "$PSScriptRoot\backend\flask-error.log" -RedirectStandardOutput "$PSScriptRoot\backend\flask-output.log"
    Save-FoodProcess $web 'web'
    for ($i=0; $i -lt 60 -and !(Test-FoodPort 5000); $i++) {
        if ($web.HasExited) {break}
        Start-Sleep -Milliseconds 500
    }
    if (!(Test-FoodSite)) {throw 'Flask or menu startup failed. See backend\flask-error.log.'}
    Write-Host "Open $base/"
} finally {Pop-Location}
