# 議事録生成ツール

Zoom/Teams等のWeb会議を対象ウィンドウごとキャプチャして、音声・映像・文字起こしをもとにClaudeが議事録(.docx)を自動生成するCLIツール。

## セットアップ手順（初回のみ）

### 1. ZIPを解凍
このZIPを `C:\01.claude design\` に解凍（既存ファイルは上書き）

### 2. APIキーを設定
`.env.example` をコピーして `.env` にリネームし、それぞれのキーを記入：

```ini
ANTHROPIC_API_KEY=sk-ant-xxxxxxxxxxxx
DEEPGRAM_API_KEY=xxxxxxxxxxxxxxxxxxxx
```

PowerShellで直接作成する場合：
```powershell
cd "C:\01.claude design"
@"
ANTHROPIC_API_KEY=sk-ant-xxxxxxxxxxxx
DEEPGRAM_API_KEY=xxxxxxxxxxxxxxxxxxxx
"@ | Out-File -FilePath .env -Encoding ascii
```

### 3. テンプレートを配置
`templates/` フォルダに以下2ファイルを置く：
- `format.docx` — 議事録の枠（空のテンプレ）
- `example.docx` — 過去の記入例（トーン参考）

### 4. 依存ライブラリの同期
```powershell
uv sync
```

## 使い方

### ▶ トレイアプリとして起動（推奨）
`run_tray.bat` をダブルクリックすると、タスクバー右下のトレイにアイコンが現れます。

| 操作 | 内容 |
|---|---|
| アイコンを**右クリック** → 🎙 録音開始 | ウィンドウ選択ダイアログが出る → 選んで「開始」 |
| アイコンを**右クリック** → ⏹ 録音停止 → 議事録生成 | 自動で議事録生成 → 完了通知 → outputフォルダが開く |
| アイコンを**右クリック** → 📂 outputフォルダを開く | 生成済み議事録一覧を開く |
| アイコンを**右クリック** → 🔍 環境チェック | APIキー・テンプレートの設定確認 |
| アイコンを**右クリック** → ❌ 終了 | アプリ終了 |

> 🔵 待機中、🔴 録音中でアイコンの色が変わります。

---

### ▶ CLIとして使う（従来通り）

### 会議を開始
```powershell
uv run meeting start
```

1. 起動中のウィンドウ一覧が出るので、キャプチャしたい番号を選択
2. マイクとシステム音声が録音され、Deepgramにリアルタイム送信
3. 喋った内容がターミナルに流れる
4. **Ctrl+C** で終了 → 自動で議事録生成
5. `output/議事録_YYYY-MM-DD_<会議名>.docx` が生成される

### 議事録だけ再生成
既存の録音セッションから議事録だけ作り直したい場合：
```powershell
uv run meeting regenerate recordings\2026-04-25_1400
```

### 環境チェック
APIキーやテンプレが正しく設定されているか確認：
```powershell
uv run meeting doctor
```

## 運用上の注意

- **ヘッドホン必須**：スピーカーだとループバックでエコーが発生します
- Zoom/Teams/Meet のウィンドウは**最小化しない**でください（WGCの仕様）
- 録音データは `recordings/` に残ります（`config.yaml` で `keep_recordings: false` にすれば自動削除）

## 設定ファイル

`config.yaml` で各種パラメータを調整できます：

| 項目 | デフォルト | 説明 |
|---|---|---|
| `frame_interval_sec` | 30 | スライド画像を抽出する周期（秒） |
| `phash_threshold` | 8 | 類似スライドの除外閾値（小さいほど厳しい） |
| `llm` | claude-sonnet-4-5-20250929 | 議事録生成モデル |
| `stt` | nova-2 | 文字起こしモデル |

## コスト目安（1時間会議あたり）

| 内訳 | コスト |
|---|---|
| Deepgram文字起こし | 約70円 |
| Claude Sonnet議事録生成 | 約27円 |
| **合計** | **約100円** |

## フォルダ構成

```
meeting-minutes/
├─ config.yaml             ← 設定ファイル
├─ .env                    ← APIキー（自分で作成）
├─ templates/              ← format.docx と example.docx を配置
├─ output/                 ← 生成された議事録
├─ recordings/             ← 録音・文字起こしの履歴
│   └─ 2026-04-25_1400/
│       ├─ mic.wav         ← マイク音声
│       ├─ system.wav      ← システム音声
│       ├─ mixed.wav       ← ミックス
│       ├─ transcript.jsonl ← 文字起こし
│       └─ frames/         ← 抽出されたスライド画像
└─ src/                    ← ソースコード
```
