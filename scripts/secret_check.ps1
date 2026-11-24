# 推送前扫描：防止把 key 提交进 public 仓库
#   .\scripts\secret_check.ps1

$ErrorCount = 0
$patterns = @(
    @{ Name = "OpenAI/DeepSeek key"; Regex = "sk-[A-Za-z0-9_\-]{16,}" },
    @{ Name = "GitHub token"; Regex = "gh[pousr]_[A-Za-z0-9]{20,}" },
    @{ Name = "AWS key"; Regex = "AKIA[0-9A-Z]{16}" },
    @{ Name = "private key block"; Regex = "BEGIN (RSA |OPENSSH |EC )?PRIVATE KEY" }
)

$files = git ls-files
foreach ($f in $files) {
    if (-not (Test-Path $f)) { continue }
    $content = Get-Content $f -Raw -ErrorAction SilentlyContinue
    if ($null -eq $content) { continue }
    foreach ($p in $patterns) {
        if ($content -match $p.Regex) {
            Write-Host "命中 [$($p.Name)] → $f" -ForegroundColor Red
            $ErrorCount++
        }
    }
}

if (Test-Path ".env") {
    $tracked = git ls-files --error-unmatch .env 2>$null
    if ($LASTEXITCODE -eq 0) {
        Write-Host ".env 竟然被追踪了！执行：git rm --cached .env" -ForegroundColor Red
        $ErrorCount++
    } else {
        Write-Host ".env 存在但未被追踪（正确）" -ForegroundColor DarkGray
    }
}

if ($ErrorCount -gt 0) {
    Write-Host "发现 $ErrorCount 处风险，先处理再推送" -ForegroundColor Red
    exit 1
}
Write-Host "未发现密钥泄露风险" -ForegroundColor Green
