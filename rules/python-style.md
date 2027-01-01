---
paths:
  - "**/*.py"
---

# Python の書き方

標準（PEP 8、型ヒント、ruff の既定）に従う。ここには、標準にない決定だけを書く。今あるコードは一度に直さず、変更するファイルだけを合わせる。

使い捨てのスクリプト（1回だけ使い、Git に入れない）で守るのは、次の `encoding` の1つだけ。標準ライブラリで足りれば、venv も設定ファイルも作らない。

- **`encoding="utf-8"` を書く。** Windows の既定は cp932 で、日本語が化けるため。
- **venv を使う。** リポジトリの直下に `.venv` を作り、`.gitignore` に入れる。PC 全体の Python を変えないため。
- **ruff（書式と誤りの検査）を通す。** `ruff check` と `ruff format --check`。設定は `pyproject.toml` の1か所に置き、規則を外すときは理由を書く。
- **`requires-python` を書く。** ruff が、使える書き方をここから決めるため。
- **改行は LF にする。** `.gitattributes` に `* text=auto eol=lf` を書く。混ざると、1文字の変更でも全行が変わったように見えるため。

`pyproject.toml` に書く ruff の設定:

```toml
[tool.ruff.lint]
select = ["E", "W", "F", "I", "N", "B", "UP", "SIM", "S", "PT", "PTH", "BLE"]
extend-select = ["PLW1514"]  # open の encoding 省略（preview のルール）
preview = true
explicit-preview-rules = true  # コードを指定した preview のルールだけ有効にする

# テストでは、assert、ダミーの秘密情報、外部コマンドの実行を許す
[tool.ruff.lint.per-file-ignores]
"tests/**" = ["S101", "S105", "S106", "S108", "S603", "S607"]
```
