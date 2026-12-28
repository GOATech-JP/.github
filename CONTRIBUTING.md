# Contributing Guide

GOATech-JP Organizationにおける共通の変更ルールを定義します。
詳細な判定仕様・適用手順は [docs/branch-governance.md](docs/branch-governance.md) と [docs/repository-setup.md](docs/repository-setup.md) を参照してください。
リポジトリ作成・名称変更時は [docs/repository-naming.md](docs/repository-naming.md) の命名規則を遵守し、参照してください。

## 基本方針

- `main` ブランチへ直接変更を行わない
- `staging` ブランチへ直接変更を行わない
- 原則として作業ブランチを作成する
- `staging` / `main` への変更はPull Request経由でマージする（`develop` は直接Push可）
- 1つのPull Requestには1つの目的を持たせる
- Secret、認証情報、個人情報をCommitしない
- 新規リポジトリ作成時はリポジトリ名を [docs/repository-naming.md](docs/repository-naming.md) の規則に従う
- リポジトリ名を変更する場合は、影響範囲の確認と関係者への周知を行う

## 統合ブランチ

`develop` / `change-requests` / `staging` / `main` を**統合ブランチ**と定義します。

| ルール | develop | change-requests | staging | main | その他 |
|---|---|---|---|---|
| ブランチ削除 | 禁止 | 禁止 | 禁止 | 禁止 | 許可 |
| 直接Push | 許可 | 許可 | 禁止 | 禁止 | 許可 |
| Force Push | 禁止 | 禁止 | 禁止 | 禁止 | 制限なし |
| PR作成時のレビュアー指定 | 1人以上 | 1人以上 | 1人以上 | 1人以上 | 任意 |
| PR経由での変更 | 任意 | 任意 | 必須 | 必須 | 任意 |

- PRに関するルールは、マージ先（base branch）が統合ブランチの場合に適用します。
- レビュアー1人以上の指定を必須とします。Approve の必須化は現時点では要求しません。
- 統合ブランチの新規作成は不要です。

## Branch

ブランチ名は原則として以下の形式とします。

```text
<name>/<type>/<description>
```

## Pull Request

- 統合ブランチ（`develop` / `change-requests` / `staging` / `main`）宛てのPRには、レビュアーを**1人以上指定**してください。
- レビュアーは PR 作成時に指定してください。レビュー提出後にレビュアーが一覧から外れても問題ありません（レビュー済みとして扱われます）。
- PRテンプレートのチェックリストを確認してください。
- マージ方式（Merge Commit / Squash Merge / Rebase Merge）は問いませんが、`staging` / `main` への変更は必ずPRのマージで行ってください。

## Git Hooks の導入

ローカルで禁止操作を事前に拒否するため、開発者ごとに Git Hooks を導入してください。

- Windows（PowerShell）: `powershell -ExecutionPolicy Bypass -File <.github のパス>\scripts\setup-hooks.ps1`
- macOS / Linux / Git Bash: `sh <.github のパス>/scripts/setup-hooks.sh`

対象リポジトリのディレクトリで実行します。再実行しても安全です。
Git Hooks は `--no-verify` で回避できるほか、導入していない環境では動作しません。そのため、**GitHub Actions による違反検知と併用します。**

## GitHub Actions によるチェック

呼び出し元の `branch-governance.yml` から、組織共通の Reusable Workflow でチェックします。

| チェック | 対象 |
|---|---|
| PR作成・更新時のレビュアー未指定 | develop / change-requests / staging / main 宛てPR |
| レビュアー指定解除後の未指定 | develop / change-requests / staging / main 宛てPR |
| PRを経由しない直接Push | staging / main |
| 統合ブランチの削除 | develop / change-requests / staging / main |
| Force Push | develop / change-requests / staging / main |

違反はチェックの失敗（赤）として検知されます。**Actions は違反を検知するのみで、Push・マージ・ブランチの取り消しは行いません。**
違反を検知した場合は、後述の「違反発生時の対応」に従ってください。

## 違反発生時の対応

1. 違反の内容（対象リポジトリ・ブランチ・操作・理由）を Actions の Job Summary で確認する。
2. 直接Pushした変更は、feature ブランチへ移し、PR を作成してマージする。
3. レビュアー未指定の PR には、レビュアーを追加する。
4. 統合ブランチの削除や Force Push が行われた場合は、速やかに管理者へ報告する。復旧の要否は管理者が判断する。
5. 原因（Hook 未導入、`--no-verify` の使用など）を確認し、必要に応じて Hook を導入する。

## 新規リポジトリ作成時の設定

1. [docs/repository-naming.md](docs/repository-naming.md) の命名規則に従ってリポジトリ名を確認する。
2. Workflow Template（Branch Governance）を選択してリポジトリを作成する。既存リポジトリには自動適用されないため、`workflow-templates/branch-governance.yml` を `.github/workflows/` へ配置する。
3. 開発者全員が Git Hooks を導入する。
4. リポジトリ固有の開発規約がある場合、本規約と矛盾しないよう確認する。矛盾する場合は本規約を優先する。
5. 統合ブランチ（必要なもののみ）を作成する。

## GitHub Freeプランにおける制約

- Private リポジトリでは Branch protection / Rulesets による強制制御を利用できません。
- そのため、ブランチ管理ルールは「Git Hooks による事前拒否」と「GitHub Actions による違反検知」の組み合わせで運用します。
- Actions の失敗ではマージを止められません。違反は検知と報告にとどまります。

## 機密情報

- Secret、認証情報、個人情報、顧客情報を Commit・Issue・PR に含めないでください。
