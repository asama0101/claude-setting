---
paths:
  - "**/test_*.py"
  - "**/tests/**/*.py"
  - "**/conftest.py"
---

# Python のテスト

実装を壊したときに、必ず落ちるテストを書く。通るだけのテストは、安心の材料にならない。

- 新しいテストは、一度落ちるのを見てから通す。報告には、落ちた出力と通った出力を示す。
- 正解の値は、人が決めて直接書く。調べたいコードに計算させると、誤りに気づけない。
- 正常な場合だけでなく、異常と境界の値も試す。
- 偽物に差し替えるのは、外部（ネットワーク、時刻、乱数、環境変数、外部コマンド）だけ。自分のコードは本物を使う。機能ごとに、偽物を使わず最初から最後まで動かすテストを、1本は持つ。
- どのテストも、単独でも、どの順番でも通るようにする。たまに落ちるテストは、再実行で済ませず、原因を直す。
- `skip` と `xfail` には、`reason` を書く。

道具は pytest。関数で書き、`tmp_path`、`monkeypatch`、`parametrize` を使う。版は `requirements-dev.txt` に `==` で固定する。設定は `pyproject.toml` に置く。

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
xfail_strict = true
addopts = ["--strict-markers", "-ra"]
```
