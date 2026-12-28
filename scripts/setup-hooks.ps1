<#
GOATech-JP ブランチ管理ルール: pre-push フックの導入スクリプト（Windows / PowerShell 5.1 以上）

使い方（対象リポジトリのディレクトリで実行、または -TargetRepo で指定）:
  powershell -ExecutionPolicy Bypass -File <.github リポジトリのパス>\scripts\setup-hooks.ps1 [-TargetRepo <パス>]

動作:
  - 再実行可能。導入済みなら何も変更しない。
  - 既存の pre-push は削除・上書きしない。ルール管理下のフックでない場合は
    pre-push.local に退避し、本フックのチェック通過後に連携実行されるようにする。
  - core.hooksPath が設定されているリポジトリ（Husky 等）では自動導入せず、手順を表示して終了する。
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
    if ($LASTEXITCODE -eq 0 -and $hooksPathCfg) {
        Write-Host "[中止] core.hooksPath が設定されています: $hooksPathCfg" -ForegroundColor Yellow
        Write-Host "  Husky 等のフック管理ツールを使用している可能性があるため、自動導入は行いません。"
        Write-Host "  そのツールの pre-push から、標準入力をそのまま渡して次を呼び出してください:"
        Write-Host "    sh `"$src`" `"`$@`""
        exit 2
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
