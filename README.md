# claude-setting

Claude Code の個人設定（`$HOME\.claude`）を、フォルダのコピーで取り込む一式。Windows で Claude Code を使い、作業ルールと Git 操作の確認を最初から効かせたい人向け。

```powershell
git clone https://github.com/asama0101/claude-setting.git
```

取り込む前に、「導入方法」のバックアップ（手順 1）を必ず取る。手順 2 のコピーは、`$HOME\.claude` の同名の項目を上書きする。

## 機能

| できること | 内容 |
|---|---|
| 作業ルール | 進め方を、`CLAUDE.md`・`rules/`（4 件）・`reference/`（6 件）で決める |
| 破壊的コマンドの確認 | `git reset --hard`・`git clean`・`rm -rf` など、元に戻しにくい 11 件のコマンドの前に確認を出す |
| Git/GitHub のフロー | 作業ブランチ → コミット → push → PR → ユーザーが squash マージ → タグ・リリースの順を守らせる（[reference/git-flow.md](reference/git-flow.md)） |
| SPEC・ADR・実装計画の管理 | `docs/spec/`・`docs/adr/`・`docs/plans/` の置き場と台帳（`docs/README.md`）を守らせる（[reference/docs-rules.md](reference/docs-rules.md)） |
| トースト通知 | 許可の確認・選択肢の質問・質問や依頼で終わる応答のときに、Windows の通知を出す。作業が終わっただけの応答では出ない |
| スキル `ponytail` | コードの変更を最小にするスキル 6 件（`skills/`） |

Git のフローと SPEC の管理は、セッションの開始・ツールの実行・応答の終了で自動実行される hook（コマンド）が担う。`hooks/readme_guard.py`（README の更新を促す）は同梱だが、`settings.json` に登録していないので、既定では動かない。

## 導入方法

Windows 11、Claude Code（確認した版: 2.1.328）、Git for Windows（2.52.0）、Python（3.14.3。`py`・`python3`・`python` のどれか）、PowerShell 5.1 が要る。PR とリリースの工程には GitHub CLI（2.98.0）も使う。ネットワークは、clone のときだけ要る。通知を見るには、Windows の設定で PowerShell の通知をオンにし、集中モードをオフにする。

> **警告: 導入の前に**
>
> - **手順 2 は上書きする**: `$HOME\.claude` の同名の項目が消える。手順 1 のバックアップを取らないと戻せない。
> - **自分の `settings.json` があるとき**: 手順 2 でコピーせず、必要な項目だけを手で取り込む。
> - **`global-CLAUDE.md` は作者個人のルール**: `CLAUDE.md` としてコピーすると、すべてのプロジェクトで動きが変わる。
> - **`rules/` の 4 件は、すべてのプロジェクトの `README.md` と Python ファイルに効く**: 自分の規則と矛盾することがある。
> - **`enabledPlugins` の 3 件（`frontend-design`・`superpowers`・`claude-md-management`）が有効になる**: プラグインは hook を持てるので、使わないものはコピー後に消す。

### 1. バックアップを取る

```powershell
$bak = "$HOME\.claude-backup-$(Get-Date -Format yyyyMMdd-HHmmss)"
New-Item -ItemType Directory -Force $bak | Out-Null
foreach ($f in 'CLAUDE.md','settings.json','hooks','reference','rules','skills') {
  if (Test-Path "$HOME\.claude\$f") { Copy-Item "$HOME\.claude\$f" $bak -Recurse }
}
Get-ChildItem $bak
```

`$HOME\.claude` にもともとあった項目が、`$bak` にすべてあることを確かめる。欠けているときは、手順 2 に進まない。

### 2. コピーする

clone したフォルダで実行する。

```powershell
New-Item -ItemType Directory -Force "$HOME\.claude" | Out-Null
Copy-Item settings.json,hooks,reference,rules,skills "$HOME\.claude\" -Recurse -Force
Copy-Item global-CLAUDE.md "$HOME\.claude\CLAUDE.md" -Force
```

### 3. 導入を確かめる

Claude Code を再起動してから実行する。`OK` と出れば、`settings.json` が読めている。動作の確認は、「使い方」で行う。

```powershell
py -c "import json,os;json.load(open(os.path.expanduser('~/.claude/settings.json'),encoding='utf-8'));print('OK')"
```

### 更新

`git pull` で最新にして、手順 1 と 2 をもう一度実行する。手順 2 は上書きコピーなので、新しい版で削除・改名されたファイルは、`$HOME\.claude` に残る。必要なら手で消す。

### 元に戻す

Claude Code を終了してから実行する。手順 1 の最初のバックアップの 6 項目に戻し、バックアップになかった項目は消す。導入後に足したファイルと、変えた `settings.json`・`CLAUDE.md` の内容も消えるので、残したいものは先に写す。バックアップがなければ、何も消さずに止まる。`$HOME\.claude\plugins\` のプラグインは戻らない。`/plugin` で個別に外す。

```powershell
$bak = (Get-ChildItem $HOME -Directory -Filter '.claude-backup-*' | Sort-Object Name | Select-Object -First 1).FullName
if (-not $bak) { throw 'バックアップがありません。何も変更していません。' }
foreach ($f in 'CLAUDE.md','settings.json','hooks','reference','rules','skills') {
  if (Test-Path "$HOME\.claude\$f") { Remove-Item "$HOME\.claude\$f" -Recurse -Force }
  if (Test-Path "$bak\$f") { Copy-Item "$bak\$f" "$HOME\.claude\" -Recurse }
}
```

## 使い方

導入すると、git 管理下のフォルダで次の動きが加わる。基本の例は、既定ブランチ（`main`）でのファイル編集である。

1. コミットが 1 件以上ある git リポジトリの `main` で、Claude Code を起動する（コミットがないと hook は働かない）。
2. Claude にファイルを作らせる。hook が編集を止め、ブランチを切るかを聞くよう Claude に指示する。

   ```text
   現在 main（既定ブランチ）です。ファイルの作成・削除・編集の前に、ブランチを切るか確認します。
   ```

3. 「ブランチを切る」を選ぶと、`feat/…`・`fix/…`・`docs/…`・`chore/…` のブランチを作って、編集をやり直す。「切らない」を選ぶと、そのセッションの間だけ、確認と、既定ブランチへの commit・push の拒否が外れる。

`gh pr merge` は、どこで実行しても拒否される。マージはユーザーが行う（PR の画面、または `! gh pr merge <番号> --squash`）。force push と、既定ブランチへの push も拒否される。

## 設定

次の項目は、作者個人の好みに合わせてある。自分の環境に合わせて変える。

| 項目 | 値 | 内容 |
|---|---|---|
| `permissions.defaultMode` | `auto` | auto mode で起動する。使えるプランやモデルが限られる |
| `skipAutoPermissionPrompt` | `true` | auto mode の確認画面を出さない |
| `permissions.disableBypassPermissionsMode` | `disable` | 権限確認を省略するモードを使えなくする |
| `permissions.allow` | 14 件 | 確認なしで実行するコマンド（読み取り系の `git`・`ls`・`cat` など、`git add`・`git switch`・`git commit`） |
| `permissions.deny` | 50 件 | 読み書きを禁じるパス（`.env`・`.ssh`・鍵ファイルなど）と、`sudo` |
| `permissions.ask` | 11 件 | 確認を出すコマンド（下の注記） |
| `attribution.sessionUrl` | `false` | コミットと PR に、セッションのリンクを付けない |
| `remoteControlAtStartup` | `false` | 起動時に Remote Control（ほかの端末から実行中のセッションを操作する機能）を有効にしない |
| `model` / `language` / `theme` / `tui` | `sonnet` / `japanese` / `dark` / `fullscreen` | 既定のモデル、応答の言語、配色、画面の表示方式 |

表にない `autoMode`・`env`・`effortLevel` なども、作者個人の設定である。

- `ask` の 11 件は、`git reset --hard`・`git clean`・`git checkout --`・`git restore`・`git checkout .`・`rm -r`・`rm -rf`・`rm -fr`・`git switch --discard-changes`・`git switch -f`・`git switch --force`。`rm file`（`-r` なし）・`git branch -D`・`git push` などは対象外で、確認なしに実行される。
- `deny` は、Read・Edit ツールに対する拒否である。`allow` の `Bash(cat *)` などを経由して読めるかは、未確認である。
- `env` の `CLAUDE_CODE_USE_POWERSHELL_TOOL` は `0` で、PowerShell ツールを無効にする。有効にすると、hook と `ask` を通らずに `git reset --hard` などが実行される。
- `allow` の `git commit *` は、確認なしでコミットする。`Co-Authored-By` の行と PR の定型文は、`attribution.sessionUrl` を `false` にしても付く。

## 困ったとき

| 症状 | 対処 |
|---|---|
| `main` で編集しても、ブランチの確認が出ない | hook が動いていない。`py --version` で Python を確かめる（「用語 'py' は…認識されません」なら、公式インストーラーで Python Launcher を入れる。hook は `py`・`python3`・`python` の順に試す）。コミットがないリポジトリでも、hook は働かない |
| hook のスクリプトが見つからない | `Test-Path "$HOME\.claude\hooks\git_flow.py"` が `False` なら、手順 2 をやり直す。環境変数 `HOME` を変えていると、hook は `$HOME\.claude` を探せない |

Python が見つからないか、スクリプトが見つからないと、hook は何も出さずに終わり、ガードが無効になる。

## ライセンス

このリポジトリ自体のライセンスは未設定である。再配布や改変の可否は、作者に確認する。`skills/ponytail*` は第三者の作品で、MIT ライセンスである（上流は <https://github.com/DietrichGebert/ponytail>）。著作権表示とライセンス全文は [skills/NOTICE](skills/NOTICE) にある。
