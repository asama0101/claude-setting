# スキルとプラグインの規則

入れた人がすぐ使え、更新しても壊れず、Claude が正しく動かせるプラグインにする。スキルだけを作るときも、同じ規則を使う。ただし、プラグインに入れないスキルでは、パスを `${CLAUDE_SKILL_DIR}` で書く。

〔公式〕は、Claude Code の仕様で決まっていること。〔推奨〕は、理由があれば外してよい。ほかは守る。節の番号は、ほかのリポジトリが参照しているので変えない。

## A. 状態・変数・依存

### A1. 状態の置き場〔公式〕
状態（設定や途中経過など、プラグインが覚えておくデータ）は `${CLAUDE_PLUGIN_DATA}` に、成果物は利用者の作業フォルダに置く。`${CLAUDE_PLUGIN_ROOT}` は更新で入れ替わるので、書き込まない。

### A2. 変数の渡し方〔公式〕
上の2つの変数は、Claude が Bash で実行するコマンドには、環境変数として渡らない（Hook・MCP・LSP には渡る）。SKILL.md か agent の本文に書くと実際の場所に置き換わるので、それをスクリプトに引数で渡す。

```text
<起動コマンド> "${CLAUDE_PLUGIN_ROOT}/<スクリプト>" --data "${CLAUDE_PLUGIN_DATA}" <サブコマンド>
```

起動コマンドが見つからないときの案内も、SKILL.md に書く。

### A3. 依存
実行環境と版、外部コマンド、ライブラリ、ネットワークを、README にすべて書く。なければ「なし」と書く。

### A4. `doctor`
依存を満たすかと、今の版を表示する `doctor` サブコマンドを持つ。何も変更しない。表示は `plugin-doctor.md`（同じフォルダ）に従い、呼び出し方を README に書く。

### A5. 導入方法
README に、オンライン（marketplace の登録と install）とオフラインの手順を書く。オフラインは、次の3手順にそろえる。

1. ネットワークのある環境で取得したリポジトリを、媒体で持ち込む。
2. `/plugin marketplace add <持ち込んだリポジトリのパス>` を実行する。
3. `/plugin install <プラグイン名>@<marketplace 名>` を実行する。

## B. SKILL.md と agent

### B1. 名前と説明
`name` は、フォルダ名と同じにする。`description` には、何をするか、使う場面（利用者の言い方で）、使わない場面と代わりのスキルを書く。Claude は、これだけを見て使うかを決める。`when_to_use` と合わせて 1,536 文字で切れる〔公式〕。

### B2. パス
`${CLAUDE_PLUGIN_ROOT}/…` で書く。絶対パス、相対パス、相対リンク、`${CLAUDE_SKILL_DIR}` は使わない。

### B3. 権限〔公式〕
- `allowed-tools` に書いた操作は、ユーザーに確認せずに実行される。だから、特定のスクリプトの、特定のサブコマンドだけを書く。
  - 書いていない操作も、禁止されるわけではない。
  - 例: `Bash(<起動コマンド> "${CLAUDE_PLUGIN_ROOT}/scripts/build" --data "${CLAUDE_PLUGIN_DATA}" build *)`
- 環境への導入、戻せない削除や上書きは、許可に入れず、承認の手順を SKILL.md に書く。
- `$ARGUMENTS` は、Bash の文字列に埋め込まない。別の命令を混ぜられるため。ファイルに書いて、パスを渡す。
- agent の `tools` は、必要なものだけにする。省くと、すべてのツールが使える。プラグインの agent では、`permissionMode`・`hooks`・`mcpServers`・`initialPrompt` は無視される。MCP は `mcp__<server>__*`、プラグインに同梱した MCP は `mcp__plugin_<プラグイン名>_<server>__*` で絞る。

### B4. 自動で起動させないもの〔公式〕
外部への送信、戻せない書き込み、常駐をするスキルには、`disable-model-invocation: true` を付ける。

### B5. 書き方
人が読んで、動きを確かめられるように書く。読めないと、権限が適切かも、不具合の原因も分からない。

- 冒頭に、何ができるかを2〜3行で書く。続けて、用語の表と、手順の一覧（やること、終わりの目印）を置く。
- 手順は `### 手順N: 名前` とし、直後に `目的:` を1行書く。
- コマンドの前に、何を読み、書き、消し、送るかを1行で書く。
- 同じものは同じ言葉で呼び、初めて出る言葉は説明する。
- 1つの決まりは1か所に書き、ほかからは見出し名で参照する。

### B6. 長さ
本文は 500 行〔公式〕、6,000 文字以内にする。会話が圧縮されると、先頭の約 5,000 トークンしか残らないため〔公式〕。

- 禁止事項と承認の手順は、先頭に置く。
- 超える分は別のファイルに分け、SKILL.md に、いつ読むかを書く。分けたファイルから、さらに別のファイルを読ませない。
- 読ませ方は、次のどちらかにする。
  - `skills/<SKILL>/references/` に置き、パスを書いて読ませる。
  - `skills/<SKILL>/guides/` に置き、スクリプトの `guide <名前>` で表示する。`allowed-tools` への追加も要る。
- 会話が長いと、読んだ内容が消えることがある。SKILL.md に「使う直前に見当たらなければ、読み直す」と書く。

### B7. 書き直すとき
読みやすくするつもりで、決まりを落としやすい。

- 古い版の項目を、新しい版のどこに移したかを表にし、別のエージェントに確かめさせる。表と結果は、PR の本文に載せる。
- 動作を変えるときは、先に利用者に確かめ、PR に書く。テストを緩めたときも、理由を書く。

## C. 出典

### C1. 取り込んだもの
取り込んだ文書とコードの出典とライセンスは、プラグインのルートの `NOTICE` に書く。リポジトリの直下の README は、配布物に入らない。

## D. 配布

### D1. plugin.json〔公式〕
`.claude-plugin/plugin.json` に、`name`・`version`・`description`・`author.name`（`<名前> contributors`）・`license`・`repository`・`keywords` を書く。`version` を上げないと、利用者に更新が届かない。コードに書いた版とも合わせる。

### D2. リポジトリの構成〔推奨〕
- 本体は `plugins/<名前>/`、`tests` と `docs` は直下に置く。スキル1つだけなどの小さなものは、直下をプラグインにしてよい。そのときは、直下に `CLAUDE.md` を置かない（`validate --strict` が失敗する）。
- README は直下に1つ置き、`~/.claude/rules/readme-rules.md` に従う。
- 直下の `CLAUDE.md` に、コマンド、構成、守ることを書く。開発者向けの詳細は `docs/development.md` に書く。
- CI は GitHub Actions の `windows-latest` で、テストと lint を流す。
- キャッシュ、`.venv/`、作業メモ（`.superpowers/`、`docs/superpowers/`）は `.gitignore` に入れる。

### D3. marketplace.json〔公式〕
`name`・`owner.name`（`<名前> contributors`）・`description`・`plugins[]` の `name`・`source`・`description` を書く。`source` は `./` で始め、`..` を含めない。`plugins[].version` は書かない。`plugin.json` と食い違うと、更新が届かなくなるため。

### D4. 配置〔公式〕
- `.claude-plugin/` に置くのは、`plugin.json` と `marketplace.json` だけ。`skills/`・`agents/`・`commands/`・`hooks/`・`bin/` は、プラグインの直下に置く。
- `hooks/hooks.json` は、最上位を `"hooks"` で包む。包まないと読まれない。
- 開発中は `claude --plugin-dir ./plugins/<名前>` で試す。

## E. 検査

### E1. テストにするもの
1. すべての SKILL.md に frontmatter があり、`name` がフォルダ名と同じ。
2. SKILL.md と agent に、絶対パスと `${CLAUDE_SKILL_DIR}` がない。
3. `${CLAUDE_PLUGIN_ROOT}/…` が指すファイルがある。
4. 相対リンクと、地の文の相対パスがない。
5. `plugin.json` とコードの版が同じ。
6. 配布に要るファイルが、git に入っている。
7. `claude plugin validate <dir> --strict` が通る。

直下をプラグインにした小さなものは、7だけをテストにし、ほかは目で確かめてよい。

### E2. 追加の検査〔推奨〕
SKILL.md に書いたコマンドが実在し、本文が B6 の長さに収まる。待機と再試行には、上限と、超えたときの動きを決めてある。

### E3. 目的の確認
README、`plugin.json`、`marketplace.json`、SKILL.md の説明が、同じ1つの目的を言っている。README の基本の例を新しい環境で動かし、結果を得る。動かせなければ「未検証」と伝える。

## F. 完成の前に
A〜E と G を、1項目ずつ確かめる。

## G. その他

### G1. 対応 OS
Windows 専用なら、README と `plugin.json` の `description` に書く。専用でなければ、動作を確かめた OS を書く。

### G2. 名前〔公式〕
プラグイン名は kebab-case にする。`claude-`・`anthropic-`・`cc-plugin-` で始めない。

marketplace 名には、公式の予約名を使えない。`validate` では見つからないものがあるので、公式の文書（marketplace reference の「Reserved names」）で確かめる。

### G3. 依存の取得とパス〔推奨〕
依存は公式のレジストリから取り、版を固定する。空白や日本語を含むパスでも動くことを、テストで確かめる。
