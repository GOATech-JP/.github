#!/bin/sh
# Disposable repositories only, no network.
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
REPO="$WORK/repo with spaces"
git init -q -b main "$REPO"
cd "$REPO"
git -c user.name=test -c user.email=test@example.invalid commit -q --allow-empty -m first
FIRST=$(git rev-parse HEAD)
git -c user.name=test -c user.email=test@example.invalid commit -q --allow-empty -m second
SECOND=$(git rev-parse HEAD)
git config --local branch-governance.github-login ryu1998
git config --local core.hooksPath .husky/_
mkdir -p .husky/_ "$WORK/bin"
printf 'untouched\n' > .husky/_/pre-push
printf 'existing\n' > .husky/pre-commit
printf 'refs/heads/task %s refs/heads/task %s\n' "$SECOND" "$FIRST" > "$WORK/allow"
printf 'refs/heads/task %s refs/heads/main %s\n' "$SECOND" "$FIRST" > "$WORK/deny"
URL=https://github.com/GOATech-JP/GOATech-web.git

# No tracked dispatcher yet: installer reports incomplete without editing Husky.
status=0
sh "$ROOT/scripts/setup-hooks.sh" "$REPO" || status=$?
[ "$status" -eq 2 ]
[ ! -e .husky/pre-push ]
[ "$(cat .husky/_/pre-push)" = untouched ]
[ "$(cat .husky/pre-commit)" = existing ]

cp "$ROOT/hooks/husky-pre-push" .husky/pre-push
sh "$ROOT/scripts/setup-hooks.sh" "$REPO"
sh "$ROOT/scripts/setup-hooks.sh" "$REPO"
cmp "$ROOT/hooks/branch-governance-policy.txt" .git/goatech-governance/branch-governance-policy.txt
sh .husky/pre-push origin "$URL" < "$WORK/allow"
if sh .husky/pre-push origin "$URL" < "$WORK/deny"; then exit 1; fi

# Stub Git LFS so it records the full input stream and exit code.
cat > "$WORK/bin/git-lfs" <<'STUB'
#!/bin/sh
[ "$1" = pre-push ] || exit 99
cat > "$LFS_CAPTURE"
exit "${LFS_STATUS:-0}"
STUB
chmod +x "$WORK/bin/git-lfs"
export PATH="$WORK/bin:$PATH"
export LFS_CAPTURE="$WORK/lfs-capture"
cp "$ROOT/hooks/husky-pre-push-lfs" .husky/pre-push
sh .husky/pre-push origin "$URL" < "$WORK/allow"
cmp "$WORK/allow" "$LFS_CAPTURE"
rm "$LFS_CAPTURE"
if sh .husky/pre-push origin "$URL" < "$WORK/deny"; then exit 1; fi
[ ! -e "$LFS_CAPTURE" ]
status=0
LFS_STATUS=7 sh .husky/pre-push origin "$URL" < "$WORK/allow" || status=$?
[ "$status" -eq 7 ]

# A worktree uses the same common directory even with a different checkout path.
git add .husky/pre-push
git -c user.name=test -c user.email=test@example.invalid commit -q -m dispatcher
git worktree add -qb secondary "$WORK/another worktree"
(cd "$WORK/another worktree"; sh .husky/pre-push origin "$URL" < "$WORK/allow")
cmp "$WORK/allow" "$LFS_CAPTURE"

# With the helper not installed, keep the previous Git LFS behavior.
mv .git/goatech-governance .git/goatech-governance-backup
sh .husky/pre-push origin "$URL" < "$WORK/allow"
cmp "$WORK/allow" "$LFS_CAPTURE"
mv .git/goatech-governance-backup .git/goatech-governance

# Do not alter unknown hook managers.
git config --local core.hooksPath other-hooks
status=0
sh "$ROOT/scripts/setup-hooks.sh" "$REPO" || status=$?
[ "$status" -eq 2 ]
[ "$(git config --get core.hooksPath)" = other-hooks ]
[ ! -e other-hooks ]
echo "PASS Husky installer, policy, Git LFS stdin/exit status, worktree and unknown hooksPath"
