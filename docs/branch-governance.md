# ブランチ管理ルール

GOATech-JP Organization 共通のブランチ管理ルールです。
適用方法は [repository-setup.md](repository-setup.md) を参照してください。

## 1. ルール一覧

統合ブランチは `develop` / `change-requests` / `staging` / `main` の4つです。
PR に関するルールは、マージ先（base branch）が統合ブランチの場合に適用します。

| ルール | develop | change-requests | staging | main | その他 |
|---|---|---|---|---|---|
| ブランチ削除 | 禁止 | 禁止 | 禁止 | 禁止 | 許可 |
| 直接Push | 許可 | 許可 | 禁止 | 原則禁止（事業・資料管理用の例外あり） | 許可 |
| Force Push | 禁止 | 禁止 | 禁止 | 禁止 | 制限なし |
| PR作成時のレビュアー指定 | 1人以上 | 1人以上 | 1人以上 | 1人以上 | 任意 |
| PR経由での変更 | 任意 | 任意 | 必須 | 原則必須（事業・資料管理用の例外あり） | 任意 |

補足:

- レビュアー1人以上の指定を必須とします。Approve の必須化は現時点では要求しません。
- `develop` への変更は PR に限定しません（直接Push可）。
- `GOATech-JP/GOATech`、`GOATech-JP/Rendix-sales`、`GOATech-JP/Dance`、`GOATech-JP/Dance-events` に限り、共通ポリシーに登録されたユーザーIDによる `main` への通常Pushを許可します。ユーザーIDと対象リポジトリは [branch-governance-policy.txt](../hooks/branch-governance-policy.txt) で一元管理します。
- 例外は `main` の通常Pushだけに適用し、`staging` への直接Push、統合ブランチの削除・Force Push、PRのレビュアー指定には適用しません。対象外リポジトリは従来どおりです。
- 統合ブランチの新規作成は不要です。ブランチのマージ元の制限は対象外です。

## 1-1. デフォルトブランチ方針

- 事業・資料管理用の上記4リポジトリは `main` をデフォルトブランチとします。
- アプリケーション開発用リポジトリでは原則 `develop` を使用します。
- 対象外の既存リポジトリのデフォルトブランチは、今回一律に変更しません。
- デフォルトブランチは各リポジトリのGitHub設定で管理します。変更前後の確認手順は [repository-setup.md](repository-setup.md) を参照してください。

## 2. 各ルールの目的

| ルール | 目的 |
|---|---|
| 統合ブランチの削除禁止 | 統合ブランチの消失による作業・履歴の喪失を防ぐ |
| staging / main への直接Push禁止 | 本番相当のブランチへの未レビューの変更を防ぐ（定義された対象への限定例外を除く） |
| Force Push 禁止 | 共有ブランチの履歴書き換えによる他者の作業の消失を防ぐ |
| レビュアー1人以上 | 統合ブランチへの変更に、少なくとも1人の確認者を割り当てる |
| staging / main は PR 経由 | マージ前のレビュー機会を確保する（mainの定義済み例外を除く） |

## 3. 強制制御と違反検知の違い

GitHub Free プランでは、Private リポジトリにブランチ保護（Branch protection / Rulesets）を適用できません。
そのため、本ルールは次の2つの仕組みで運用します。

| 仕組み | 役割 | 防げるもの | 防げないもの |
|---|---|---|---|
| Git Hooks（`pre-push`） | ローカルでの禁止操作を事前に拒否する | 導入済み環境での直接Push・削除・非Fast-forward | `--no-verify`、Hook 未導入環境、Web/API 経由の操作 |
| GitHub Actions（違反検知） | 違反が発生したことを検知し、チェックを失敗させる | Hook を迂回した操作も含め、違反の発生を可視化 | 操作そのものの防止（違反後に検知する） |

**Actions は「防止」ではなく「検知」です。** 違反した Push やマージは実行されてしまい、
Actions は失敗（赤）として違反を報告します。自動 Revert、ブランチの自動復元、PR の自動クローズは行いません。
違反の是正は人が判断して行います。

## 4. 共通 GitHub Actions の判定仕様

呼び出し元は `workflow-templates/branch-governance.yml`、判定本体は `.github/workflows/reusable-branch-governance.yml` と `scripts/branch-governance/check.py` です。
マージ後の作業ブランチ削除は別の [Reusable Workflow](../.github/workflows/reusable-branch-cleanup.yml) と [判定スクリプト](../scripts/branch-cleanup/cleanup.py) で行い、本Workflowの読み取り専用権限は変更しません。

| No. | 検知内容 | 対象 | イベント | 判定方法 |
|---|---|---|---|---|
| 1 | PR作成時のレビュアー未指定 | develop / change-requests / staging / main 宛て | `pull_request` | 最新の `requested_reviewers` / `requested_teams` と、作成者以外のレビュー履歴を API で取得 |
| 2 | レビュアー指定解除後の未指定 | 同上 | `pull_request`（`review_request_removed`） | 同上 |
| 3 | PRを経由しない直接Push | staging / main | `push` | PRへの紐づきを確認。`main` は対象リポジトリ・Pushイベントの`sender.id`・非Force Pushの条件が揃う場合のみ例外 |
| 4 | ブランチ削除 | develop / change-requests / staging / main | `delete` | 統合ブランチの削除イベントを検知 |
| 5 | Force Push | develop / change-requests / staging / main | `push` | ペイロードの `forced` フラグ |

判定の要点:

- **レビュー提出済みは違反としない。** GitHub はレビュー提出後にそのレビュアーを `requested_reviewers` から外すため、レビュー履歴（作成者以外）でも充足とみなします。
- **レビュアーの指定と Approve は区別する。** 必須なのは指定（または提出済みのレビュー）であり、Approve 必須ではありません。
- **Merge Commit / Squash Merge / Rebase Merge のいずれも正規の PR 経由として扱う。** 判定はコミットに紐づくマージ済み PR の有無で行います（マージ方式には依存しません）。
- **直接Push例外はPush実行者で判定する。** `GITHUB_REPOSITORY`、`main`、Pushイベントの`sender.id`が共通ポリシーに一致し、Force Push・削除ではない場合に限ります。コミット作者の名前・メールアドレスは本人確認に使いません。必要情報が欠ける場合は例外を適用しません。
- **例外の適用はJob Summaryへ記録する。** 対象リポジトリ、ブランチ、実行者ID、例外ルールを表示します。
- **混在Pushの扱い。** PR経由のコミットと非経由のコミットが混在する場合、従来どおり対象外リポジトリでは警告（warning）のみです。対象4リポジトリの `main` は実行者IDで例外条件を満たす場合のみ例外とし、それ以外は違反にします。
- **API 取得の失敗は「判定不能」として失敗させる。** 違反ではありませんが、チェックを完了できなかったことを示すため赤にします。再実行で解消することが多いです。
- **削除は `delete` イベントで判定する。** `push` の削除イベントは二重報告を避けるため無視します。`delete` イベントはデフォルトブランチ上のワークフローでのみ起動するため、呼び出し元の定義はデフォルトブランチに必要です。
- **違反時の表示:** Actions の Annotation（対象リポジトリ・ブランチ・操作・理由）と Job Summary に出力します。

## 5. Git Hooks（pre-push）の判定仕様

`hooks/pre-push` は git が標準入力で渡す「リモートの ref 名と SHA」で判定します。
チェックアウト中のローカルブランチ名では判定しません。そのため、refspec 指定や複数 ref の同時 Push も正しく判定されます。

| 操作 | 判定 |
|---|---|
| develop への通常Push | 許可 |
| feature 等（統合ブランチ以外）への Push・削除 | 許可 |
| staging への Push（更新・新規作成） | 拒否 |
| main への Push（更新・新規作成） | 拒否（許可対象リポジトリでローカル設定を有効にした通常Pushのみ許可） |
| develop / change-requests / staging / main の削除 | 拒否 |
| develop / change-requests / staging / main への非 Fast-forward Push | 拒否 |

- 複数 ref を同時に Push した場合、1つでも違反があれば Push 全体を中止します。
- ローカル例外設定は対象リポジトリで `git config --local branch-governance.allow-main-direct-push true` として明示します。導入スクリプトが共通ポリシーをHookと同じhooksディレクトリへ配置し、pre-pushに渡された実際のリモートURLが許可リポジトリであることを確認します。`origin`の設定URLではなく、Push先URL（`pushurl`を含む）を判定します。対象外リポジトリへのPushは拒否します。
- HookはGitHubの認証ユーザーを識別できないため、ローカル設定は事前拒否を緩和するだけです。本人確認を含む最終判定はGitHub Actionsが行います。設定を解除する場合は `git config --local --unset branch-governance.allow-main-direct-push` を実行します。
- ブランチ削除と非Fast-forwardは例外設定より先に拒否します。ローカルHookでForce Pushかどうかを完全には識別できないため、ActionsのPushイベント判定を最終判定とします。
- 既存の pre-push フックは削除しません。導入時に `pre-push.local` へ退避し、本フックのチェック通過後に実行します。
- 導入スクリプト（`scripts/setup-hooks.sh` / `scripts/setup-hooks.ps1`）は再実行可能です。`core.hooksPath` を使う Husky 等の環境では自動導入せず、手順を表示して終了します。
- Hook は Git の標準機能（`.git/hooks`）のみを使い、Windows（Git for Windows）・macOS・Linux で動作します。Hook 自体はリポジトリに含まれないため、導入は各開発者が行います。

## 6. GitHub Free プランの制約

- Private リポジトリでは Branch protection / Rulesets による強制制御が使えません。
- 必須ステータスチェック（Required status checks）として Actions を設定できないため、違反があってもマージ自体は止まりません。
- Actions の失敗では Push・マージを物理的に禁止できません。違反は検知と報告にとどまります。
- Hook は各開発者のローカル環境に依存します。`--no-verify` や Hook 未導入の環境は防止できません。
- GitHub の Web 画面・API からの操作は、Hook では防止できません。

## 7. 将来の Rulesets 移行方針

GitHub Team 等のプランに移行した場合、Rulesets で同等の制御を行えます。今回は設定を変更せず、方針のみを記載します。

### develop

- Restrict deletions
- Block force pushes
- 直接Push は許可（Restrict pushes を有効にしない）

### staging / main

- Restrict deletions
- Block force pushes
- Require a pull request before merging（Require approvals は有効にしない。レビュアー指定とApproveは別の要件のため）

### 併用について

- 公開（Public）リポジトリでは、リポジトリ単位の Rulesets を利用できる場合があります。
  Organization 単位の Rulesets とリポジトリ単位の Rulesets は併用されるため、
  同じ対象ブランチに矛盾する設定を置かないでください（利用可否はプランごとに GitHub の現行仕様を確認してください）。
- Rulesets へ移行しても、Actions の違反検知（レビュアー指定の確認など）は補完として残せます。
- Rulesets に移行した後も、Hook は「PR 経由ではない変更」を早く気づく手段として有効です。

## 8. メンテナンス手順

### ルールを変更する場合

1. 本ドキュメントの表（§1）と [CONTRIBUTING.md](../CONTRIBUTING.md) を先に更新する。
2. `scripts/branch-governance/check.py` の定数（`INTEGRATION_BRANCHES` / `DIRECT_PUSH_FORBIDDEN`）と `hooks/pre-push` の定数（`INTEGRATION_BRANCHES` / `DIRECT_PUSH_FORBIDDEN`）を同じ内容に揃える。例外対象は `hooks/branch-governance-policy.txt` のみで管理し、導入スクリプトがHookの隣へ配置する。
3. テストを実行する（§9）。
4. PR を作成し、レビューを受けて統合する（本リポジトリも統合ブランチ宛てのルールに従う）。

### Reusable Workflow を更新する場合

- 呼び出し元は `@main` を参照しているため、`main` へのマージが即座に全リポジトリへ反映されます。
- 影響が大きい変更は、テスト用リポジトリで動作確認してから統合してください。
- 参照を固定したい場合は、呼び出し元の `uses:` をタグまたはコミット SHA に変更します（セキュリティ上の利点: 上流変更の影響を受けない / 欠点: 各リポジトリの更新作業が必要）。
  現時点では一元管理を優先して `@main` としています。

### Git Hooks を更新する場合

- 各開発者は `scripts/setup-hooks.*` を再実行すると、ルール管理下のフックのみ最新版に更新されます（再実行は安全）。
- 更新を周知してください。古い Hook は更新されるまで古い判定を続けます。

### GitHub Team へ移行する場合

1. プランを変更する（課金・権限変更は管理者が実施）。
2. §7 の方針に従い、対象リポジトリに Rulesets を設定する（Organization 単位またはリポジトリ単位）。
3. Actions の違反検知は補完として残すか、Required status check に設定して必須化する。
4. Hook は引き続き併用する。

## 9. テスト

ローカルで実行できるテストは次のとおりです。

```sh
# 判定ロジック（GitHub API はフェイク）
python -m unittest discover -s tests/branch-governance -v

# pre-push フック（一時的なローカルGitリポジトリで実行。本番リモートには接続しない）
sh tests/branch-governance/test_pre_push.sh

# 条件付きブランチ削除（GitHub API はフェイク。本番リポジトリのブランチは削除しない）
python -m unittest discover -s tests/branch-cleanup -v
```

GitHub Actions 上の動作（実際の PR・Push・削除イベント）は、テスト用リポジトリで確認してください。
本番の統合ブランチを削除したり、禁止操作を本番リポジトリで実行したりしないでください。

## 10. マージ後の作業ブランチ自動削除

PRマージ後の条件付き削除はBranch Governanceとは分離した [reusable-branch-cleanup.yml](../.github/workflows/reusable-branch-cleanup.yml) で実行します。初期導入時は [workflow-templates/branch-cleanup.yml](../workflow-templates/branch-cleanup.yml) の `dry_run: true` を維持してください。

- 削除対象は、同一リポジトリ内でマージされたPRの作業ブランチです。
- 統合ブランチ4種類とリポジトリのデフォルトブランチは削除しません。
- マージ時点からブランチSHAが変わっている場合、別のOpen PRのマージ元またはマージ先に使われている場合、または判定できない場合は削除しません。
- 削除直前にデフォルトブランチ、Open PR、ブランチSHAを再確認します。Gitの`--force-with-lease=<ref>:<expected-sha>`でリモートの現在SHAが期待値と一致する場合のみ削除します。不一致や削除エラー、Dry Run・スキップ理由はJob Summaryに出力します。
- 呼び出しテンプレートは`pull_request_target`のCloseイベントを使いますが、WorkflowはPR側のコードをcheckout・実行しません。信頼済みReusable Workflowのスクリプトだけを使用し、`contents: write`と`pull-requests: read`を付与します。
- GitHub標準のAutomatically delete head branchesは無効にしてください。標準機能が先に削除すると共通Workflowで安全条件を確認できません。
- Branch Governanceの読み取り専用Workflowおよび権限設定は変更しません。

テストはフェイクAPIとGitコマンドのモックを使用し、実際のブランチは削除しません。実環境で有効化する前に、テスト用リポジトリでDry RunのJob Summaryを確認してください。
