# リポジトリへの適用手順

ブランチ管理ルールの内容は [branch-governance.md](branch-governance.md) を参照してください。
本書は既存リポジトリ・新規リポジトリへの適用手順です。

## 前提

- GOATech-JP/.github は Public リポジトリであり、Reusable Workflow は他リポジトリから呼び出せます。
- 呼び出し元のリポジトリは、Actions が有効であること（Organization のポリシーで Actions が制限されていないこと）。
- Actions の利用時間は無料枠を消費します。本チェックは PR・Push・ブランチ削除のたびに実行され、通常は1回数十秒程度です。

## 1. 既存リポジトリへの適用

対象: GOATech / GOATech-web / Rendix / Rendix-sales / R3ude-web / SiteStudio など。
リポジトリ名の正式名称・接尾辞は [repository-naming.md](repository-naming.md) を確認してください。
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
3. 作成時に Workflow Template から **Branch Governance** を選択する（または `.github/workflows/branch-governance.yml` を手動で追加する）。
4. 統合ブランチ（`develop` / `change-requests` / `staging` / `main`）のうち必要なものを作成する。
   **統合ブランチの新規作成は必須ではありません。** 存在しない統合ブランチを無理に作る必要はありません。
   なお、リモートに存在しないブランチを直接作成する操作（`staging` / `main`）は Hook で拒否されます。
5. 開発者全員が §1-4 の Hook を導入する。
6. `CONTRIBUTING.md` を確認し、リポジトリ固有の規約と矛盾がないか確認する。
7. §4 のチェックリストを確認する。

## 2-1. リポジトリ名変更時の確認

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
- [ ] `staging` / `main` へ直接Pushすると拒否される（テスト用リポジトリで確認すること）

## 5. 動作確認の方法（テスト用リポジトリ推奨）

本番リポジトリの統合ブランチに対して禁止操作を試さないでください。確認は次のいずれかで行います。

- ローカルの Hook 動作: `sh tests/branch-governance/test_pre_push.sh`（`.github` リポジトリ内で実行）
- Actions の判定: テスト用リポジトリで、レビュアー無しの PR を `develop` 宛てに作成し、失敗することを確認する
- 誤検知の確認: レビュアーを指定した PR、マージ済みの PR（Merge / Squash / Rebase）が成功することを確認する

## 6. Workflow の参照バージョン

テンプレートは `@main` を参照します。固定したい場合は `uses:` をタグまたはコミット SHA に変更してください。
詳細は [branch-governance.md の §8](branch-governance.md#8-メンテナンス手順) を参照してください。
