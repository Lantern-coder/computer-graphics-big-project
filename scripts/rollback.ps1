# 查询 / 回退工具：四种语义各不相同，默认不重写 main 历史
#
#   .\scripts\rollback.ps1 -List                          # 查：标签 + 最近提交
#   .\scripts\rollback.ps1 -To d5-eval -Mode view         # 只读：切到某版本看看
#   .\scripts\rollback.ps1 -To <sha> -Mode revert         # 撤销：反向提交 → 开 PR 合回 main
#   .\scripts\rollback.ps1 -To <tag> -Mode reset          # 重置：仅限个人分支
#   .\scripts\rollback.ps1 -To <sha> -File src/structgen/schema.py   # 单文件恢复

param(
    [switch]$List,
    [string]$To = "",
    [ValidateSet("view", "revert", "reset")]
    [string]$Mode = "view",
    [string]$File = ""
)

$ErrorActionPreference = "Stop"

function Show-History {
    Write-Host "== 标签（可 checkout 的里程碑） ==" -ForegroundColor Cyan
    git tag --list --sort=-creatordate | ForEach-Object {
        $desc = git tag -n1 $_ | Out-String
        Write-Host ("  {0}" -f $desc.Trim())
    }
    Write-Host "`n== 最近 20 条提交 ==" -ForegroundColor Cyan
    git log --oneline --decorate -n 20
    Write-Host "`n提示：-Mode revert 是默认回退方式（历史不动，可再 review）" -ForegroundColor DarkGray
}

if ($List -or (-not $To -and -not $File)) {
    Show-History
    exit 0
}

if (-not (Test-Path ".git")) {
    Write-Error "当前目录不是 git 仓库"
}

if ($File) {
    Write-Host "把 $File 恢复到 $To" -ForegroundColor Yellow
    git checkout $To -- $File
    git status --short
    Write-Host "已恢复到工作区，确认后 commit 即可" -ForegroundColor Green
    exit 0
}

switch ($Mode) {
    "view" {
        Write-Host "只读切换到 $To（detached HEAD，改动不会落到任何分支）" -ForegroundColor Yellow
        git switch --detach $To
        git log --oneline -n 3
    }
    "revert" {
        $branch = "rollback/{0}" -f (Get-Date -Format "yyyyMMdd-HHmm")
        Write-Host "在 $branch 上反向提交 $To" -ForegroundColor Yellow
        git switch -c $branch
        git revert --no-commit $To
        git commit -m "revert: 回退到 $To 之前的改动"
        Write-Host "`n下一步（开 PR，不直接推 main）：" -ForegroundColor Cyan
        Write-Host "  git push -u origin $branch"
        Write-Host "  gh pr create --fill --base main"
    }
    "reset" {
        $current = git rev-parse --abbrev-ref HEAD
        if ($current -eq "main") {
            Write-Error "main 受保护：请用 -Mode revert，或先切到个人分支"
        }
        $answer = Read-Host "这会丢掉 $current 上 $To 之后的所有提交，输入 RESET 确认"
        if ($answer -ne "RESET") {
            Write-Host "已取消" -ForegroundColor DarkGray
            exit 0
        }
        git reset --hard $To
        Write-Host "已重置到 $To" -ForegroundColor Green
    }
}
