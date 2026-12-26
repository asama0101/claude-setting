---
name: install
description: このリポジトリの設定一式（作業ルール・hook・settings.json）を、自分の Claude Code の設定フォルダ（~/.claude）に入れる。導入のあと、外部のスキルやプラグインを入れるかの案内も出す。/install と入力したときだけ動く。
disable-model-invocation: true
allowed-tools: Bash(diff -rq *) Bash(ls *) Bash(git --version) Bash(py --version) Bash(python3 --version) Bash(python --version)
---

# install: 設定一式を ~/.claude に入れる

このリポジトリの設定を、自分の Claude Code に取り込む。終わると、作業ルール・Git 操作の確認・通知が、すべてのプロジェクトで効く。

> **守ること:** `~/.claude` の上書きは、手順 3 でユーザーが「はい」と答えるまで実行しない。外部のスキルやプラグインは、手順 5 で案内するだけで、入れない。

## 用語

| 語 | 意味 |
|---|---|
| `~/.claude` | Claude Code の設定フォルダ（ホームフォルダの `.claude`） |
| hook | Claude Code の動作の前後で自動で動く小さなプログラム |
| このリポジトリ | 今開いているフォルダ。`settings.json` と `global-CLAUDE.md` がある |

## 全体の流れ

| 手順 | やること | 終わりの目印 |
|---|---|---|
| 1 | 場所と必要なソフトを確かめる | 不足があれば案内して止まる |
| 2 | 上書きされるものを調べる | 一覧を出した |
| 3 | ユーザーに確認する | 「はい」を得た |
| 4 | コピーして確かめる | 確認の結果を伝えた |
| 5 | 外部のスキル・プラグインを案内する | 案内を出した（入れない） |

### 手順 1: 場所と必要なソフトを確かめる

目的: 正しいフォルダで、動くことを確かめる。

1. 作業フォルダの直下に `settings.json` と `global-CLAUDE.md` があるかを、`ls` で確かめる。なければ、「claude-setting のフォルダで開き直してください」と伝えて止まる。
2. Git と Python が入っているかを確かめる（読むだけ）。`git --version`、`py --version`（なければ `python3 --version`、`python --version`）を実行する。足りないものは、入れ方を伝えて止まる（hook が動かなくなるため）。

### 手順 2: 上書きされるものを調べる

目的: 何が変わるかを、実行前に見せる。

コピーする対象は次の 5 つ。

| このリポジトリ | 入れ先 |
|---|---|
| `global-CLAUDE.md` | `~/.claude/CLAUDE.md` |
| `settings.json` | `~/.claude/settings.json` |
| `hooks/` | `~/.claude/hooks/` |
| `reference/` | `~/.claude/reference/` |
| `rules/` | `~/.claude/rules/` |

1. 入れ先に同名のものがあるかを、`ls` で確かめる。
2. あるものは、違いを読むだけで調べる（`diff -rq hooks ~/.claude/hooks` のように。`global-CLAUDE.md` は `diff -q global-CLAUDE.md ~/.claude/CLAUDE.md`）。
3. 「新しく入る」「上書きされる（違いあり）」「同じ（変わらない）」の 3 つに分けて、表で見せる。
4. `settings.json` は `diff` で比べず、次のコマンドで判定する（読むだけ。`py` がなければ `python3`、`python`）。`enabledPlugins`（使うプラグイン）と `extraKnownMarketplaces`（プラグインの入手先）は、パソコンごとに違う設定なので、比べる対象から外し、入っている値を残すと伝える。モデル・本体の自動更新・権限モード・スマホ連携の設定（`model`・`autoUpdatesChannel`・`DISABLE_AUTOUPDATER`・`defaultMode`・`remoteControlAtStartup`・`inputNeededNotifEnabled`・`agentPushNotifEnabled`）も、手順 3 で選ぶので、比べる対象から外す。エラーが出たら、入れ先の `settings.json` が読めないので、何もコピーせず、直し方を伝えて止まる。

   ```bash
   py -c "import json,os;p=os.path.expanduser('~/.claude/settings.json');k=('enabledPlugins','extraKnownMarketplaces','model','autoUpdatesChannel','remoteControlAtStartup','inputNeededNotifEnabled','agentPushNotifEnabled');l=lambda f:json.load(open(f,encoding='utf-8-sig'));c=lambda d:(d.get('env',{}).pop('DISABLE_AUTOUPDATER',None),d.get('permissions',{}).pop('defaultMode',None),{x:v for x,v in d.items() if x not in k})[2];r=lambda f:c(l(f));print('新規' if not os.path.exists(p) else '同じ' if r(p)==r('settings.json') else '違いあり')"
   ```

### 手順 3: ユーザーに確認する

目的: 上書きを、ユーザーの判断で行う。

- 違いがあるものがあれば、次の 3 択を AskUserQuestion で聞く。各選択肢に、何が起きるかを書く。
  - 「すべて入れる（推奨）」: 上書きされるものも含めて、5 つを入れる。
  - 「`settings.json` 以外を入れる」: 自分の設定（権限・通知など）を残したい人向け。
  - 「やめる」: 何も変えずに終える。
- 上書きは戻せない。先に別の場所へ写したいものがあれば、ここで伝えてもらう。
- すべてが「新しく入る」か「同じ」なら、確認は 1 回（「入れますか」）にする。
- `settings.json` を書き込むことになったら、続けて次の 4 問を AskUserQuestion で聞く。答えは手順 4 のコマンドに渡し、選んだ値で上書きする。「今のまま」は、入れ先に `settings.json` がなければ、このリポジトリの値になる。

  | 質問 | 選択肢（渡す値） |
  |---|---|
  | 既定のモデル | 今のまま（推奨）（`keep`）／指定しない（`none`）／sonnet（`sonnet`）／opus（`opus`） |
  | Claude Code 本体の自動更新 | 今のまま（推奨）（`keep`）／最新版（`latest`）／安定版（`stable`。今より古い版に戻ることがある）／自動更新しない（`off`） |
  | 権限モード（起動時） | 今のまま（推奨）（`keep`）／自動（`auto`）／毎回確認（`default`）／編集は確認なし（`acceptEdits`） |
  | スマホ連携 | 今のまま（推奨）（`keep`）／無効（`off`）／リモート操作だけ（`remote`。全セッションで、スマホやブラウザから操作できるようになる）／リモート操作とスマホ通知（`push`。確認待ちのときと、Claude が必要と判断したときに通知する） |

### 手順 4: コピーして確かめる

目的: 選ばれたものだけを入れて、入ったことを確かめる。

1. 選ばれたもののうち `settings.json` 以外を、Bash の `cp` でコピーする。`global-CLAUDE.md` は、入れ先の名前を `CLAUDE.md` にする。入れ先のフォルダがなければ作る。
2. 1 でコピーしたものが同じになったかを、`diff -rq` で確かめる。
3. 「すべて入れる」を選んだとき（違いがなく「はい」と答えたときを含む）だけ、`settings.json` を次のコマンドで書き込む。`cp` は使わない。「`settings.json` 以外を入れる」のときは、実行しない。`enabledPlugins` と `extraKnownMarketplaces` は入れ先の値を残し、モデル・自動更新・権限モード・スマホ連携は手順 3 の答えに従い、ほかはこのリポジトリの値になる。末尾の 4 つの `keep` は、順に、モデル・自動更新・権限モード・スマホ連携の答えに置き換える。`OK` が出なければ、何が起きたかを伝えて止まる。

   ```bash
   py -c "
   import json,os,sys
   m,u,md,ph=sys.argv[1:]
   p=os.path.expanduser('~/.claude/settings.json')
   n=json.load(open('settings.json',encoding='utf-8'))
   o=json.load(open(p,encoding='utf-8-sig')) if os.path.exists(p) else {}
   d='DISABLE_AUTOUPDATER'
   e=n.setdefault('env',{})
   pm=n.setdefault('permissions',{})
   def keep(new,old,k):
       new.pop(k,None)
       if k in old: new[k]=old[k]
   for k in ('enabledPlugins','extraKnownMarketplaces'):
       if k in o: n[k]=o[k]
   if o and m=='keep': keep(n,o,'model')
   if o and u=='keep': keep(n,o,'autoUpdatesChannel'); keep(e,o.get('env',{}),d)
   if o and md=='keep': keep(pm,o.get('permissions',{}),'defaultMode')
   if m not in ('keep','none'): n['model']=m
   if u in ('latest','stable'): n['autoUpdatesChannel']=u
   if u=='off': e[d]='1'; n.pop('autoUpdatesChannel',None)
   if md!='keep': pm['defaultMode']=md
   for k,on in zip(('remoteControlAtStartup','inputNeededNotifEnabled','agentPushNotifEnabled'),(('remote','push'),('push',),('push',))):
       if ph!='keep': n[k]=ph in on
       elif o: keep(n,o,k)
   b=(json.dumps(n,ensure_ascii=False,indent=2)+chr(10)).encode()
   os.makedirs(os.path.dirname(p),exist_ok=True)
   open(p+'.tmp','wb').write(b)
   os.replace(p+'.tmp',p)
   print('OK')
   " keep keep keep keep
   ```

4. 結果を、1 行ずつ伝える。最後に、「Claude Code を開き直すと、設定が効きます」と伝える。スマホ連携で `push` を選んだときは、「スマホに Claude アプリを入れ、同じアカウントでログインし、通知を許可してください。通知は、リモート操作がつながっている間だけ届きます」とも伝える。

### 手順 5: 外部のスキル・プラグインを案内する

目的: このリポジトリに含めていない外部のものを、入れるかどうかを選んでもらう。**この手順では、何も入れない。**

次の表を見せ、「入れたいものがあれば、Claude Code の入力欄に、右の行を 1 行ずつ打ってください」と伝える。入れるかは、ユーザーが決める。

| 名前 | 何ができるか | 入れる入力 |
|---|---|---|
| ponytail | コードの変更を最小にするスキル | `/plugin marketplace add DietrichGebert/ponytail` のあと、`/plugin install ponytail@ponytail` |
| superpowers | 設計・計画・テストの進め方のスキル集 | `/plugin install superpowers@claude-plugins-official` |
| frontend-design | 見た目の良い画面を作る手助け | `/plugin install frontend-design@claude-plugins-official` |
| claude-md-management | CLAUDE.md の点検と更新 | `/plugin install claude-md-management@claude-plugins-official` |

- いずれも外部の提供物で、必須ではない。入れなくても、手順 4 までの設定は使える。
- 入れる入力は、ユーザーが自分で打つ。Claude が代わりに実行しない。
- 入力して見つからないと出たときは、`/plugin` の画面から名前で探してもらう。
