# Contributing Guide

GOATech-JP Organizationにおける共通の変更ルールを定義します。
詳細な判定仕様・適用手順は [docs/branch-governance.md](docs/branch-governance.md) と [docs/repository-setup.md](docs/repository-setup.md) を参照してください。
リポジトリ作成・名称変更時は [docs/repository-naming.md](docs/repository-naming.md) の命名規則を遵守し、参照してください。

## 基本方針

- リポジトリ・ブランチごとの直接Push、レビュアー指定、承認、自動指定は [リポジトリ別ブランチ運用規約](docs/repository-policy.md) に従う。
- 原則として作業ブランチを作成する。
- 1つのPull Requestには1つの目的を持たせる。
- Secret、認証情報、個人情報をCommitしない。
- リポジトリ作成・名称変更時は [命名規則](docs/repository-naming.md) に従い影響を確認・周知する。

## デフォルトブランチ

[リポジトリ別ブランチ運用規約](docs/repository-policy.md#デフォルトブランチ) を参照する。GitHub上の設定を一律に変更しない。

## 統合ブランチ

- `develop` / `change-requests` / `staging` / `main` を統合ブランチと定義し、削除・非Fast-forward Pushを禁止する。
- 直接Pushを許可されていない場合はPRを経由する。
- PR条件はマージ先（base branch）とPR作成者によって決定する。
- 必要のない統合ブランチの新規作成は不要。
- 作業ブランチには共通の直接Push・レビュー制限を設けない。

## Branch

ブランチ名は原則として以下の形式とします。

```text
<name>/<type>/<description>
```

## Pull Request

- [規約の個別ルール](docs/repository-policy.md#個別ルール) に従い、必要なレビュアーを指定し、承認を取得する。
- 自動指定後もレビュアー指定とレビュー承認の状況を確認する。レビュアー指定のみでは承認の代わりにならない。
- 承認は最新のPR headに対する有効な承認のみ数える。
- PRテンプレートのチェックリストを確認する。
- マージ方式（Merge Commit / Squash Merge / Rebase Merge）は、リポジトリ固有の許可設定に従う。

## Git Hooks の導入

ローカルで禁止操作を事前に拒否するため、開発者ごとに Git Hooks を導入してください。

- Windows（PowerShell）: `powershell -ExecutionPolicy Bypass -File <.github のパス>\scripts\setup-hooks.ps1`
- macOS / Linux / Git Bash: `sh <.github のパス>/scripts/setup-hooks.sh`

対象リポジトリのディレクトリで実行します。再実行しても安全です。続けて `git config --local branch-governance.github-login 自分のGitHubログイン名` を設定してください。
Git Hooks は `--no-verify` で回避できるほか、導入していない環境では動作しません。そのため、**GitHub Actions による違反検知と併用します。**

## GitHub Actions によるチェック

- Branch Governanceは、リポジトリ別のPRレビュアー・承認条件、直接Push、削除、非Fast-forward Pushをチェックする。
- Reviewer Assignmentは、PR作成者に応じて必要なレビュアーを自動指定する。手動指定は保持する。
- 違反はチェックの失敗として検知される。Actions単独ではPush・マージ・ブランチを取り消さない。
- PublicのRulesetsと、Privateの運用上の違反検知の違いに注意する。

## マージ後の作業ブランチ削除

- 条件を満たすマージ済みPRの作業ブランチは、Branch Cleanup Reusable Workflowで削除できます。
- `main` / `develop` / `staging` / `change-requests` と各リポジトリのデフォルトブランチ、追加コミット済みのブランチ、他のOpen PRで使用中のブランチなどは削除しません。
- 適用時はGitHub標準の **Settings → General → Pull Requests → Automatically delete head branches** を無効にします。標準機能はこの共通Workflowの条件を確認しないためです。
- 最初はDry RunでJob Summaryを確認し、テスト用リポジトリで十分検証した後に削除を有効化してください。詳細は [docs/repository-setup.md](docs/repository-setup.md) を参照してください。
- Branch Cleanupは`contents: write`を必要とします。既存のBranch Governance Workflowの読み取り専用権限は変更しません。
- `pull_request_target`を使いますが、未信頼のPRコードを取得・実行しません。削除はマージ後のSHAを指定した`--force-with-lease`で条件付き実行します。

## 違反発生時の対応

1. 違反の内容（対象リポジトリ・ブランチ・操作・理由）を Actions の Job Summary で確認する。
2. 直接Push違反は管理者へ報告し、必要に応じて安全な復旧・PRでの修正を行う。独断で履歴を書き換えない。
3. レビュー条件に違反したPRは、必要なレビュアー指定・最新の承認を揃える。
4. 統合ブランチの削除や Force Push が行われた場合は、速やかに管理者へ報告する。復旧の要否は管理者が判断する。
5. 原因（Hook 未導入、`--no-verify` の使用など）を確認し、必要に応じて Hook を導入する。

## 新規リポジトリ作成時の設定

1. [docs/repository-naming.md](docs/repository-naming.md) の命名規則に従ってリポジトリ名を確認する。
2. リポジトリ固有のルールを決定し、組織共通ポリシーと規約・テストを更新する。Branch Governance・Reviewer Assignment・Branch Cleanupのテンプレートを `.github/workflows/` へ配置する。
3. 開発者全員が Git Hooks を導入する。
4. リポジトリ固有の開発規約がある場合、本規約と矛盾しないよう確認する。矛盾する場合は本規約を優先する。
5. 統合ブランチ（必要なもののみ）を作成する。

## GitHub Freeプランにおける制約

- Private リポジトリでは Branch protection / Rulesets による強制制御を利用できません。
- そのため、ブランチ管理ルールは「Git Hooks による事前拒否」と「GitHub Actions による違反検知」の組み合わせで運用します。
- Actions の失敗ではマージを止められません。違反は検知と報告にとどまります。

## 機密情報

- Secret、認証情報、個人情報、顧客情報を Commit・Issue・PR に含めないでください。
