#!/bin/sh
# Disposable local Git repositories. No network or production pushes.
set -u
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
HOOK="$SCRIPT_DIR/../../hooks/pre-push"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
PASS=0 FAIL=0
ZERO=0000000000000000000000000000000000000000
git_c() { git -c user.name=test -c user.email=test@example.invalid "$@"; }
REPO="$WORK/repo"
git init -q -b main "$REPO"
cd "$REPO" || exit 1
git_c commit -q --allow-empty -m c1
C1=$(git rev-parse HEAD)
git_c commit -q --allow-empty -m c2
C2=$(git rev-parse HEAD)
git_c commit -q --allow-empty -m c3
C3=$(git rev-parse HEAD)
git checkout -q -b divergent "$C1"
git_c commit -q --allow-empty -m divergent
DIVERGENT=$(git rev-parse HEAD)
git checkout -q main
PUSH_URL=https://github.com/GOATech-JP/Rendix.git

check() {
    name=$1 expected=$2
    shift 2
    printf '%s\n' "$@" > "$WORK/stdin"
    sh "$HOOK" origin "$PUSH_URL" < "$WORK/stdin" > "$WORK/out" 2>&1
    actual=$?
    if [ "$actual" -eq "$expected" ]; then
        PASS=$((PASS + 1)); echo "PASS $name"
    else
        FAIL=$((FAIL + 1)); echo "FAIL $name expected=$expected actual=$actual"; cat "$WORK/out"
    fi
}

# Independent expected permission matrix.
while read -r repo branch allowed; do
    PUSH_URL="https://github.com/GOATech-JP/$repo.git"
    for user in ryu1998 ririkayamada YusoUeda Minimori-Marantaro other-user; do
        git config --local branch-governance.github-login "$user"
        case ",$allowed," in
            *,"$user",*|*,ALL,*) status=0 ;;
            *) status=1 ;;
        esac
        check "$repo $branch $user" "$status" "refs/heads/task $C3 refs/heads/$branch $C2"
    done
done <<'MATRIX'
.github main ryu1998
GOATech main ryu1998
GOATech-web main NONE
GOATech-web develop ryu1998,ririkayamada
Rendix main NONE
Rendix staging NONE
Rendix develop ryu1998
Rendix change-requests ALL
Rendix-sales main ryu1998,ririkayamada
SiteStudio main NONE
SiteStudio develop ryu1998
R3ude-web main NONE
R3ude-web develop YusoUeda
Dance main YusoUeda
Dance-events main ryu1998,YusoUeda
MATRIX

git config --local branch-governance.github-login ryu1998
PUSH_URL=https://github.com/GOATech-JP/Rendix.git
for branch in main staging develop change-requests; do
    check "$branch deletion denied" 1 "(delete) $ZERO refs/heads/$branch $C2"
    check "$branch non-FF denied" 1 "refs/heads/task $DIVERGENT refs/heads/$branch $C2"
done
check "feature push" 0 "refs/heads/feature/x $C3 refs/heads/feature/x $C2"
check "feature deletion" 0 "(delete) $ZERO refs/heads/feature/x $C2"
check "tag push" 0 "refs/tags/v1.0.0 $C3 refs/tags/v1.0.0 $ZERO"
check "multiple refs all allowed" 0 "refs/heads/task $C3 refs/heads/feature/x $C2" "refs/heads/task $C3 refs/heads/develop $C2"
check "multiple refs one forbidden" 1 "refs/heads/task $C3 refs/heads/feature/x $C2" "refs/heads/task $C3 refs/heads/main $C2"
check "develop creation for allowed user" 0 "refs/heads/task $C3 refs/heads/develop $ZERO"
check "staging creation denied" 1 "refs/heads/task $C3 refs/heads/staging $ZERO"
PUSH_URL=https://github.com/GOATech-JP/GOATech.git
check "unused integration direct denied" 1 "refs/heads/task $C3 refs/heads/develop $C2"
git remote add origin https://github.com/GOATech-JP/GOATech-web.git
git remote set-url --push origin https://github.com/GOATech-JP/GOATech.git
PUSH_URL=$(git remote get-url --push origin)
check "actual pushurl allowed despite origin" 0 "refs/heads/task $C3 refs/heads/main $C2"
git remote set-url origin https://github.com/GOATech-JP/GOATech.git
git remote set-url --push origin https://github.com/GOATech-JP/GOATech-web.git
PUSH_URL=$(git remote get-url --push origin)
check "actual pushurl denied despite origin" 1 "refs/heads/task $C3 refs/heads/main $C2"
PUSH_URL=git@github.com:goatech-jp/goatech.git
check "SSH case insensitive" 0 "refs/heads/task $C3 refs/heads/main $C2"
PUSH_URL=https://github.com.evil.invalid/GOATech-JP/GOATech.git
check "wrong domain denied" 1 "refs/heads/task $C3 refs/heads/main $C2"
PUSH_URL=https://github.com/GOATech-JP/GOATech.git
git config --local --unset branch-governance.github-login
git config --local branch-governance.allow-main-direct-push true
check "legacy boolean alone insufficient" 1 "refs/heads/task $C3 refs/heads/main $C2"
PUSH_URL=https://github.com/GOATech-JP/Rendix.git
check "change-requests all users without login declaration" 0 "refs/heads/task $C3 refs/heads/change-requests $C2"

INSTALL="$WORK/install"
git clone -q "$REPO" "$INSTALL"
git -C "$INSTALL" remote set-url origin https://github.com/GOATech-JP/GOATech.git
sh "$SCRIPT_DIR/../../scripts/setup-hooks.sh" "$INSTALL" > "$WORK/setup-out" 2>&1
if [ $? -eq 0 ] && cmp -s "$SCRIPT_DIR/../../hooks/branch-governance-policy.txt" "$INSTALL/.git/hooks/branch-governance-policy.txt"; then
    PASS=$((PASS+1)); echo "PASS installer syncs policy"
else
    FAIL=$((FAIL+1)); cat "$WORK/setup-out"
fi
git -C "$INSTALL" config --local branch-governance.github-login ryu1998
cd "$INSTALL" || exit 1
HOOK="$INSTALL/.git/hooks/pre-push"
PUSH_URL=https://github.com/GOATech-JP/GOATech.git
check "installed hook direct permitted" 0 "refs/heads/task $C3 refs/heads/main $C2"
printf '#!/bin/sh\necho existing-hook-ran >&2\nexit 0\n' > "$INSTALL/.git/hooks/pre-push.local"
check "existing hook called" 0 "refs/heads/task $C3 refs/heads/feature/x $C2"
if grep -q existing-hook-ran "$WORK/out"; then PASS=$((PASS+1)); else FAIL=$((FAIL+1)); fi
printf '#!/bin/sh\nexit 1\n' > "$INSTALL/.git/hooks/pre-push.local"
check "existing hook failure propagated" 1 "refs/heads/task $C3 refs/heads/feature/x $C2"
printf '#!/bin/sh\necho existing-hook-ran >&2\nexit 0\n' > "$INSTALL/.git/hooks/pre-push.local"
check "rule denied before existing hook" 1 "refs/heads/task $C3 refs/heads/staging $C2"
if ! grep -q existing-hook-ran "$WORK/out"; then PASS=$((PASS+1)); else FAIL=$((FAIL+1)); fi
echo "PASS=$PASS FAIL=$FAIL"
[ "$FAIL" -eq 0 ]
