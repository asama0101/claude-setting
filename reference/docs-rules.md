# SPEC・ADR・実装計画の規則

SPEC・ADR・実装計画を書く、更新する、実装を完了するときに従う規則。置き場と台帳は Hook（`hooks/docs_guard.py`）が守らせる。内容の正しさは Hook では検査できないので、「完了条件」で守る。

## 役割

| 文書 | 答える問い | 寿命 | 更新の扱い |
|---|---|---|---|
| SPEC | 今、何がどう動くべきか | プロジェクトの間ずっと | 現状に合わせて上書きする（履歴は git） |
| ADR | なぜそう決めたか | 永久 | 追記のみ。変更は新しい ADR で置き換え、旧 ADR の状態を「置換済み」にする |
| 実装計画 | どの順で作るか | 実装が終わるまで | 完了したら `docs/plans/archive/` へ移す |

## 置き場と台帳

```text
docs/
├─ README.md             台帳。全文書の一覧（パスと内容）を書く
├─ spec/<機能>.md        機能ごとに1ファイル。日付を付けない
├─ adr/NNNN-題.md        連番。状態: 提案 / 採用 / 置換済み（置換先の NNNN-題.md）
└─ plans/<題>.md         完了したら plans/archive/ へ
```

- 台帳には、`spec/`・`adr/`・`plans/` の全ファイルを、`spec/login.md` のように相対パスで載せる。
- 台帳に状態の列は置かない。状態は、ADR と計画の先頭の `状態: 採用`・`状態: 完了` の1行だけで持つ（二重管理を避ける）。Hook が、この行を読む。
- `plans/archive/` の文書と、ADR の `README.md`・`template.md` は、載せなくてよい。

## 状態の書き方

ADR と実装計画のファイルの先頭に、`状態:` で始まる1行を書く。SPEC には書かない（常に現行）。

| 文書 | 値 | Hook が見ること |
|---|---|---|
| ADR | `提案` / `採用` / `置換済み（NNNN-題.md）` | 「置換済み」のとき、置き換えた ADR のファイルが `docs/adr/` にあるか |
| 実装計画 | `進行中` / `完了` | 「完了」のまま `plans/` に残っていないか |

```markdown
状態: 置換済み（0003-use-postgres.md）

# 0001 保存先に SQLite を使う
```

- 値のあとに文を続けない。`状態: 完了予定` は、完了とみなさない。

台帳の書き方（種類ごとに表を分ける）:

```markdown
# docs 台帳

## SPEC（今、何がどう動くべきか）
| 文書 | 内容 |
|---|---|
| spec/login.md | ログインの動作 |

## ADR（なぜそう決めたか）
| 文書 | 決定 |
|---|---|
| adr/0001-use-sqlite.md | 保存先に SQLite を使う |

## 実装計画（どの順で作るか）
| 文書 | 内容 |
|---|---|
| plans/csv-export.md | CSV 出力の実装 |
```

## スキルが作る文書

スキルの既定の置き場より、この規則を優先する。

| スキル | 既定の置き場 | 移し先 |
|---|---|---|
| superpowers の brainstorming（設計書） | `docs/superpowers/specs/` | `docs/spec/<機能>.md`（既存の SPEC があれば、そこに統合する） |
| superpowers の writing-plans（実装計画） | `docs/superpowers/plans/` | `docs/plans/<題>.md` |
| grill-spec（SPEC） | `docs/grill-spec/specs/` | `docs/spec/<機能>.md` |

- 書く前に、移し先のパスを指定して作る。Edit・Write の書き込みは、Hook が `docs/superpowers/`・`docs/grill-spec/` なら拒否する。
- grill-spec のようにスクリプトが書く文書は、Hook が書き込み時には止められない。commit・PR 作成のときに、残っていれば拒否する。移してから commit する。

## 完了条件

実装計画の最終タスクを、次の4つに固定する。

1. SPEC を、実装した動作に合わせる。
2. 重要な決定があれば、ADR を追加する。置き換えた決定は、旧 ADR を「置換済み」にする。
3. 台帳（`docs/README.md`）を更新する。
4. 計画の状態を `完了` にして、`docs/plans/archive/` へ移す。

## Hook が検査すること

| 段 | 発火点 | 検査 | 強さ |
|---|---|---|---|
| A. 置き場 | Edit・Write | `docs/superpowers/`・`docs/grill-spec/` への書き込み、`docs/adr/` の `NNNN-題.md` 以外の名前、`docs/spec/` の日付つきの名前 | 拒否 |
| B. 台帳 | `git commit`・`gh pr create` | 台帳にない文書、`plans/` に残った完了済みの計画、置換先のない「置換済み」の ADR、スキルの既定の置き場に残った文書 | 拒否 |
| C. SPEC 更新 | 応答の終了 | ソースを編集したのに `docs/spec/` を編集していない | 1回だけ促す |

- B の台帳検査と C は、`docs/spec/`・`docs/adr/`・`docs/plans/` のどれかがあるプロジェクトでだけ動く。B の「スキルの既定の置き場に残った文書」だけは、常に検査する。
- A は、まだない文書の新規作成だけを拒否する。すでにあるファイルの編集は止めない。ADR の `README.md`・`template.md`・`.md` 以外のファイルは、名前の規則の対象外で、台帳にも載せなくてよい。
- B は、commit・PR 作成の対象を、セッションを開始したフォルダのリポジトリ（`git rev-parse --show-toplevel`）で決める。commit 済みの `docs/superpowers/`・`docs/grill-spec/` の文書は、この規則より前のものとして除く。
- B が読む `状態:` の書式は、行頭の `状態: 完了`・`状態: 置換済み（0002-題.md）`。全角コロン（`状態：`）と `**状態**:` も読む。
- C は、SPEC を編集したセッションを、編集の前後を問わず反映済みとみなす。
- Hook は、`cd other && git commit` のように、セッションのフォルダの外で commit する操作を検査できない。誤操作を防ぐ層で、回避を完全には防げない。
- Hook は Claude Code のセッション内でしか動かない。手で編集した変更は検査されない。
- 「更新が必要な ADR の見落とし」は、Hook では検知できない。完了条件の2で守る。
