# リポジトリへの適用手順

ブランチ管理ルールは [repository-policy.md](repository-policy.md)、判定仕様は [branch-governance.md](branch-governance.md) を参照してください。
本書は既存リポジトリ・新規リポジトリへの適用手順です。

## 前提

- GOATech-JP/.github は Public リポジトリであり、Reusable Workflow は他リポジトリから呼び出せます。他の8リポジトリはPrivateを基本とします。公開設定は [repository-policy.md](repository-policy.md#公開設定デフォルトブランチ) を参照してください。
- 呼び出し元のリポジトリは、Actions が有効であること（Organization のポリシーで Actions が制限されていないこと）。
- PrivateリポジトリのActionsは利用枠を消費します。対象外の場合は共通Reusable Workflowのjob条件によりRunner起動前にスキップし、必要な判定・自動指定・削除候補のみ実行します。Branch GovernanceはPR・レビュー・Push・ブランチ削除時、Reviewer AssignmentはPR作成・再開等、Branch CleanupはPRのClose時に実行されます。通常は各実行数十秒程度です。

## 1. 既存リポジトリへの適用

対象: GOATech / GOATech-web / Rendix / Rendix-sales / Dance / Dance-events / R3ude-web / SiteStudio など。
リポジトリ名の正式名称・接尾辞は [repository-naming.md](repository-naming.md) を確認してください。
直接Push・レビューの許可条件は [repository-policy.md](repository-policy.md) で確認してください。
**1つずつ**適用し、動作を確認してから次へ進んでください。

### 1-1. 既存設定との競合を確認する

- 既存の `.github/workflows/` に、ブランチ削除・PR 関連の Workflow が無いか確認する。
- 既存の `CONTRIBUTING.md` / `PULL_REQUEST_TEMPLATE.md` が統合ブランチの禁止事項と矛盾しないか確認する。
  矛盾がある場合は、組織共通ルール（`CONTRIBUTING.md`）を優先し、リポジトリ側の記述を修正する。
- 既存の Git Hooks（Husky 等）の有無を確認する（§3 参照）。

### 1-2. Workflow を配置する

共通リポジトリの `workflow-templates/` から `branch-governance.yml`、`review-assignment.yml`、`branch-cleanup.yml` を対象リポジトリの `.github/workflows/` に配置し、既存Workflowと競合しないようにPRで統合します。CleanupはDry Runを維持します。共通Workflowが参照先に存在し、テスト済みであることを事前確認してください。

**注意:** Workflow Template は「新規リポジトリの作成時に選択できる雛形」であり、既存リポジトリへ自動適用されません。既存リポジトリには上記のとおりファイルを配置する必要があります。

配置する Workflow は呼び出しのみの最小構成です。判定ロジックを各リポジトリへコピーしないでください。デフォルトブランチだけでなく、既存の各統合ブランチにも同じ3ファイルを反映してください（Pushやbase側のイベントで必要）。不要な統合ブランチは新設せず、既存の別ブランチに展開する際はアプリ本体を混ぜず、各対象ブランチをbaseにしたWorkflowのみのPRを使用します。

### 1-3. Actions の設定を確認する

- Settings → Actions → General で、Actions が許可されていること。
- Reusable Workflow を呼び出すため、`GOATech-JP/.github` が参照可能であること（Public のため通常は追加設定不要）。
- Workflow permissions は既定の「Read repository contents」のままで構いません。呼び出し元で必要最小限の権限を宣言し、Organizationの設定がそれを許可することを確認します。
- 自動指定先・直接Push許可者に対象リポジトリのWrite以上の権限が付与されていること。外部協力者の権限は必要なリポジトリに限定する。

#### Publicリポジトリのイベントポリシー

GitHubはPublicリポジトリの `pull_request_target` を既定でブロックする。現在PublicのGOATech-JP/.github では、Reviewer AssignmentとBranch Cleanupを起動するため、管理者がActionsのイベントポリシーを設定する必要がある。

- 対象リポジトリの **Settings → Actions → Policies**（組織レベルの場合は現在Publicの .github のみに対象を絞る）。
- ポリシー名: `trusted-metadata-workflows`、Enforcement: Active。
- 対象Workflowを次の2ファイルのみに限定する。
  - `.github/workflows/review-assignment.yml`
  - `.github/workflows/branch-cleanup.yml`
- Restrict eventsで `pull_request_target` を許可する。他のWorkflow・リポジトリへ一律に許可を広げない。既存の上位ポリシーとの競合を確認する。
- 両WorkflowはPRのコードをcheckout/実行せず、信頼済み共通Workflowと必要最小限の権限のみを使う。Forkの未信頼コード取得を許可する設定には変更しない。
- Policy insightsとWorkflow実行結果を確認し、意図しないWorkflowが対象になっていないことを確認する。Privateリポジトリには既定のPublic向けブロックは適用されない。

公式手順: [Governing execution of GitHub Actions workflows](https://docs.github.com/en/actions/how-tos/administer/control-workflow-execution) / [Securely using pull_request_target](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target)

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

- 再実行しても安全です（共通管理下のHookとポリシーを更新します）。
- §2-3 のGitHubログイン名を対象リポジトリで設定してください。
- 既存の `pre-push` は削除されず、`pre-push.local` に退避され、ルールチェック後に実行されます。
- 出力に「中止」と表示された場合は §3 を参照してください。

### 1-5. Public リポジトリで Rulesets を併用する場合

現時点でPublicの .github では、GitHub上のSettings → Rules → Rulesetsにて、次を確認・設定します。

1. 統合ブランチの削除・非Fast-forward更新を禁止するRulesetを用意する。直接Push許可者もbypassしない設定とする。
2. .github mainのPRルールは、藤城のみ直接Push可能となる最小範囲のbypassを設定する。藤城が作成したPRはレビュアー指定・承認を任意とし、それ以外のPRは1名以上の指定と承認を必須とする。藤城以外のPRを藤城がbypassでマージできる場合も、必須レビュー条件を確認する。
3. 承認済みPRの更新時は承認の失効を確認する。最初にWorkflowが正常動作しstatus checkの名称が確定したことを確認してから、必要なチェックを管理者が必須化する。旧Rulesetとの競合・広すぎるbypassを確認し、想定外のロックアウトを避ける。

PrivateリポジトリではGitHub Freeの制約に従い、HookとActionsで運用する。GOATech-webもPrivate化後は同様であり、既存Rulesetsが強制されることを前提にしない。GOATech-web mainの指名承認要件は維持し、人間がBranch Governanceの成功を確認してからマージする。GitHub Team等への移行時はPrivateにもRulesetsと必要なチェックを適用し、個別ルールに沿ったbypass範囲を確認する。アクセス権・Rulesetsの変更は管理者が別途実施する。

## 2. 新規リポジトリ作成時の手順

1. [repository-naming.md](repository-naming.md) を参照し、正式名称、用途、接尾辞、リポジトリ分割方針を確認する。
2. 命名規則に従ってリポジトリ名を決定し、GitHub で新規リポジトリを原則Privateで作成する。
3. デフォルトブランチ方針（§2-2）を確認し、リポジトリ作成時に適切なブランチを選択する。
4. リポジトリ別ルールを決定し、共通ポリシー・規約・生成済みRunner条件・テストを同時更新する（`python3 scripts/branch-governance/generate_runner_gates.py`）。
5. §1-2に従って各Workflowを配置する。
6. 必要な統合ブランチだけを作成する。個別定義がない統合ブランチは直接Push禁止なので、初回作成は管理者が事前に手順を調整する。
7. 全開発者が §1-4 と §2-3 のHook導入・ログイン設定を行う。
8. リポジトリ固有の規約との整合性、アクセス権、§4のチェックリストを確認する。

## 2-2. デフォルトブランチの方針・変更手順

### 方針

- `.github`、`GOATech`、`Rendix-sales`、`Dance`、`Dance-events` は `main` をデフォルトブランチとします。
- `GOATech-web`、`Rendix`、`SiteStudio`、`R3ude-web` は `develop` を使用します。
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

## 2-3. Git Hookのユーザー設定

対象リポジトリごとに、GitHub上で使用する本人のログイン名を設定します。

```sh
git config --local branch-governance.github-login 自分のGitHubログイン名
```

旧バージョンの設定を使用していた場合は解除してください。

```sh
git config --local --unset branch-governance.allow-main-direct-push
```

- Hookは実際のPush先URLと共通ポリシーを使用し、ログイン名に応じて通常Pushの許可を判定します。
- ローカル設定は本人の認証ではありません。ActionsはGitHubイベント上の実行者IDとポリシーを照合します。
- この設定で統合ブランチの削除・非Fast-forward Pushを許可することはありません。
- Hookを再導入するまで旧ルールが残るため、共通ポリシー更新時は再導入を周知します。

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
4. テスト用リポジトリで、マージ済み作業ブランチ、保護ブランチ、デフォルトブランチ、未マージClose、Fork由来、更新済みブランチ、別のOpen PRのマージ元・マージ先として使用中のブランチを含むケースを確認する。Job Summaryで削除候補と実行されたジョブのスキップ理由を確認する。Runner起動前に対象外と判定されたジョブはSkippedとなり、Job Summaryは出力されない。
5. 条件とSummaryを確認し、テスト用リポジトリで十分検証した後にのみ、既存の各統合ブランチにある呼び出し元の `dry_run: false` をPRで反映する。共通Reusable Workflowの既定値と新規導入用テンプレートは `true` のままにする。複数の統合ブランチ間で別々に同じコミットを作るより、mainの変更を安全に取り込める場合はmainからdevelopへマージコミットで同期する。
6. 有効化後は、通常のPRマージに伴って成功・スキップ・失敗の理由がJob Summaryへ記録されることを確認する。過去にマージされたブランチを一括削除しない。緊急停止時は該当する呼び出し元を `dry_run: true` に戻す。統合ブランチ・デフォルトブランチの保護とGitHub標準の自動削除無効化は維持する。

テンプレートは`pull_request_target`のCloseイベントを使います。権限の強いイベントであるため、呼び出しWorkflowとReusable Workflowは信頼済みコードのみを実行し、PR側のコードをcheckout・実行しない構成を維持してください。Git削除エラーや判定不能の場合は削除せず、理由をSummaryへ記録します。

削除は最新SHAを指定した`git push --force-with-lease`で行います。確認後にブランチが更新されていればGit側が削除を拒否します。本番リポジトリで削除テストを実施してはいけません。

## 3. 既存の Hook 管理ツールとの併用

### 既存の pre-push がある場合

`setup-hooks` は既存の `pre-push` を `pre-push.local` に退避し、本フックのチェック後に連携実行します。
退避先に既存のフックが残るため、既存の動作は維持されます。

### `core.hooksPath` を使う場合（Husky 等）

Husky v9（`core.hooksPath=.husky/_`）では、組織共通の連携Hookを対象リポジトリの `.husky/pre-push` にGit管理下で配置します。`.husky/_` はHuskyが再生成するため変更しません。

- 既存のpre-push処理がない場合は [hooks/husky-pre-push](../hooks/husky-pre-push) を使用します。
- GOATech-webのようにGit LFSのpre-pushがある場合は [hooks/husky-pre-push-lfs](../hooks/husky-pre-push-lfs) を使用し、標準入力を両処理に渡します。その他の既存処理がある場合は別途確認して統合してください。
- `setup-hooks` はGit共通ディレクトリの `goatech-governance/` に共通Hookとポリシーを配置します。通常Hookの導入時にも同じ配置先にコピーします。グローバル設定・Huskyファイルは変更しません。
- Husky有効時に現在のブランチが連携Hookを含まない場合は、中止（終了コード2）を表示します。連携Hookを含むブランチを取り込み、再実行してください。worktreeは共通配置先とローカルGit設定を共有しますが、各worktreeのブランチに連携Hookが必要です。
- 連携Hookは共通Hookが未導入の場合に警告します。その場合は従来のHook処理（Git LFS等）を継続するため、ブランチルールのローカル判定は未適用です。全メンバーが導入を完了し、実行結果を確認してください。
- Husky以外の `core.hooksPath` が設定されている場合は中止します。既存設定を削除・上書きせず管理者と調整してください。
- 連携後は、§5 の動作確認を必ず行ってください。

## 4. 適用後の確認チェックリスト

- [ ] 共通ポリシー・ドキュメント・生成済みRunner条件・テストが一致している
- [ ] 対象外のPR・レビュー・未マージCloseでRunnerが起動しないことを確認した（Skipped）
- [ ] 共通Workflowの実イベント動作をテスト用リポジトリで検証済み
- [ ] 呼び出し用3Workflowが対象のデフォルトブランチとすべての既存統合ブランチに反映済み
- [ ] 公開設定・アクセス権・外部デプロイ連携を確認済み
- [ ] 自動指定対象者がWrite以上を持ち、PR作成者別の自動指定が動作する
- [ ] レビュアー指定・承認の不足、旧headの承認、免除、GOATech-web mainの両名承認などが正しく判定される
- [ ] 各開発者が最新Hookを導入し、ログイン名を設定した
- [ ] 許可・禁止された通常Push、統合ブランチ保護をテストで確認した
- [ ] PublicのRulesetsと必須チェックが意図どおりで、Privateの制約をメンバーが理解している
- [ ] Branch CleanupはDry Runから検証し、安全確認後にだけ有効化した
- [ ] 管理者・メンバーへの運用ルール周知が完了した

## 5. 動作確認の方法

本番リポジトリの統合ブランチに対して禁止操作を試さないでください。フェイクAPIおよび一時Gitリポジトリのテストは [branch-governance.md](branch-governance.md#8-テスト) を参照します。

実環境の確認は隔離されたテスト用リポジトリで、対象のルールをテスト参照に限定して検証してください。自動指定の権限、複数レビュアー・承認、免除、Push経路、Reviewイベント、Dry Runを確認し、テスト用の設定を本番ポリシーへ混入させないこと。

## 6. Workflow の参照バージョン

テンプレートは `@main` を参照します。固定したい場合は `uses:` をタグまたはコミットSHAに変更してください。
現在の共通Workflowを変更する際は、まずPR・ローカルテスト・隔離環境で確認します。共通mainへ反映後に他リポジトリの呼び出し用Workflowを順次展開します。
