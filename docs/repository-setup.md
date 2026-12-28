# リポジトリへの適用手順

ブランチ管理ルールの内容は [branch-governance.md](branch-governance.md) を参照してください。
本書は既存リポジトリ・新規リポジトリへの適用手順です。

## 前提

- GOATech-JP/.github は Public リポジトリであり、Reusable Workflow は他リポジトリから呼び出せます。
- 呼び出し元のリポジトリは、Actions が有効であること（Organization のポリシーで Actions が制限されていないこと）。
- Actions の利用時間は無料枠を消費します。Branch GovernanceはPR・Push・ブランチ削除時に、Branch CleanupはPRのClose時に実行されます。通常は各実行数十秒程度です。

## 1. 既存リポジトリへの適用

対象: GOATech / GOATech-web / Rendix / Rendix-sales / Dance / Dance-events / R3ude-web / SiteStudio など。
リポジトリ名の正式名称・接尾辞は [repository-naming.md](repository-naming.md) を確認してください。
事業・資料管理用リポジトリの例外は [branch-governance.md](branch-governance.md) の規定対象に限ります。
**1つずつ**適用し、動作を確認してから次へ進んでください。

### 1-1. 既存設定との競合を確認する

- 既存の `.github/workflows/` に、ブランチ削除・PR 関連の Workflow が無いか確認する。
- 既存の `CONTRIBUTING.md` / `PULL_REQUEST_TEMPLATE.md` が統合ブランチの禁止事項と矛盾しないか確認する。
  矛盾がある場合は、組織共通ルール（`CONTRIBUTING.md`）を優先し、リポジトリ側の記述を修正する。
- 既存の Git Hooks（Husky 等）の有無を確認する（§3 参照）。

### 1-2. Workflow を配置する

`workflow-templates/branch-governance.yml` の内容を、対象リポジトリの `.github/workflows/branch-governance.yml` として配置し、コミットして PR で統合します。

**注意:** Workflow Template は「新規リポジトリの作成時に選択できる雛形」であり、既存リポジトリへ自動適用されません。既存リポジトリには上記のとおりファイルを配置する必要があります。

配置する Workflow は呼び出しのみの最小構成です。判定ロジックを各リポジトリへコピーしないでください。

### 1-3. Actions の設定を確認する

- Settings → Actions → General で、Actions が許可されていること。
- Reusable Workflow を呼び出すため、`GOATech-JP/.github` が参照可能であること（Public のため通常は追加設定不要）。
- Workflow permissions は既定の「Read repository contents」のままで問題ありません（呼び出し元の Workflow が必要な権限を宣言します）。

### 1-4. Git Hooks を導入する（各開発者のローカル環境）

`.github` リポジトリをローカルにクローンし、対象リポジトリで次を実行します。

**Windows（PowerShell）:**

```powershell
cd <対象リポジトリ>
powershell -ExecutionPolicy Bypass -File <.github のパス>\scripts\setup-hooks.ps1
```

**macOS / Linux / Git Bash:**

```sh
cd <対象リポジトリ>
sh <.github のパス>/scripts/setup-hooks.sh
```

- 再実行しても安全です（導入済みなら変更しません）。
- 既存の `pre-push` は削除されず、`pre-push.local` に退避され、ルールチェック後に実行されます。
- 出力に「中止」と表示された場合は §3 を参照してください。

### 1-5. Public リポジトリで Rulesets を併用する場合

将来、Rulesets に移行する場合の併用ルールは [branch-governance.md の §7](branch-governance.md#7-将来の-rulesets-移行方針) を参照してください。
今回の適用では Rulesets は設定しません。

## 2. 新規リポジトリ作成時の手順

1. [repository-naming.md](repository-naming.md) を参照し、正式名称、用途、接尾辞、リポジトリ分割方針を確認する。
2. 命名規則に従ってリポジトリ名を決定し、GitHub で新規リポジトリを作成する。
3. デフォルトブランチ方針（§2-2）を確認し、リポジトリ作成時に適切なブランチを選択する。
4. 作成時に Workflow Template から **Branch Governance** を選択する（または `.github/workflows/branch-governance.yml` を手動で追加する）。
5. 統合ブランチ（`develop` / `change-requests` / `staging` / `main`）のうち必要なものを作成する。
   **統合ブランチの新規作成は必須ではありません。** 存在しない統合ブランチを無理に作る必要はありません。
   なお、リモートに存在しない `staging` はHookで拒否されます。`main` の作成は許可対象リポジトリでローカル例外設定を有効にした場合のみHookを通過し、Actionsが実際の実行者を判定します。
6. 開発者全員が §1-4 の Hook を導入する。
7. 対象4リポジトリで許可ユーザーのローカル例外を使う場合は、§2-3 を参照する。
8. `CONTRIBUTING.md` を確認し、リポジトリ固有の規約と矛盾がないか確認する。
9. §4 のチェックリストを確認する。

## 2-2. デフォルトブランチの方針・変更手順

### 方針

- `GOATech-JP/GOATech`、`GOATech-JP/Rendix-sales`、`GOATech-JP/Dance`、`GOATech-JP/Dance-events` は `main` をデフォルトブランチとします。
- アプリケーション開発用リポジトリでは原則 `develop` を使用します。
- 対象外の既存リポジトリの設定は今回変更しません。
- デフォルトブランチは各リポジトリのGitHub設定で管理します。この文書によってGitHub上の設定が自動変更されることはありません。

### 変更前の確認

`main` と `develop` の切り替えを行う場合は、設定変更前に次を確認し、関係者と合意してください。

- `main` と `develop` の差分、各ブランチの最新状態、未反映の変更
- 既存PRのbase/head、レビュー状況、マージ先への影響
- GitHub Actionsやその他CI/CDの起動条件、デフォルトブランチ上のWorkflow
- デプロイ、公開サイト、Webhook、外部サービスや連携先が参照するブランチ
- 作業者・運用担当者への周知が必要な手順やリンク

差分・既存PR・CI/CD・外部サービスの影響が解消されていない場合は、デフォルトブランチを変更せず、先に調整します。

### GitHub設定の変更と確認

1. 対象リポジトリの **Settings → General → Default branch** を開きます。
2. 変更先ブランチを選択し、GitHubの確認画面に従って変更します。ブランチ自体の削除・改名はしません。
3. **Settings → General** で新しいデフォルトブランチが表示されることを確認します。
4. PR作成時の既定base、Actions/CI/CDの起動、デプロイと外部連携を確認します。
5. 必要な関係者へ変更完了を周知し、リポジトリ固有の手順・リンクも更新します。

## 2-3. main直接Push例外のローカル設定

共通ポリシー（[hooks/branch-governance-policy.txt](../hooks/branch-governance-policy.txt)）に登録された許可対象4リポジトリで、許可ユーザーが日常の通常Pushを行う場合に限り、対象リポジトリのローカル設定でHookの直接Push拒否を緩和できます。

```sh
git config --local branch-governance.allow-main-direct-push true
```

不要になった場合は設定を解除します。

```sh
git config --local --unset branch-governance.allow-main-direct-push
```

- 設定は対象リポジトリのローカルGit設定にのみ保存し、他のリポジトリへ適用しません。Hookはpre-pushに渡された実際のPush先URL（`pushurl`を含む）で対象リポジトリを判定します。
- HookはGitHubの認証ユーザーを確認できません。ローカル設定は認証・本人確認ではなく、最終判定はGitHub ActionsがPushイベントの実行者IDで行います。
- 対象外リポジトリ、ブランチ削除、非Fast-forward Pushには例外を適用しません。mainの新規作成も許可する場合、最終的な実行者確認はGitHub Actionsが行います。
- Git Hooksは事前拒否の補助であり、`--no-verify`やHook未導入の環境を防げない点は従来どおりです。

## 2-4. リポジトリ名変更時の確認

リポジトリ名を変更する場合は、[repository-naming.md](repository-naming.md) の手順に従って次を確認します。

- README、ドキュメント、リンク、設定ファイル、Git remote、CI/CD、GitHub Actions、Webhook 等の影響
- 外部サービス、公開サイト、Issue・PR連携、パッケージ等への影響
- 変更日と旧名称・新名称を、開発者、運用担当者、外部関係者へ必要な範囲で周知する
- 旧名称の参照を確認し、必要な箇所を修正する

適用済みのリネームは次のとおりです。

- `GOATech-docs` → `GOATech`
- `Rendix-docs` → `Rendix-sales`
- `site-studio` → `SiteStudio`
- `R3ude-HP` → `R3ude-web`

## 2-5. マージ後のブランチ自動削除

Branch Cleanupは既存のBranch Governance Workflowとは別に適用します。GitHub標準の自動削除と二重に動作しないよう、先に標準設定を無効にしてください。

1. 対象リポジトリの **Settings → General → Pull Requests** で **Automatically delete head branches** を無効にする。
2. [branch-cleanup.yml](../workflow-templates/branch-cleanup.yml) を対象リポジトリの `.github/workflows/branch-cleanup.yml` として配置し、デフォルトブランチへ反映する。
3. 初期設定の `dry_run: true` を維持する。Workflowには `contents: write` と `pull-requests: read` が必要です。既存のBranch Governance Workflowの読み取り専用権限は変更しません。
4. テスト用リポジトリで、マージ済み作業ブランチ、保護ブランチ、デフォルトブランチ、未マージClose、Fork由来、更新済みブランチ、別のOpen PRのマージ元・マージ先として使用中のブランチを含むケースを確認する。Job Summaryで削除候補とスキップ理由を確認する。
5. 条件とSummaryを確認し、テスト用リポジトリで十分検証した後にのみ `dry_run: false` へ変更する。
6. 有効化後は、成功・スキップ・失敗の理由がJob Summaryへ記録されることを確認する。

テンプレートは`pull_request_target`のCloseイベントを使います。権限の強いイベントであるため、呼び出しWorkflowとReusable Workflowは信頼済みコードのみを実行し、PR側のコードをcheckout・実行しない構成を維持してください。Git削除エラーや判定不能の場合は削除せず、理由をSummaryへ記録します。

削除は最新SHAを指定した`git push --force-with-lease`で行います。確認後にブランチが更新されていればGit側が削除を拒否します。本番リポジトリで削除テストを実施してはいけません。

## 3. 既存の Hook 管理ツールとの併用

### 既存の pre-push がある場合

`setup-hooks` は既存の `pre-push` を `pre-push.local` に退避し、本フックのチェック後に連携実行します。
退避先に既存のフックが残るため、既存の動作は維持されます。

### `core.hooksPath` を使う場合（Husky 等）

`setup-hooks` は自動導入せず終了します。Husky 等の `pre-push` から、次を呼び出してください（標準入力はそのまま渡すこと）。

```sh
sh <.github のパス>/hooks/pre-push "$@"
```

これは手動の連携作業です。連携後は、§5 の動作確認を必ず行ってください。

## 4. 適用後の確認チェックリスト

- [ ] `.github/workflows/branch-governance.yml` が配置され、`main` にマージされている
- [ ] 統合ブランチ宛ての PR を作成し、レビュアーを指定しない場合に Branch governance が失敗する
- [ ] レビュアーを1人指定すると Branch governance が成功する
- [ ] 開発者のローカルに Hook が導入されている（`setup-hooks` の再実行で「導入済み」と表示される）
- [ ] `develop` へ通常Pushできる
- [ ] `staging` への直接Pushが拒否される（テスト用リポジトリで確認すること）
- [ ] `main` への直接Pushは原則拒否され、許可対象リポジトリの例外条件を満たすPushのみActionsで例外適用される

## 5. 動作確認の方法（テスト用リポジトリ推奨）

本番リポジトリの統合ブランチに対して禁止操作を試さないでください。確認は次のいずれかで行います。

- ローカルの Hook 動作: `sh tests/branch-governance/test_pre_push.sh`（`.github` リポジトリ内で実行）
- Actions の判定: テスト用リポジトリで、レビュアー無しの PR を `develop` 宛てに作成し、失敗することを確認する
- 誤検知の確認: レビュアーを指定した PR、マージ済みの PR（Merge / Squash / Rebase）が成功することを確認する

## 6. Workflow の参照バージョン

テンプレートは `@main` を参照します。固定したい場合は `uses:` をタグまたはコミット SHA に変更してください。
詳細は [branch-governance.md の §8](branch-governance.md#8-メンテナンス手順) を参照してください。
