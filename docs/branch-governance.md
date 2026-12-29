# ブランチ管理ルール

[リポジトリ別ブランチ運用規約](repository-policy.md) が各リポジトリのルールを定義する。以下はその実装、制御範囲、メンテナンスの説明。

## 1. 共通ポリシー

- main / develop / staging / change-requests の削除・非Fast-forward Pushは禁止。
- 直接Push・PR条件・自動指定をリポジトリ、対象ブランチ、PR作成者別に決定する。
- [hooks/branch-governance-policy.txt](../hooks/branch-governance-policy.txt) はv2形式の共通設定。ユーザーを数値IDとログイン名で定義し、各ブランチの直接Push許可、最少レビュアー数・承認数、PR免除者、自動指定先、承認方式を定義する。
- `all-routed` は自動指定された担当者全員の指定・承認を要求する（GOATech-web main）。`any` は必要人数の有効な承認を要求する。
- 統合ブランチに個別ルールがない場合は、直接Push禁止・レビュー任意・自動指定なし。作業ブランチは自由。

## 2. 強制制御と違反検知

| 方法 | 用途 | 制約 |
|---|---|---|
| GitHub Rulesets | サーバー側のPush、削除、PR条件の強制 | GitHub FreeのPrivateリポジトリでは強制不可 |
| Git Hooks | ローカルで通常Push許可者、削除・非Fast-forward Pushの判定 | 認証ユーザーは確認不能。未導入・回避が可能 |
| Branch Governance | GitHub上での違反検知 | Required status checkとして設定しない限り、失敗してもマージを阻止できない。Push後の復旧は行わない |
| Reviewer Assignment | レビュアーの自動指定 | 指定先にWrite以上の権限が必要。失敗やAPI制限はSummaryで確認する |

PublicのRulesetsは [適用手順](repository-setup.md) に従って設定する。直接Push例外の利用者がbypassできる範囲に注意する。

## 3. GitHub Actions の判定仕様

- Branch Governanceは読み取り専用権限を使用し、PR作成・更新・レビューイベント・マージ・Push・削除を検知する。
- PRの最新メタデータとレビュー履歴をAPIから取得する。Write以上、本人でない、最新head SHAの有効な承認のみを数え、取消・古い承認・変更要求を考慮する。必須レビューのあるPRで変更要求が残る場合は不合格とする。
- レビュアー指定数は最新の要求一覧とレビュー履歴から数える。指定された担当者の承認が必須の場合は数値ユーザーIDも照合する。
- レビュー任意のPRや免除対象のPRにはレビュー必須条件を適用しない。Draft PRはレビュー要求を保留する。
- 統合ブランチの削除、非Fast-forward Pushは許可例外より先に判定する。許可された通常Pushの実行者はイベントの数値ユーザーIDで確認する。
- PR経由のPushは、コミットとマージ済みPRの関連情報を用いて判断する。同一コミットが複数の統合ブランチのPRで使われ、APIが最初の関連PRしか返さない場合は、Pushに含まれる対象ブランチの正確なマージコミットSHAと、そのPRのコミット一覧を照合する。対象外のコミットは違反として扱う。APIの制約、大量Push、曖昧な関連付け等により完全な本人認証・マージ経路の保証はできないため、検知をサーバー強制とみなさない。
- ルール違反・API取得不能はチェック結果とJob Summaryで確認する。修正後のレビューイベントなどで再判定する。

### Runner起動前の実行条件（利用枠の節約）

共通Reusable Workflowのジョブ単位の条件を使い、実行対象外の場合はRunnerを割り当てない。対象ブランチ・PR作成者の条件は共通ポリシーから生成する。

- Branch Governance: レビュー任意・免除されたPR、非統合ブランチへのPR、Draft、未マージClose、対象外の削除イベントはジョブをスキップする。必須レビューのPRはタイトルや説明の編集でもチェックを行う（スキップされたジョブで以前の失敗を置き換えないため）。
- Reviewer Assignment: 自動指定対象外・免除・Draft・通常のタイトルや説明の編集ではジョブをスキップする。マージ先変更・Ready for review・再開時の自動指定は維持する。
- Branch Cleanup: 未マージClose、Fork由来、統合ブランチからのPRはジョブをスキップする。削除候補の場合は従来の最新SHA・Open PR・デフォルトブランチ再確認・Dry Runを維持する。
- 統合ブランチへのPush・削除とレビュー必須PRのチェックは引き続き実行する。対象外のジョブはActions上でSkippedとなりJob Summaryは出力されない。
- 共通ポリシーの変更時は次のコマンドで実行条件を再生成する。テストで設定と生成結果の一致を確認する。

```sh
python3 scripts/branch-governance/generate_runner_gates.py
python3 scripts/branch-governance/generate_runner_gates.py --check
```

## 4. レビュアー自動指定

Reviewer Assignmentは `pull_request_target` の作成・再開・編集・Ready for reviewを契機に、最新の信頼済みPRメタデータによって自動指定先を決定する。必要な担当者のアカウントID・Write以上の権限を確認し、未指定かつレビュー履歴のない担当者を追加する。既存の手動指定を削除せず、Draft・Close・免除対象・自動指定なしのPRはスキップする。

このWorkflowは `pull-requests: write` / `contents: read` を使用する。PR側のコード・設定をcheckoutまたは実行せず、共通リポジトリの信頼済み Workflow SHA のみをcheckoutする。Branch Governanceの読み取り専用権限とは分離する。GITHUB_TOKENによるレビュアー追加は別Workflowの起動を保証しないため、最終的に人間によるレビュー・必要な再チェックを確認する。

Publicリポジトリでは既定のActionsイベントポリシーで `pull_request_target` がブロックされるため、必要な2つのWorkflowのみに限定した許可が必要。 [repository-setup.md](repository-setup.md#publicリポジトリのイベントポリシー) を参照する。

## 5. Git Hooks（pre-push）

手順は [repository-setup.md](repository-setup.md) を参照。実際のPush先URLでリポジトリを特定し、統合ブランチの削除・非Fast-forward Pushを拒否する。許可ユーザー別の通常Pushはローカルの `branch-governance.github-login` 設定を参照する。旧 `allow-main-direct-push` 設定は判定に使用しない。GitHub認証の代替ではない。

既存のフックは退避して連携実行する。`core.hooksPath` が設定されている場合は手動連携が必要。

## 6. GitHub Freeの制約・Rulesets

- .github以外はPrivateとする。PrivateではActions・Hook・運用で違反を検知し、管理者が対応する。Actionsが利用制限中の場合は自動指定や違反検知が停止するため、手動確認する。
- Publicでは削除・非Fast-forward Push禁止を例外なしで保護する。PR・直接PushのRulesetとは分離する。
- 直接Pushを許可するユーザーのbypassは、専用の最小範囲のチーム等で設定し、広いロールを無条件に許可しない。bypassによりPR承認も回避できる場合があるため、PRを利用する際は本規約を遵守する。
- GOATech-webはPrivateのため、mainの作成者別・指名承認要件はBranch Governanceと手動のマージ前確認で運用する。GitHub Team等で強制可能になった際は、ネイティブのレビュー人数を最低1名とし、Branch Governanceのstatus checkを必須化して指名承認を補う。
- GitHub Team移行時はPrivateも強制可能な設定へ移行し、ルールの整合性と例外範囲を確認する。

## 7. メンテナンス

- ポリシーの変更は共通設定・[規約](repository-policy.md)・生成済みRunner条件・テストを同時更新し、PRで確認する。
- 呼び出し元は `@main` を参照するため、共通Workflowのmainマージ後、次回実行から変更が適用される。新規イベントや新規Workflowは呼び出し元の更新も必要。
- 影響が大きい変更はテスト用リポジトリで確認してから展開する。参照を固定したい場合はタグやコミットSHAを使用する。
- Hookは各開発者が共通リポジトリを更新し `scripts/setup-hooks.*` を再実行する。旧Hookは再導入まで古いルールを判定する。
- API判定の失敗、GitHub Actionsの利用制限、アクセス権変更に注意する。

## 8. テスト

```sh
python3 scripts/branch-governance/generate_runner_gates.py --check
python3 -m unittest discover -s tests/branch-governance -v
sh tests/branch-governance/test_pre_push.sh
python3 -m unittest discover -s tests/branch-cleanup -v
```

APIテストはフェイク、Hookテストは一時Gitリポジトリを用いる。実際のイベント、権限、自動指定・承認判定はテスト用リポジトリで確認してから展開する。本番の統合ブランチに対し禁止操作を試さない。

## 9. マージ後の作業ブランチ自動削除

PRマージ後の条件付き削除はBranch Governanceとは分離した [reusable-branch-cleanup.yml](../.github/workflows/reusable-branch-cleanup.yml) で実行します。初期導入時は [workflow-templates/branch-cleanup.yml](../workflow-templates/branch-cleanup.yml) の `dry_run: true` を維持してください。

- 削除対象は、同一リポジトリ内でマージされたPRの作業ブランチです。
- 統合ブランチ4種類とリポジトリのデフォルトブランチは削除しません。
- マージ時点からブランチSHAが変わっている場合、別のOpen PRのマージ元またはマージ先に使われている場合、または判定できない場合は削除しません。
- 削除直前にデフォルトブランチ、Open PR、ブランチSHAを再確認します。Gitの`--force-with-lease=<ref>:<expected-sha>`でリモートの現在SHAが期待値と一致する場合のみ削除します。不一致や削除エラー、Dry Run・スキップ理由はJob Summaryに出力します。
- 呼び出しテンプレートは`pull_request_target`のCloseイベントを使いますが、WorkflowはPR側のコードをcheckout・実行しません。信頼済みReusable Workflowのスクリプトだけを使用し、`contents: write`と`pull-requests: read`を付与します。
- GitHub標準のAutomatically delete head branchesは無効にしてください。標準機能が先に削除すると共通Workflowで安全条件を確認できません。
- Branch Governanceの読み取り専用Workflowおよび権限設定は変更しません。

テストはフェイクAPIとGitコマンドのモックを使用し、実際のブランチは削除しません。実環境で有効化する前に、テスト用リポジトリでDry RunのJob Summaryを確認してください。
