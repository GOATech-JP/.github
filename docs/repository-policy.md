# リポジトリ別ブランチ運用規約

GOATech-JPのリポジトリ別ルールを定義する。機械判定の共通設定は [branch-governance-policy.txt](../hooks/branch-governance-policy.txt)、実装・適用手順は [branch-governance.md](branch-governance.md) / [repository-setup.md](repository-setup.md) を参照する。変更時はこの表・共通設定・テストを同時に更新する。

## 担当者

| 担当者 | GitHubアカウント |
|---|---|
| 藤城 | `ryu1998` |
| 山田 | `ririkayamada` |
| 上田 | `YusoUeda` |
| 大森 | `Minimori-Marantaro` |

## 公開設定・デフォルトブランチ

| リポジトリ | 公開設定 | デフォルト |
|---|---|---|
| .github | Public | main |
| GOATech | Private | main |
| GOATech-web | Private | develop |
| Rendix | Private | develop |
| Rendix-sales | Private | main |
| SiteStudio | Private | develop |
| R3ude-web | Private | develop |
| Dance | Private | main |
| Dance-events | Private | main |

- Organization共通設定と公開プロフィールを管理する .github のみPublicとし、機密情報・認証情報・社内限定情報を置かない。
- 会社・製品・営業・イベント管理およびWebサイトのソースコードは原則Privateとする。公開Webサイトであってもソースコードの公開を前提としない。
- 新規リポジトリは原則Privateで作成する。例外の公開はOrganization管理者が内容・履歴・公開目的を確認し承認する。
- 公開設定の変更前にGitHub Actions、Rulesets、GitHub Pages、デプロイ連携、アクセス権、既存の公開Fork・情報への影響を確認する。

## 個別ルール

直接Pushの許可は、通常のFast-forward Pushのみに適用する。GitHub上でWrite以上の権限が必要であり、このルールがアクセス権を付与することはない。
PRの例外はPR作成者に対するレビュー条件の免除であり、直接Push権限とは別に扱う。

| リポジトリ | 対象ブランチ | 直接Push許可 | レビュアー指定・承認 | 自動指定 |
|---|---|---|---|---|
| .github | main | 藤城 | 藤城は任意、その他1名以上 | 藤城以外→藤城 |
| GOATech | main | 藤城 | 藤城は任意、その他1名以上 | 藤城以外→藤城 |
| GOATech-web | main | 不可 | 藤城・山田は相手1名、その他は藤城・山田の両名 | 藤城→山田、山田→藤城、その他→藤城・山田 |
| GOATech-web | develop | 藤城・山田 | 任意 | なし |
| Rendix | main | 不可 | 全員1名以上 | 藤城→山田、それ以外→藤城 |
| Rendix | staging | 不可 | 全員1名以上 | 藤城→山田、それ以外→藤城 |
| Rendix | develop | 藤城 | 任意 | なし |
| Rendix | change-requests | 全メンバー | 任意 | なし |
| Rendix-sales | main | 藤城・山田 | 全員1名以上 | 山田→藤城、それ以外→山田 |
| SiteStudio | main | 不可 | 藤城は任意、その他1名以上 | 藤城以外→藤城 |
| SiteStudio | develop | 藤城 | 藤城は任意、その他1名以上 | 藤城以外→藤城 |
| R3ude-web | main | 不可 | 全員1名以上 | 上田→大森、それ以外→上田 |
| R3ude-web | develop | 上田 | 任意 | なし |
| Dance | main | 上田 | 上田は任意、その他1名以上 | 上田以外→上田 |
| Dance-events | main | 藤城・上田 | 藤城・上田は任意、その他1名以上 | 藤城・上田以外→上田 |

- 1名以上とは、レビュアー指定・レビュー承認それぞれ1名以上を意味する。本人による承認は数えない。
- GOATech-webのmainでは、表で指定された担当者本人の承認が必要。他のメンバーの承認で置き換えない。
- その他の必須レビューでは、Write以上を持つ指定済み・レビュー履歴のある担当者の有効な承認を数える。
- 自動指定は既存の手動指定を削除しない。既に指定済みまたはレビュー履歴にある担当者は再指定しない。免除対象と任意レビューの行では自動指定しない。
- 承認は最新のPR headに対する有効な承認のみを数える。変更要求が残っている場合は必須レビューのチェックを失敗とする。

## 全リポジトリ共通

- main / develop / staging / change-requests は統合ブランチとして、削除・非Fast-forward Pushを禁止する。
- 本表にない統合ブランチは予約扱いとし、直接Pushは禁止、PRのレビューは任意、レビュアー自動指定はなしとする。不要なブランチは新設しない。
- 作業ブランチには共通の直接Push・レビュー制限を設けない。マージ後の条件付き自動削除対象とする。
- GitHub標準の自動削除は無効とし、Branch Cleanupの安全条件を満たす場合のみ削除する。初期適用はDry Runで行う。

## 強制範囲

本規約は公開されている .github リポジトリで管理する。GitHub Freeでは .github のRulesetsと必要なステータスチェックによるサーバー側の強制が可能だが、他の8リポジトリはPrivateのため、Git Hooksの事前拒否とActionsの違反検知を併用する運用上のルールとなる。Hookの未導入・回避は可能であり、Actionsによる失敗だけでは直接Push・マージを阻止・取り消せない。必須レビューがある場合、最新headに対するレビューとチェックの成功を確認してからマージする。GOATech-webの指名承認条件も変更しない。GitHub Team等へ移行する際にPrivateのサーバー側保護を適用する。

Rulesetsで直接Push例外を許す場合、同じRuleset内のPR・承認要件もbypassされ得るため、削除・更新履歴保護はbypassなしの別Rulesetに分離する。例外利用者もPR経由で変更する際は本表に従うこと。詳細は [repository-setup.md](repository-setup.md) を参照する。
