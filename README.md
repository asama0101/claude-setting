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

あとは、Claude の案内に従う。入れる前に、上書きされるものを見せ、「はい」と答えるまで何も変えない。終わったら、Claude Code を開き直す。

> **警告:** 入れると、`~/.claude` の同名の設定が上書きされ、戻せない。残したい設定があれば、案内の途中で伝えるか、先に別の場所へ写す。

外部のスキルやプラグインは、このリポジトリに含めていない。下の「おすすめの外部スキル・プラグイン」から、自分で選んで入れる。

## 使い方

導入後は、普段どおり Claude Code を使う。変わるのは次の点。

- 作業用のブランチを作らずに、ファイルを編集しようとすると、ブランチを切るかを聞かれる。
- ファイルの削除など、戻せない操作の前に、確認が出る。
- `gh pr merge`（PR のマージ）は、Claude には実行できない。自分で、PR の画面から行う。

### おすすめの外部スキル・プラグイン

どれも必須ではない。入れるときは、Claude Code の入力欄に、次の行を 1 行ずつ打つ。

| 名前 | 入れる入力 |
|---|---|
| ponytail | `/plugin marketplace add DietrichGebert/ponytail` のあと、`/plugin install ponytail@ponytail` |
| superpowers | `/plugin install superpowers@claude-plugins-official` |
| frontend-design | `/plugin install frontend-design@claude-plugins-official` |
| claude-md-management | `/plugin install claude-md-management@claude-plugins-official` |
| grill-me | `/plugin install mattpocock-skills@claude-plugins-official`（ほかのスキルもまとめて入る） |

| 名前 | 使うタイミング | 使い方 | 期待できる効果 |
|---|---|---|---|
| ponytail | コードを作る・直す・見直すとき | 「ponytail で直して」と頼む。見直しは `/ponytail:ponytail-review` | 作り込みすぎを減らし、変更を小さくする |
| superpowers | 機能を作り始めるとき、不具合を直すとき | 「〜を作りたい」と頼むと、場面に合うスキルが選ばれる | 設計の確認、テスト、原因調査の手順を踏む |
| frontend-design | 画面や Web ページを作るとき | 「〜の画面を作って」と頼む | ありきたりでない見た目になる |
| claude-md-management | 作業の終わり、`CLAUDE.md` が古くなったとき | `/claude-md-management:revise-claude-md`。点検は「CLAUDE.md を点検して」 | 学んだことが残り、次の回の指示が正確になる |
| grill-me | 作る前に、計画や設計を固めたいとき | `/mattpocock-skills:grill-me` のあと、質問に答える | 決め忘れや思い込みが、作る前に見つかる |

## 設定

設定の中身は、`settings.json` にある。作者個人の好みに合わせてあるので、自分に合わせて変える。

| 項目 | 内容 |
|---|---|
| `permissions.allow` | 確認なしで実行するコマンド |
| `permissions.deny` | 読み書きを禁じるパス（`.env`・`.ssh` など）と、`sudo` |
| `permissions.ask` | 確認を出すコマンド（11 件） |
| `language`・`model`・`theme` | 応答の言語（日本語）、既定のモデル、配色 |

## 困ったとき

| 症状 | 対処 |
|---|---|
| `/install` が出ない | `claude-setting` のフォルダで Claude Code を開いているかを確かめる |
| ブランチの確認が出ない | `py --version` で Python が入っているかを確かめる。入っていなければ、公式サイトから入れる |

## ライセンス

このリポジトリ自体のライセンスは未設定である。再配布や改変の可否は、作者に確認する。
