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
#   - core.hooksPath が設定されているリポジトリ（Husky 等）では自動導入せず、手順を表示して終了する。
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
if [ -n "$HOOKS_PATH_CFG" ]; then
    echo "[中止] core.hooksPath が設定されています: $HOOKS_PATH_CFG" >&2
    echo "  Husky 等のフック管理ツールを使用している可能性があるため、自動導入は行いません。" >&2
    echo "  そのツールの pre-push から、標準入力をそのまま渡して次を呼び出してください:" >&2
    echo "    sh \"$SRC\" \"\$@\"" >&2
    exit 2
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
