#!/bin/sh
# GOATech-JP ブランチ管理ルール: pre-push フックの導入スクリプト（macOS / Linux / Git Bash）
#
# 使い方:
#   sh <.github リポジトリのパス>/scripts/setup-hooks.sh [対象リポジトリのパス]
#
# 動作:
#   - 再実行可能。導入済みなら何も変更しない。
#   - 既存の pre-push は削除・上書きしない。ルール管理下のフックでない場合は
#     pre-push.local に退避し、本フックのチェック通過後に連携実行されるようにする。
#   - Husky v9 (.husky/_) では Git 共通ディレクトリに共通Hookを配置し、連携Hookを確認する。
#   - その他の core.hooksPath は変更せず中止する。
#   - グローバルな Git 設定は変更しない。

set -eu

MARKER="GOATECH_BRANCH_GOVERNANCE_HOOK"
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
SRC="$SCRIPT_DIR/../hooks/pre-push"
SRC_POLICY="$SCRIPT_DIR/../hooks/branch-governance-policy.txt"
TARGET=${1:-.}

die() {
    echo "[エラー] $1" >&2
    exit 1
}

[ -f "$SRC" ] || die "フック本体が見つかりません: $SRC"
[ -f "$SRC_POLICY" ] || die "共通ポリシーが見つかりません: $SRC_POLICY"
[ -d "$TARGET" ] || die "対象ディレクトリが存在しません: $TARGET"

cd "$TARGET"
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || die "Gitリポジトリではありません: $(pwd)"

HOOKS_PATH_CFG=$(git config --get core.hooksPath 2>/dev/null || true)
IS_HUSKY=false
case "$HOOKS_PATH_CFG" in
    .husky/_|.husky/_/) IS_HUSKY=true ;;
    "") ;;
    *) echo "[中止] 未対応の core.hooksPath: $HOOKS_PATH_CFG" >&2
       echo "  既存のHook管理ツールの設定を変更せず、管理者に確認してください。" >&2
       exit 2 ;;
esac

# Huskyの再インストール・worktree切替に依存しない共通配置先。
COMMON_GIT_DIR=$(git rev-parse --path-format=absolute --git-common-dir) || die "Git共通ディレクトリを取得できません"
MANAGED_DIR="$COMMON_GIT_DIR/goatech-governance"
MANAGED_HOOK="$MANAGED_DIR/pre-push"
if [ -e "$MANAGED_HOOK" ] && ! grep -q "$MARKER" "$MANAGED_HOOK"; then
    die "共通Hook配置先に管理対象外のファイルがあります: $MANAGED_HOOK"
fi
mkdir -p "$MANAGED_DIR"
cp "$SRC" "$MANAGED_HOOK"
cp "$SRC_POLICY" "$MANAGED_DIR/branch-governance-policy.txt"
chmod +x "$MANAGED_HOOK"

if [ "$IS_HUSKY" = true ]; then
    if [ ! -f .husky/pre-push ] || ! grep -q 'GOATECH_HUSKY_PRE_PUSH' .husky/pre-push; then
        echo "[中止] 共通Hookは配置済みですが、現在のブランチにHusky連携Hookがありません。" >&2
        echo "  連携Hookを含む最新ブランチを取り込んでから再実行してください。既存のHuskyファイルは変更していません。" >&2
        exit 2
    fi
    echo "Husky用の共通pre-push Hookを導入しました: $MANAGED_HOOK"
    exit 0
fi

HOOKS_DIR=$(git rev-parse --git-path hooks)
mkdir -p "$HOOKS_DIR"
DST="$HOOKS_DIR/pre-push"
POLICY_DST="$HOOKS_DIR/branch-governance-policy.txt"
LOCAL_HOOK="$HOOKS_DIR/pre-push.local"

sync_policy() {
    cp "$SRC_POLICY" "$POLICY_DST"
}

if [ -f "$DST" ]; then
    if cmp -s "$SRC" "$DST"; then
        sync_policy
        echo "導入済みです（変更はありません）: $DST"
        exit 0
    fi
    if grep -q "$MARKER" "$DST"; then
        cp "$SRC" "$DST"
        sync_policy
        chmod +x "$DST"
        echo "pre-push を最新版に更新しました: $DST"
        exit 0
    fi
    if [ -e "$LOCAL_HOOK" ]; then
        die "既存の pre-push と pre-push.local が両方あるため自動導入を中止しました。手動で整理してから再実行してください。"
    fi
    mv "$DST" "$LOCAL_HOOK"
    echo "既存の pre-push を退避しました: $LOCAL_HOOK（本フックのチェック通過後に連携実行されます）"
fi

cp "$SRC" "$DST"
sync_policy
chmod +x "$DST"
echo "pre-push フックを導入しました: $DST"
echo "許可対象の統合ブランチへ直接Pushする場合は、対象リポジトリ内で git config --local branch-governance.github-login <GitHubユーザー名> を設定してください（ローカル申告であり本人確認ではありません）。"
echo "確認: 統合ブランチ（develop / change-requests / staging / main）への削除や禁止対象への直接Pushが拒否されることを確認してください。"
