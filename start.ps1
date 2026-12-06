# Keep the bridge running (Windows). Restarts it 30 s after it exits.
# Exits at once if another copy is already running.
# Run at logon with Task Scheduler, e.g.:
#   conhost.exe --headless pwsh.exe -NoProfile -ExecutionPolicy Bypass -File <this folder>\start.ps1
$dir = $PSScriptRoot
Set-Location $dir
New-Item -ItemType Directory -Force "$dir\logs" | Out-Null
$name = 'claude_slack_bridge_' + ([BitConverter]::ToString([Security.Cryptography.SHA1]::HashData([Text.Encoding]::UTF8.GetBytes($dir))) -replace '-', '').Substring(0, 12)
$mutex = [Threading.Mutex]::new($false, "Local\$name")
if (-not $mutex.WaitOne(0)) { exit 0 }
$uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
if (-not $uv) { Add-Content "$dir\logs\bridge.log" "$(Get-Date -Format s) uv not found on PATH"; exit 1 }
$env:PYTHONIOENCODING = 'utf-8'
while ($true) {
    & $uv run --quiet "$dir\bridge.py" *>> "$dir\logs\stdout.log"
    Add-Content "$dir\logs\bridge.log" "$(Get-Date -Format s) bridge exited (code $LASTEXITCODE), restarting in 30 s"
    Start-Sleep -Seconds 30
}
