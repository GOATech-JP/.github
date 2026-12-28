#!/bin/sh
# hooks/pre-push の動作テスト（実際のgitリポジトリ上で、pre-push の標準入力を模擬して実行）
# 実行: sh tests/branch-governance/test_pre_push.sh
# 本番リモートには一切接続しない。一時ディレクトリ内のローカルリポジトリのみを使う。

set -u

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
HOOK="$SCRIPT_DIR/../../hooks/pre-push"
WORK=$(mktemp -d 2>/dev/null || mktemp -d -t hooktest)
trap 'rm -rf "$WORK"' EXIT

PASS=0
FAIL=0
ZERO=0000000000000000000000000000000000000000
PUSH_URL=https://example.invalid/repo.git

git_c() {
    git -c user.name=test -c user.email=test@example.com "$@"
}

REPO="$WORK/repo"
mkdir "$REPO"
cd "$REPO" || exit 1
git init -q -b main
git_c commit -q --allow-empty -m "c1"
C1=$(git rev-parse HEAD)
git_c commit -q --allow-empty -m "c2"
C2=$(git rev-parse HEAD)
git_c commit -q --allow-empty -m "c3"
C3=$(git rev-parse HEAD)
# c1 から分岐した別系統（develop の履歴を書き換えた状態を模擬するため）
git checkout -q -b divergent "$C1"
git_c commit -q --allow-empty -m "divergent"
DIVERGENT=$(git rev-parse HEAD)
git checkout -q main

# 検証で使う refs（サーバ側の状態を模擬）
git branch develop "$C2"
git branch change-requests "$C2"
git branch staging "$C2"
git branch feature/x "$C3"
# main は現在のチェックアウト先（c3）。テストはSHAのみで判定するためこれで十分。

check() {
    # $1: テスト名 $2: 期待する終了コード $3..: 標準入力の各行
    name=$1
    expected=$2
    shift 2
    input="$WORK/stdin"
    : > "$input"
    for line in "$@"; do
        printf '%s\n' "$line" >> "$input"
    done
    sh "$HOOK" origin "$PUSH_URL" < "$input" > "$WORK/out" 2>&1
    actual=$?
    if [ "$actual" -eq "$expected" ]; then
        PASS=$((PASS + 1))
        echo "  PASS  $name"
    else
        FAIL=$((FAIL + 1))
        echo "  FAIL  $name (期待: exit $expected / 実際: exit $actual)"
        sed 's/^/        | /' "$WORK/out"
    fi
}

echo "== 通常Push・削除（検証 No.1, 4, 8）"
check "develop への通常Push（FF）は許可" 0 "refs/heads/develop $C3 refs/heads/develop $C2"
check "feature への通常Push は許可" 0 "refs/heads/feature/x $C3 refs/heads/feature/x $C2"
check "feature の削除は許可" 0 "(delete) $ZERO refs/heads/feature/x $C3"

echo "== 直接Push（検証 No.2, 3）"
check "staging への直接Push は拒否" 1 "refs/heads/staging $C3 refs/heads/staging $C2"
check "main への直接Push は拒否" 1 "refs/heads/main $C3 refs/heads/main $C2"

echo "== main へのリポジトリ単位のローカル例外"
git remote add origin https://github.com/GOATech-JP/GOATech.git
git config --local branch-governance.allow-main-direct-push true
PUSH_URL=https://github.com/GOATech-JP/GOATech.git
check "許可対象リポジトリで例外設定があるmain通常Pushは許可" 0 \
    "refs/heads/main $C3 refs/heads/main $C2"
check "例外設定があってもmainの非Fast-forwardは拒否" 1 \
    "refs/heads/main $DIVERGENT refs/heads/main $C2"
check "例外設定があってもmainの削除は拒否" 1 \
    "(delete) $ZERO refs/heads/main $C2"
check "許可対象リポジトリで例外設定があればmainの新規作成を許可" 0 \
    "refs/heads/main $C3 refs/heads/main $ZERO"

echo "== 実際のPush URLを使い、origin URLに依存しない"
git remote set-url origin https://github.com/GOATech-JP/GOATech-web.git
git remote set-url --push origin https://github.com/GOATech-JP/GOATech.git
PUSH_URL=$(git remote get-url --push origin)
check "origin URLが対象外でも対象のpushurlなら例外を許可" 0 \
    "refs/heads/main $C3 refs/heads/main $C2"
git remote set-url --push origin https://github.com/GOATech-JP/GOATech-web.git
PUSH_URL=$(git remote get-url --push origin)
check "origin URLが対象内でも対象外のpushurlなら例外を拒否" 1 \
    "refs/heads/main $C3 refs/heads/main $C2"

git remote set-url origin https://github.com/GOATech-JP/GOATech.git
PUSH_URL=https://github.com/GOATech-JP/GOATech-web.git
check "対象外リポジトリで例外設定を使うと拒否" 1 \
    "refs/heads/main $C3 refs/heads/main $C2"
git config --local --unset branch-governance.allow-main-direct-push
check "対象外リポジトリで例外設定なしのmain直接Pushも拒否" 1 \
    "refs/heads/main $C3 refs/heads/main $C2"
git remote set-url origin https://github.com/GOATech-JP/GOATech.git
PUSH_URL=https://github.com/GOATech-JP/GOATech.git

echo "== 導入スクリプトが共通ポリシーをHookと同じ場所へ配置"
INSTALL_REPO="$WORK/install-repo"
git clone -q "$REPO" "$INSTALL_REPO"
git -C "$INSTALL_REPO" remote set-url origin https://github.com/GOATech-JP/GOATech.git
sh "$SCRIPT_DIR/../../scripts/setup-hooks.sh" "$INSTALL_REPO" > "$WORK/setup-out" 2>&1
if [ $? -eq 0 ] && [ -f "$INSTALL_REPO/.git/hooks/branch-governance-policy.txt" ]; then
    PASS=$((PASS + 1)); echo "  PASS  Hookと共通ポリシーが導入される"
else
    FAIL=$((FAIL + 1)); echo "  FAIL  Hookまたは共通ポリシーが導入されなかった"; cat "$WORK/setup-out"
fi
git -C "$INSTALL_REPO" config --local branch-governance.allow-main-direct-push true
printf 'refs/heads/main %s refs/heads/main %s\n' "$C3" "$C2" > "$WORK/install-stdin"
cd "$INSTALL_REPO" || exit 1
sh "$INSTALL_REPO/.git/hooks/pre-push" origin https://github.com/GOATech-JP/GOATech.git \
    < "$WORK/install-stdin" > "$WORK/out" 2>&1
if [ $? -eq 0 ]; then
    PASS=$((PASS + 1)); echo "  PASS  導入済みHookがローカル例外設定を適用"
else
    FAIL=$((FAIL + 1)); echo "  FAIL  導入済みHookが例外設定を適用しなかった"; cat "$WORK/out"
fi
cd "$REPO" || exit 1

echo "== 統合ブランチの削除（検証 No.5, 6, 7）"
check "develop の削除は拒否" 1 "(delete) $ZERO refs/heads/develop $C2"
check "change-requests の削除は拒否" 1 "(delete) $ZERO refs/heads/change-requests $C2"
check "staging の削除は拒否" 1 "(delete) $ZERO refs/heads/staging $C2"
check "main の削除は拒否" 1 "(delete) $ZERO refs/heads/main $C2"

echo "== 非Fast-forward（検証 No.9）"
check "develop への非Fast-forward は拒否" 1 "refs/heads/develop $C1 refs/heads/develop $DIVERGENT"
check "change-requests への非Fast-forward は拒否" 1 "refs/heads/change-requests $C1 refs/heads/change-requests $DIVERGENT"
check "staging への更新は（非FFでなくても）拒否" 1 "refs/heads/staging $C1 refs/heads/staging $DIVERGENT"
check "main への非Fast-forward は例外設定なしでも拒否" 1 "refs/heads/main $C1 refs/heads/main $DIVERGENT"

echo "== 複数ref同時Push（検証 No.18）"
check "feature(OK) + develop(FF OK) は許可" 0 \
    "refs/heads/feature/x $C3 refs/heads/feature/x $C2" \
    "refs/heads/develop $C3 refs/heads/develop $C2"
check "feature(OK) + develop(非FF) は全体を拒否" 1 \
    "refs/heads/feature/x $C3 refs/heads/feature/x $C2" \
    "refs/heads/develop $C1 refs/heads/develop $DIVERGENT"
check "feature(OK) + main(直接Push) は全体を拒否" 1 \
    "refs/heads/feature/x $C3 refs/heads/feature/x $C2" \
    "refs/heads/main $C3 refs/heads/main $C2"

echo "== 新規作成・タグ"
check "develop の新規作成は許可" 0 "refs/heads/develop-new $C3 refs/heads/develop $ZERO"
check "staging の新規作成（直接作成）は拒否" 1 "refs/heads/staging $C3 refs/heads/staging $ZERO"
check "タグのPushは対象外" 0 "refs/tags/v1.0.0 $C3 refs/tags/v1.0.0 $ZERO"

echo "== 既存フックの連携（検証 No.19）"
HOOKS_DIR="$WORK/hooks"
mkdir -p "$HOOKS_DIR"
cp "$HOOK" "$HOOKS_DIR/pre-push"
printf '#!/bin/sh\necho "existing hook ran" >&2\nexit 0\n' > "$HOOKS_DIR/pre-push.local"
input="$WORK/stdin-chain"
printf 'refs/heads/feature/x %s refs/heads/feature/x %s\n' "$C3" "$C2" > "$input"
sh "$HOOKS_DIR/pre-push" origin url < "$input" > "$WORK/out" 2>&1
if [ $? -eq 0 ] && grep -q "existing hook ran" "$WORK/out"; then
    PASS=$((PASS + 1)); echo "  PASS  pre-push.local が実行される（許可時）"
else
    FAIL=$((FAIL + 1)); echo "  FAIL  pre-push.local が実行されなかった"; cat "$WORK/out"
fi

printf '#!/bin/sh\nexit 1\n' > "$HOOKS_DIR/pre-push.local"
sh "$HOOKS_DIR/pre-push" origin url < "$input" > "$WORK/out" 2>&1
if [ $? -eq 1 ]; then
    PASS=$((PASS + 1)); echo "  PASS  既存フックの拒否は伝播する"
else
    FAIL=$((FAIL + 1)); echo "  FAIL  既存フックの拒否が伝播しない"
fi

printf 'refs/heads/main %s refs/heads/main %s\n' "$C3" "$C2" > "$input"
printf '#!/bin/sh\necho "should not run" >&2\nexit 0\n' > "$HOOKS_DIR/pre-push.local"
sh "$HOOKS_DIR/pre-push" origin url < "$input" > "$WORK/out" 2>&1
if [ $? -eq 1 ] && ! grep -q "should not run" "$WORK/out"; then
    PASS=$((PASS + 1)); echo "  PASS  本フックで拒否された場合、既存フックは実行されない"
else
    FAIL=$((FAIL + 1)); echo "  FAIL  拒否時に既存フックが実行された"
fi

echo ""
echo "結果: PASS=$PASS FAIL=$FAIL"
[ "$FAIL" -eq 0 ]
