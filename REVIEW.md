# レビューの決まり（このプロジェクト）

## 失敗とは

- Claude が指示を誤読する（`global-CLAUDE.md`・`reference/`・`rules/`・`.claude/skills/` は、Claude への指示文）
  - 同じ決まりを書いた文書が食い違う（例: 秘密情報を PR に書かない決まりが、`reference/review.md` と `reference/git-flow.md` の両方にある）
  - 条件の表や箇条書きに当てはまらない場面があり、扱いが決まらない
  - `global-CLAUDE.md` の「作業の前に読むファイル」の表や、`rules/` の `paths` が合わず、読むべき規則が読まれない
  - install の手順（`.claude/skills/install/SKILL.md`）を誤読して、確認の前に `~/.claude` を上書きする
- Hook が作業を誤って止める、または危険な操作を通す（`hooks/` と `settings.json` は、動作を決める）
  - `hooks/delete_guard.py` はコマンドの文字列を解析するので、書き方しだいで、削除を見逃すか、削除でない操作を拒否する
  - `hooks/git_flow.py` は、予期しない例外でも終了コード 0 で終わる。これは作業を止めないための設計なので、指摘しない。指摘するのは、判定の途中で例外が起き、拒否すべき操作が通る変更
  - `settings.json` の Hook の `matcher` から外れたツールでは、その Hook が動かない

## 軽微な指摘の上限

軽微な表記（Low）の指摘は、1体につき5件まで。

## 対象外のパス

- `docs/`（Git の管理外。要件としては読む。この変更で SPEC が古くなる、または SPEC と食い違う指摘は出す）
- `.superpowers/`（作業の記録。Git の管理外）

## 根拠

指摘には、ファイルと行を付ける。Hook の指摘には、入力（コマンドなど）と、起きる結果も書く。

## 要約の形

先頭に件数を書く（例: 指摘 2件）。問題がなければ「指摘なし」と書く。
