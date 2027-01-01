# スキル・プラグイン作成の共通ルール

スキル・プラグインを作る・変更するときに従う規則。

- **必須**は守る。**推奨**は、理由があれば外してよい。〔公式〕は、公式の仕様に依存する規則。
- スキルとプラグインは区別せず、同じ規則に従う。

## A. 状態・変数・依存

### A1. 状態は `${CLAUDE_PLUGIN_DATA}` に置く（必須）〔公式〕
- 状態は `${CLAUDE_PLUGIN_DATA}` に置く。成果物は、利用者の作業フォルダに置く。
- `${CLAUDE_PLUGIN_ROOT}` は更新で入れ替わるので、実行時に何も書かない。

### A2. 変数は引数で渡す（必須）〔公式〕
- `${CLAUDE_PLUGIN_ROOT}` などの変数は SKILL.md と agent の本文に書き、スクリプトには引数で渡す。Bash の環境変数には入らない。

      <起動コマンド> "${CLAUDE_PLUGIN_ROOT}/<スクリプト>" --data "${CLAUDE_PLUGIN_DATA}" <サブコマンド>

- 起動コマンドが見つからないときの案内を、SKILL.md に書く。

### A3. 依存関係を README に書く（必須）
- 動作に必要なものを、すべて書く。実行環境とその版、外部コマンド、ライブラリ、ネットワーク接続など。なければ「なし」と書く。

### A4. `doctor` を持つ（必須）
- 何も変更しない `doctor` サブコマンドで、依存を満たすかと現在の版を表示する。
- 表示する項目・順序・文言・終了コードは、`plugin-doctor.md`（同じフォルダ）に従う。`doctor` を作る・変えるときに読む。
- 呼び出し方を README に書く。

### A5. インストール方法を README に書く（必須）
- オンライン: marketplace の登録と、install のコマンド。
- オフライン: ネットワークのない環境へ入れる手順。方法は次の3手順に固定し、記載をそろえる（`<…>` だけ置き換える）。
  1. ネットワークのある環境で取得したリポジトリを、媒体で持ち込む。
  2. `/plugin marketplace add <持ち込んだリポジトリのパス>` を実行する。
  3. `/plugin install <プラグイン名>@<marketplace 名>` を実行する。

## B. SKILL.md / agent

### B1. frontmatter と description（必須）
- `name` と `description` を書く。`name` はディレクトリ名と一致させる（独自の規則）。
- description に、何をするか、使う場面（利用者の言い回し）、使わない場面と代わりのスキルを書く。`disable-model-invocation: true` のスキルは、Claude が自動で選ばないので、使わない場面と代わりのスキルは省いてよい。
- 〔公式〕description は `when_to_use` と合わせて 1,536 文字で切れる。

### B2. パスの書き方（必須）
- コマンドは、`${CLAUDE_PLUGIN_ROOT}/…` を基準にする。
- 絶対パス、`${CLAUDE_SKILL_DIR}`、相対リンク、地の文の相対パスは書かない（基準を統一する独自の規則）。

### B3. 権限を絞る（必須）〔公式〕
**allowed-tools**
- 書くのは、特定のスクリプトの特定のサブコマンドだけ。
  - 例: `Bash(<起動コマンド> "${CLAUDE_PLUGIN_ROOT}/scripts/build" --data "${CLAUDE_PLUGIN_DATA}" build *)`
- 書かないもの:
  - `Bash(<起動コマンド> *)` のような広い許可。
  - 利用者の承認が要る操作（環境の導入、元に戻せない削除・上書きなど）。
- サブコマンドで分けられず `--force` で上書きできるものは、承認の手順を SKILL.md に書く。
- `allowed-tools` は事前承認で、他を禁じない。

**$ARGUMENTS**
- Bash の文字列に埋め込まない（`"` での脱出で、別の引数が混入する）。ファイルに書き、パスを渡す。

**agent**
- `tools` は、必要なものだけにする。MCP は `mcp__<server>__*` で絞る。
- MCP を利用者が決める agent だけは、省略してよい（全ツールを継承する。理由を README に書く）。
- プラグインの agent では、`hooks`・`mcpServers`・`permissionMode` は無視される。

### B4. 副作用のあるスキルは自動起動させない（必須）〔公式〕
- 外部への送信、不可逆な書き込み、常駐（`monitors` を含む）をするスキルは、`disable-model-invocation: true` にする。

### B5. 人が読んで分かるように書く（必須）
- 冒頭に、何をするスキルか、結果として何ができるかを 2〜3 行で書く。
- スクリプトを呼ぶコマンドの前に、そのコマンドが何をするかを 1 行で書く（読む・書く・消す・送るのどれか、対象は何か）。コマンドだけを並べない。
- 長い手順は、番号付きの段階に分ける。1 つの段落に、複数の指示を詰めない。
- 語は、初出で説明する。対象は、コマンド・サブコマンド・JSON の項目名・略語や記号（`N`・`K`・`<D>`）・他のスキルの名前。表にまとめる（用語表・サブコマンドの表・項目の表）か、初出の括弧で添える。判定の目安は、初めて読む人が、その 1 行だけで意味が分かるか。
- 冒頭の並びは、概要、用語表、全体の流れの表（手順・やること・終わりの目印）の順にする。
- 手順は `### 手順N: 名前` の見出しにし、直後に `目的:` を 1 行書く。手順の中は小見出しで塊に分け、箇条書きの入れ子は 2 階層までにする。
- 決まりは 1 か所にだけ書く。最初に使う手順に置き、ほかの手順からは「手順N の『見出し名』に従う」と参照する。参照先の見出し名を変えたら、参照も直す。
- 補助の手順書（B6）にも、同じ規則を使う。先頭に、いつ読むか、何のための手順書かを書く。
- 同じものは、同じ語で呼ぶ。言い換えない。
- 理由: 人が読めないと、B3 の権限を絞る規則が確かめられず、動きがおかしいときに直せない。

### B6. 本文の長さ（必須）
- SKILL.md の本文（frontmatter を除く）は、500 行以内〔公式〕、かつ 6,000 文字以内（独自の規則）にする。
- 理由: 会話が圧縮されると、再添付されるのは、スキルごとに先頭の 5,000 トークンだけ（再添付の合計は 25,000 トークン）〔公式〕。超えた末尾の指示は、圧縮後に効かなくなる。公式は文字数の上限を定めていない。
- 6,000 文字の根拠: 日本語の本文を実測すると、1 トークンは 1.2〜1.4 文字だった（2026-11-22。`claude -p` の入力トークンの差。frontmatter を除いた本文 5 本）。最も不利な 1.22 文字で、6,000 文字は約 4,900 トークンになる。
- 超えるときは、詳細を別ファイルに分け、次のどちらかの方式で読ませる。SKILL.md に、いつ読むかを書き、参照は 1 階層にする（分けたファイルから、さらに別のファイルを参照しない）。

  | | 参照方式 | guide 方式 |
  |---|---|---|
  | 仕組み | 詳細を `skills/<SKILL>/references/<名前>.md` に置く。SKILL.md に `${CLAUDE_PLUGIN_ROOT}/skills/<SKILL>/references/<名前>.md` のパスを書き、Read で読ませる | 詳細を `skills/<SKILL>/guides/<名前>.md` に置く。スクリプトの `guide <名前>` サブコマンドが、標準出力に出す |
  | 公式か | 補助ファイルを必要なときだけ読ませる考え方は公式〔公式〕。パスを書いて Read する書き方は、未検証 | 自作。公式の仕組みではない（2026-11-22 に、実行と出力の一致を確認した） |
  | 使える場面 | スクリプトのないプラグインでも使える | スクリプトを持つプラグインだけ |
  | 守ること | 相対リンクは書かない（B2） | `allowed-tools` に、スクリプトの `guide` サブコマンドを足す（B3）。名前の一覧を、スクリプトとテストで、ファイルと一致させる |

- 2 方式に共通して守る。
  - 使う直前に、内容が会話に見えなければ、読み直す、と書く（読ませた内容は、圧縮後は要約されることがある）。
  - 手順書の先頭に、いつ読むか、何のための手順書かを書く（B5）。
- 圧縮後も守らせたい禁止事項と承認の手順は、SKILL.md の先頭に置く。

### B7. 書き直すとき（必須）
- 決まりと動作を変えない書き直しでは、旧版の項目を 1 行ずつ、新版の場所に対応づけた表を作る（1 項目は、段落・箇条書き 1 つ・コードブロック 1 つ。変えた点には理由を書く）。別のエージェントに、旧版と新版を見比べて、独立に確かめてもらう。表と結果は、PR の本文に載せ、リポジトリには残さない。
- 動作を変えるときは、先に利用者に確認する。変えた決まりと理由を、PR に挙げる。
- テストが文言を固定しているときは、検査を残し、見る場所だけを移す。検査を緩めたら、その検査と理由を PR に挙げる（緩めるとは、検査項目の削除、検査対象の縮小、通る入力が増える変更）。
- 理由: 書き直しでは、読みやすくするつもりで、決まりを落としやすい。

## C. 出典

### C1. 出典を書く（必須）
- 取り込んだ文書・コードの出典とライセンスは、プラグインのルート（`plugins/<名前>/NOTICE`。直下がプラグインなら、リポジトリ直下の `NOTICE`）に書く。直下の README は配布物に入らない。

## D. 配布

### D1. plugin.json（必須）〔公式〕
- `.claude-plugin/plugin.json` に `name`・`version`・`description`・`author.name`・`license`・`repository`・`keywords` を書く（公式の必須は `name`）。`author.name` は `<名前> contributors`。
- version は、メタ（`plugin.json`）とコードで一致させ、更新を届けるときに上げる（書くと、変えるまで更新は届かない）。
- agents・skills・commands・hooks は、`.claude-plugin/` に置かない。

### D2. リポジトリの構成（推奨）
- 本体は `plugins/<名前>/`、`source` は `./plugins/<名前>`（`./` で始め、`..` を含めない）。tests・docs は直下に置く。
- 直下をプラグインにするのは、tests・docs のない極小のものだけ。`source` は `"."`。E1 のうちテストにするのは7（`validate --strict`）だけでよく、1〜6は目視で確かめる。
- README は直下に 1 つ。対応 OS と、アンインストールで消えるもの・残るものを書く。章は、機能 → 導入方法 → 使い方 →（設定）→ 困ったとき → ライセンスの順。前提条件の章は置かず、前提は導入方法の冒頭に書く。オフラインで入れる手順とアンインストールは、導入方法の小見出しに置く。
- 直下に `CLAUDE.md`（コマンド・構成・守ること）を置き、git 管理に入れる。開発者向けの詳細は `docs/development.md` に書く。作業メモ（`docs/superpowers/` など）だけを `.gitignore` に入れる。
- `.gitignore` に、`.venv/`・`__pycache__/`・`.pytest_cache/`・`.ruff_cache/`・`.superpowers/` を入れる（Python のとき）。
- CI は GitHub Actions の `windows-latest` で、テストと lint を流す（`.github/workflows/test.yml`）。実行にブラウザなど重い準備が要るものは、省いてよい。

### D3. marketplace.json（必須）〔公式〕
- `name`・`owner.name`（`<名前> contributors`）・`description`（最上位。`metadata.description` は旧形式）・`plugins[].{name,source,description}` を書く。`plugins[].version` は書かない（独自の規則。`plugin.json` の version が常に優先され、二重に書くと食い違いで更新が届かなくなるため）。

### D4. 配置と読み込み（推奨）
- `plugins/<PLUGIN>/` 直下に、`.claude-plugin/plugin.json`・`skills/<SKILL>/SKILL.md`・スクリプト・依存の固定ファイルを置く。agent は `agents/`、hooks と `bin/` はルート直下。
- `hooks/hooks.json` は、最上位の `"hooks"` キーで包む（包まないと読まれない）。
- 開発は `claude --plugin-dir ./plugins/<名前>`（直下がプラグインなら `.`）。〔公式〕

## E. 検査

### E1. 最低限の検査（必須）
次をテストにする。
1. 全 SKILL.md に frontmatter があり、`name` がディレクトリ名と一致する。
2. SKILL.md と agent に、絶対パスと `${CLAUDE_SKILL_DIR}` がない。
3. `${CLAUDE_PLUGIN_ROOT}/…` が指すファイルが実在する。
4. 相対リンク・地の文の相対パスがない。
5. version が、メタとコードで一致する。
6. 配布に必要なファイルが git 管理下にある。
7. `claude plugin validate <dir> --strict` が終了コード 0 で通る。

### E2. 追加の検査（推奨）
- SKILL.md のコマンドが実在し、待機・再試行の上限と、超えたときの動きが書かれている。廃止したものが残っていない。
- 全 SKILL.md の本文が、B6 の行数と文字数の上限に収まる（文字数は frontmatter を除いて数える）。

### E3. 目的の確認（必須）
テストにできないので、完成前にレビューで目視する（F に載せる）。
- 目的を 1 文で決める。README の 1 行説明・`plugin.json` と `marketplace.json` の `description`・各 SKILL.md の冒頭の概要が、その目的と同じことを言っている（食い違い・過不足がない）。
- README の「使い方」にある最も基本的な例を、新しい環境で実行し、目的の結果が得られる。実行できないときは、報告に「未検証」と書く。

## F. チェックリスト

E1 にない項目を、レビューで目視する。
- [ ] A1・A2 状態は `${CLAUDE_PLUGIN_DATA}` に置き、変数は引数で渡している
- [ ] A3〜A5 README に依存関係があり、`doctor` で動作環境と版（GitHub 登録なら最新かどうか）を確認できる。インストール方法（オンライン・オフライン）がある
- [ ] B1・B3・B4 description が揃い、`allowed-tools`・`tools` を絞り、`$ARGUMENTS` を埋め込まず、副作用に `disable-model-invocation: true` がある
- [ ] B5 SKILL.md の冒頭に概要・用語表・全体の流れがあり、手順が見出し＋目的で、コマンドの前に何をするかの 1 行があり、語が初出で説明され、決まりが 1 か所にだけある
- [ ] B6 SKILL.md の本文が 500 行・6,000 文字以内で、超える分は参照方式か guide 方式で分けている（読み直しの指示がある）
- [ ] B7 書き直しでは、対応表と、別のエージェントによる検証が PR の本文にある。動作を変えたときは、利用者に確認し、PR に挙げた
- [ ] E3 目的の 1 文が、README・plugin.json・marketplace.json・SKILL.md で一致し、基本の使い方を実行して目的の結果を得た（または「未検証」と報告した）
- [ ] C1・D1・D3 `NOTICE`、plugin.json（`author.name` は `<名前> contributors`）、marketplace.json がある
- [ ] D4 hooks と `bin/` のコマンドを B2 に準じて書いている
- [ ] G1・G2 対応 OS を明記し、予約名を使っていない
- [ ] D2 `CLAUDE.md` が git 管理下にあり、CI と `.gitignore` がそろっている（CI は重い準備が要るものなら省いてよい）
- [ ] 推奨: D2 の構成・D4・E2・G3

## G. その他

### G1. 対応 OS を明記する（必須）
- Windows 専用なら、README と plugin.json の `description` に書く。
- 専用でないときは、README に動作を確かめた OS を書く（「専用」と書かない）。

### G2. 名前（必須）〔公式〕
- プラグイン名は kebab-case。
- marketplace 名に、次の名前を使わない。公式の「Reserved names」で、拒否される。
  - `claude-code-marketplace`
  - `claude-code-plugins`
  - `claude-plugins-official`
  - `claude-plugins-community`
  - `claude-community`
  - `anthropic-marketplace`
  - `anthropic-plugins`
  - `agent-skills`
  - `anthropic-agent-skills`
  - `knowledge-work-plugins`
  - `life-sciences`
  - `claude-for-legal`
  - `claude-for-financial-services`
  - `financial-services-plugins`
- 公式を装う名前（`official-claude-plugins`・`anthropic-tools-v2` など）も拒否される。

### G3. 依存の取得元とパス（推奨）
- 依存は公式のレジストリから取得し、版を固定する。
- パスをクォートし、空白・日本語のパスでも動くことをテストする。
