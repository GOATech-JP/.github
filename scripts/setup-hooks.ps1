<#
GOATech-JP ブランチ管理ルール: pre-push フックの導入スクリプト（Windows / PowerShell 5.1 以上）

使い方（対象リポジトリのディレクトリで実行、または -TargetRepo で指定）:
  powershell -ExecutionPolicy Bypass -File <.github リポジトリのパス>\scripts\setup-hooks.ps1 [-TargetRepo <パス>]

動作:
  - 再実行可能。導入済みなら何も変更しない。
  - 既存の pre-push は削除・上書きしない。ルール管理下のフックでない場合は
    pre-push.local に退避し、本フックのチェック通過後に連携実行されるようにする。
  - Husky v9 (.husky/_) では Git 共通ディレクトリに共通Hookを配置し、連携Hookを確認する。
  - その他の core.hooksPath は変更せず中止する。
  - グローバルな Git 設定は変更しない。
#>
param(
    [string]$TargetRepo = (Get-Location).Path
)

$ErrorActionPreference = 'Continue'
$marker = 'GOATECH_BRANCH_GOVERNANCE_HOOK'
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$src = Join-Path $scriptDir '..\hooks\pre-push'
$srcPolicy = Join-Path $scriptDir '..\hooks\branch-governance-policy.txt'

function Fail([string]$message) {
    Write-Host "[エラー] $message" -ForegroundColor Red
    exit 1
}

if (-not (Test-Path -LiteralPath $src)) { Fail "フック本体が見つかりません: $src" }
if (-not (Test-Path -LiteralPath $srcPolicy)) { Fail "共通ポリシーが見つかりません: $srcPolicy" }
if (-not (Test-Path -LiteralPath $TargetRepo -PathType Container)) { Fail "対象ディレクトリが存在しません: $TargetRepo" }

Push-Location -LiteralPath $TargetRepo
try {
    & git rev-parse --is-inside-work-tree | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "Gitリポジトリではありません: $((Get-Location).Path)" }

    $hooksPathCfg = & git config --get core.hooksPath
    $isHusky = $hooksPathCfg -in @('.husky/_', '.husky/_/')
    if ($LASTEXITCODE -eq 0 -and $hooksPathCfg -and -not $isHusky) {
        Write-Host "[中止] 未対応の core.hooksPath: $hooksPathCfg" -ForegroundColor Yellow
        Write-Host "  既存のHook管理ツールの設定を変更せず、管理者に確認してください。"
        exit 2
    }

    # Huskyの再インストールやworktreeの切替で消えない共通配置先。
    # 通常Hookを使う場合も配置し、後からHuskyが有効になった場合に備える。
    $commonGitDir = & git rev-parse --path-format=absolute --git-common-dir
    if ($LASTEXITCODE -ne 0 -or -not $commonGitDir) { Fail "Git共通ディレクトリを取得できません" }
    $managedDir = Join-Path $commonGitDir 'goatech-governance'
    $managedHook = Join-Path $managedDir 'pre-push'
    if ((Test-Path -LiteralPath $managedHook) -and -not (Select-String -LiteralPath $managedHook -SimpleMatch -Pattern $marker -Quiet)) {
        Fail "共通Hook配置先に管理対象外のファイルがあります: $managedHook"
    }
    New-Item -ItemType Directory -Force -Path $managedDir -ErrorAction Stop | Out-Null
    Copy-Item -LiteralPath $src -Destination $managedHook -Force -ErrorAction Stop
    Copy-Item -LiteralPath $srcPolicy -Destination (Join-Path $managedDir 'branch-governance-policy.txt') -Force -ErrorAction Stop

    if ($isHusky) {
        $huskyHook = Join-Path (Get-Location).Path '.husky\pre-push'
        if (-not (Test-Path -LiteralPath $huskyHook) -or -not (Select-String -LiteralPath $huskyHook -SimpleMatch -Pattern 'GOATECH_HUSKY_PRE_PUSH' -Quiet)) {
            Write-Host "[中止] 共通Hookは配置済みですが、現在のブランチにHusky連携Hookがありません: $huskyHook" -ForegroundColor Yellow
            Write-Host "  連携Hookを含む最新ブランチを取り込んでから再実行してください。既存のHuskyファイルは変更していません。"
            exit 2
        }
        Write-Host "Husky用の共通pre-push Hookを導入しました: $managedHook"
        exit 0
    }

    $hooksDir = (& git rev-parse --git-path hooks).Trim()
    New-Item -ItemType Directory -Force -Path $hooksDir | Out-Null
    $dst = Join-Path $hooksDir 'pre-push'
    $policyDst = Join-Path $hooksDir 'branch-governance-policy.txt'
    $localHook = Join-Path $hooksDir 'pre-push.local'

    if (Test-Path -LiteralPath $dst) {
        if ((Get-FileHash -LiteralPath $src -Algorithm SHA256).Hash -eq (Get-FileHash -LiteralPath $dst -Algorithm SHA256).Hash) {
            Copy-Item -LiteralPath $srcPolicy -Destination $policyDst -Force -ErrorAction Stop
            Write-Host "導入済みです（変更はありません）: $dst"
            exit 0
        }
        if (Select-String -LiteralPath $dst -SimpleMatch -Pattern $marker -Quiet) {
            Copy-Item -LiteralPath $src -Destination $dst -Force
            Copy-Item -LiteralPath $srcPolicy -Destination $policyDst -Force -ErrorAction Stop
            Write-Host "pre-push を最新版に更新しました: $dst"
            exit 0
        }
        if (Test-Path -LiteralPath $localHook) {
            Fail "既存の pre-push と pre-push.local が両方あるため自動導入を中止しました。手動で整理してから再実行してください。"
        }
        Move-Item -LiteralPath $dst -Destination $localHook
        Write-Host "既存の pre-push を退避しました: $localHook（本フックのチェック通過後に連携実行されます）"
    }

    Copy-Item -LiteralPath $src -Destination $dst -Force
    Copy-Item -LiteralPath $srcPolicy -Destination $policyDst -Force -ErrorAction Stop
    Write-Host "pre-push フックを導入しました: $dst"
    Write-Host "許可対象の統合ブランチへ直接Pushする場合は、対象リポジトリ内で git config --local branch-governance.github-login <GitHubユーザー名> を設定してください（ローカル申告であり本人確認ではありません）。"
    Write-Host "確認: 統合ブランチ（develop / change-requests / staging / main）への削除や禁止対象への直接Pushが拒否されることを確認してください。"
}
finally {
    Pop-Location
}
