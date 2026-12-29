# GOATech GitHub Configuration

This repository contains the shared GitHub configuration for the GOATech-JP organization.

## Purpose

The following settings are managed centrally in this repository.

- Organization profile
- Issue templates
- Pull request template
- Contribution guidelines
- Security policy
- Branch governance (shared branch rules, Git hooks, GitHub Actions checks)

## Documents

- [CONTRIBUTING.md](CONTRIBUTING.md) — 共通の開発規約（ブランチ・PR・違反時の対応）
- [docs/repository-policy.md](docs/repository-policy.md) — リポジトリごとの公開設定、直接Push、レビュー、レビュアー自動指定、デフォルトブランチ
- [docs/branch-governance.md](docs/branch-governance.md) — ブランチ管理ルールの詳細、判定仕様、制約、メンテナンス
- [docs/repository-naming.md](docs/repository-naming.md) — Organization共通のリポジトリ命名規則とリネーム時の確認事項
- [docs/repository-setup.md](docs/repository-setup.md) — 既存・新規リポジトリへの適用手順と確認方法

## Branch governance

- 統合ブランチ: `develop` / `change-requests` / `staging` / `main`
- Reusable Workflow: [.github/workflows/reusable-branch-governance.yml](.github/workflows/reusable-branch-governance.yml)
- 呼び出し用テンプレート: [workflow-templates/branch-governance.yml](workflow-templates/branch-governance.yml)
- Git Hooks（pre-push）: [hooks/pre-push](hooks/pre-push)、導入: [scripts/setup-hooks.ps1](scripts/setup-hooks.ps1) / [scripts/setup-hooks.sh](scripts/setup-hooks.sh)
- 共通ポリシー: [hooks/branch-governance-policy.txt](hooks/branch-governance-policy.txt)

- レビュアー自動指定: [.github/workflows/reusable-review-assignment.yml](.github/workflows/reusable-review-assignment.yml) / [workflow-templates/review-assignment.yml](workflow-templates/review-assignment.yml)

Workflow Template を配置するだけでは既存リポジトリへは適用されません。手順は [docs/repository-setup.md](docs/repository-setup.md) を参照してください。

## Branch cleanup

- Reusable Workflow: [.github/workflows/reusable-branch-cleanup.yml](.github/workflows/reusable-branch-cleanup.yml)
- 呼び出し用テンプレート（初期設定はDry Run）: [workflow-templates/branch-cleanup.yml](workflow-templates/branch-cleanup.yml)
- 判定スクリプト: [scripts/branch-cleanup/cleanup.py](scripts/branch-cleanup/cleanup.py)

利用前にGitHub標準のAutomatically delete head branchesを無効にしてください。適用手順と有効化前の確認方法は [docs/repository-setup.md](docs/repository-setup.md) を参照してください。
呼び出しテンプレートは`pull_request_target`のCloseイベントを使いますが、PR側コードはcheckout・実行せず、削除は最新SHAを指定した`--force-with-lease`で行います。

## Structure

```text
.github/
├─ profile/
│  └─ README.md
├─ .github/
│  ├─ ISSUE_TEMPLATE/
│  └─ workflows/
│     ├─ reusable-branch-cleanup.yml
│     ├─ reusable-branch-governance.yml
│     ├─ branch-governance.yml
│     ├─ reusable-review-assignment.yml
│     └─ review-assignment.yml
├─ workflow-templates/
│  ├─ branch-cleanup.yml
│  ├─ branch-governance.yml
│  ├─ branch-cleanup.properties.json
│  ├─ branch-governance.properties.json
│  ├─ review-assignment.yml
│  └─ review-assignment.properties.json
├─ hooks/
│  ├─ pre-push
│  └─ branch-governance-policy.txt
├─ scripts/
│  ├─ branch-cleanup/
│  │  └─ cleanup.py
│  ├─ branch-governance/
│  │  ├─ check.py
│  │  ├─ assign_reviewers.py
│  │  ├─ policy.py
│  │  └─ generate_runner_gates.py
│  ├─ setup-hooks.ps1
│  └─ setup-hooks.sh
├─ tests/
│  ├─ branch-cleanup/
│  └─ branch-governance/
├─ docs/
│  ├─ branch-governance.md
│  ├─ repository-policy.md
│  ├─ repository-naming.md
│  └─ repository-setup.md
├─ PULL_REQUEST_TEMPLATE.md
├─ CONTRIBUTING.md
└─ SECURITY.md
```
