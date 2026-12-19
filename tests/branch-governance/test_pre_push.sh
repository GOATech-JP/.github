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
git branch docs/change-requests "$C2"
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
    sh "$HOOK" origin "https://example.invalid/repo.git" < "$input" > "$WORK/out" 2>&1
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

echo "== 統合ブランチの削除（検証 No.5, 6, 7）"
check "develop の削除は拒否" 1 "(delete) $ZERO refs/heads/develop $C2"
check "docs/change-requests の削除は拒否" 1 "(delete) $ZERO refs/heads/docs/change-requests $C2"
check "staging の削除は拒否" 1 "(delete) $ZERO refs/heads/staging $C2"
check "main の削除は拒否" 1 "(delete) $ZERO refs/heads/main $C2"

echo "== 非Fast-forward（検証 No.9）"
check "develop への非Fast-forward は拒否" 1 "refs/heads/develop $C1 refs/heads/develop $DIVERGENT"
check "staging への更新は（非FFでなくても）拒否" 1 "refs/heads/staging $C1 refs/heads/staging $DIVERGENT"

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
