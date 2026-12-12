$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$dockerCommand = Get-Command docker -ErrorAction SilentlyContinue
$dockerPath = if ($dockerCommand) { $dockerCommand.Source } else { $null }
if (-not $dockerPath) {
    $candidates = @(
        "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\docker.exe",
        "$env:ProgramFiles\Docker\Docker\resources\bin\docker.exe"
    )
    $dockerPath = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
}
if (-not $dockerPath) { throw 'Docker CLI not found. Add your Docker resources/bin folder to PATH, then run docker compose up --build -d.' }
New-Item -ItemType Directory -Force 'ml-service/models/live_requests_v1','ml-service/results/live_requests_v1' | Out-Null
if (-not (Test-Path 'ml-service/models/live_requests_v1/metadata.json')) {
    Write-Host 'Live request models are not trained yet. Actual traffic will be visible; forecasts remain pending until measured-data training completes.'
}
& $dockerPath compose up --build -d
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose failed. Check that Docker Desktop is running and inspect the error above.' }
& $dockerPath compose ps
Write-Host 'Dashboard: http://localhost:5180 | Prometheus: http://localhost:9090'
