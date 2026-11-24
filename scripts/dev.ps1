# 一键开发环境：后端 (8000) + 前端 (5173) 各开一个窗口
#   .\scripts\dev.ps1
#   .\scripts\dev.ps1 -BuildFront   # 构建前端并由后端直接托管（单进程演示用）

param([switch]$BuildFront)

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = "conda run -n computer-graphics-big-project python"

if ($BuildFront) {
    Push-Location web
    if (-not (Test-Path node_modules)) { npm install }
    npm run build
    Pop-Location
}

Write-Host "后端：http://127.0.0.1:8000　（前端 dev：http://127.0.0.1:5173）" -ForegroundColor Cyan

Start-Process pwsh -ArgumentList "-NoExit", "-Command", "cd '$root'; $py -m structgen serve --reload"
if (-not $BuildFront) {
    Push-Location web
    if (-not (Test-Path node_modules)) { npm install }
    Pop-Location
    Start-Process pwsh -ArgumentList "-NoExit", "-Command", "cd '$root\web'; npm run dev"
}
