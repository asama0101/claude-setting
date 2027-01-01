# claude-setting

Claude Code の作業ルールと安全のための設定を、自分のパソコンに入れる一式。Windows で Claude Code を使う人向け。

## 機能

- **作業ルール:** Claude に守らせる進め方（`global-CLAUDE.md`・`rules/`・`reference/`）。
- **確認の追加:** ファイルを消す・戻せない操作の前に、確認を出す。
- **Git の流れの見守り:** 作業用のブランチを切り、PR を経てマージする順を守らせる。マージは、必ず自分で行う。
- **通知:** 確認や質問が来たとき、画面の隅に知らせる。

## 導入方法

必要なもの: Windows 11、Claude Code、[Git](https://git-scm.com/)、[Python](https://www.python.org/)。ネットワークは、最初の取得のときだけ要る。

1. フォルダを取得する。PowerShell で、次を実行する。

   ```powershell
   git clone https://github.com/asama0101/claude-setting.git
   ```

2. 取得したフォルダ `claude-setting` で、Claude Code を開く。
3. 入力欄に、次を入力する。

   ```
   /install
   ```

あとは、Claude の案内に従う。途中で、既定のモデル・Claude Code 本体の自動更新・権限モード・スマホ連携を聞かれ、選んだ値で上書きする。入れる前に、上書きされるものを見せ、「はい」と答えるまで何も変えない。終わったら、Claude Code を開き直す。

> **警告:** 入れると、`~/.claude` の同名の設定が上書きされ、戻せない。残したい設定があれば、案内の途中で伝えるか、先に別の場所へ写す。使うプラグインの一覧と入手先（`enabledPlugins`・`extraKnownMarketplaces`）は、そのまま残る。

外部のスキルやプラグインは、このリポジトリに含めていない。下の「おすすめの外部スキル・プラグイン」から、自分で選んで入れる。

## 使い方

導入後は、普段どおり Claude Code を使う。変わるのは次の点。

- 作業用のブランチを作らずに、ファイルを編集しようとすると、ブランチを切るかを聞かれる。
- プロジェクトとスクラッチパッド（Claude の一時作業フォルダ）の外のファイルを、Claude は削除できない。スクリプトの中での削除は防げない。
- `mv`・`cp` で、Git で戻せないファイルを上書きしそうなとき、または行き先を判定できないときは、確認が出る。`>` やスクリプトの中での上書きは防げない。
- コミットしていない変更を消す操作（`git reset --hard` など）の前に、確認が出る。
- `gh pr merge`（PR のマージ）は、Claude には実行できない。自分で、PR の画面から行う。
- グラフ（タスクの順番と完了条件の表）のない実装計画を、Claude が `docs/plans/` に新しく作ろうとすると、拒否される。

### おすすめの外部スキル・プラグイン

どれも必須ではない。当てはまる場面のものだけを選び、入れる入力を Claude Code の入力欄に 1 行ずつ打つ。

#### 機能を作る・不具合を直す: superpowers

```
/plugin install superpowers@claude-plugins-official
```

「〜を作りたい」と頼むと、場面に合うスキルが選ばれる。設計の確認、テスト、原因調査の手順を踏む。

#### コードを小さく保つ: ponytail

```
/plugin marketplace add DietrichGebert/ponytail
```

```
/plugin install ponytail@ponytail
```

「ponytail で直して」と頼む。見直しは `/ponytail:ponytail-review`。作り込みすぎを減らし、変更を小さくする。

#### 画面や Web ページを作る: frontend-design

```
/plugin install frontend-design@claude-plugins-official
```

「〜の画面を作って」と頼む。ありきたりでない見た目になる。

#### Claude への指示を育てる: claude-md-management

```
/plugin install claude-md-management@claude-plugins-official
```

作業の終わりに `/claude-md-management:revise-claude-md`、`CLAUDE.md` が古くなったら「CLAUDE.md を点検して」と頼む。学んだことが残り、次の回の指示が正確になる。

## 設定

設定の中身は、`settings.json` にある。作者個人の好みに合わせてあるので、自分に合わせて変える。

| 項目 | 内容 |
|---|---|
| `permissions.allow` | 確認なしで実行するコマンド |
| `permissions.deny` | 読み書きを禁じるパス（`.env`・`.ssh` など）と、`sudo`、`gh api` での PR のマージ |
| `permissions.ask` | 確認を出すコマンド（10 件） |
| `language`・`theme` | 応答の言語（日本語）、配色 |
| `autoUpdatesChannel` | Claude Code 本体の更新（安定版） |
| `permissions.defaultMode` | 起動時の権限モード（`auto`） |
| `remoteControlAtStartup` | 全セッションで、スマホやブラウザからのリモート操作につなぐ（無効） |
| `inputNeededNotifEnabled`・`agentPushNotifEnabled` | スマホへの通知。確認待ちのとき・Claude が必要と判断したとき（どちらも無効）。リモート操作の接続中だけ届く |

## 困ったとき

| 症状 | 対処 |
|---|---|
| `/install` が出ない | `claude-setting` のフォルダで Claude Code を開いているかを確かめる |
| ブランチの確認が出ない | `py --version`（なければ `python --version`）で Python が入っているかを確かめる。入っていなければ、公式サイトから入れる |

## ライセンス

このリポジトリ自体のライセンスは未設定である。再配布や改変の可否は、作者に確認する。
