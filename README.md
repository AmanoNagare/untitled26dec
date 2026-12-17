# Untitled26Dec

Webカメラの前で両手の人差し指だけを立てて操作する、**無音（オーディオレス）の直感型スラローム・リズムゲーム**です。  
スキーのスラローム競技のように奥から手前へ流れてくるゲートやトンネルを、左右の人差し指で滑らかにくぐり抜ける体験を重視しています。

Windows 環境では、コマンドを直接入力しなくても**同梱のスクリプトを実行するだけ**でセットアップからプレイ（WebカメラなしPCでのスマホカメラ連携を含む）まで完結できます。

---

## 1. 特徴

- **完全オーディオレス＆ノンバーバルUI**
  - 音を出せない環境（大学の教室・研究室・公共スペースなど）でもプレイ可能。
  - プレイ中はスコア数値や `PERFECT / MISS` などのテキストを排し、**色・光・中心拡大フィルゲージ**だけでタイミングと判定が直感的に伝わります。
- **軽量・低遅延ハンドトラッキング**
  - OpenCV の非同期カメラ取得＋アスペクト比維持のセンタークロップ（引き伸ばし歪みなし）。
  - MediaPipe `HandLandmarker`（`num_hands=2`、`VIDEO` モード、入力幅 `640px` 以下に軽量化）と `pygame-ce` による軽快な 60fps 描画。
- **管理者権限不要・ワンクリック導入（大学PC対応）**
  - Python 未導入・PowerShell 実行制限のある Windows PC でも、同梱の `.bat` / `.ps1` スクリプトを実行するだけでユーザー領域に環境構築できます。
- **WebカメラなしPC対応（スマホカメラ連携：Firefox / DuckDuckGo / Safari / Chrome 対応）**
  - `no_camera_tunnel.bat`（正規 HTTPS トンネル＋ワンタイムトークン＋QRコード）を使えば、Firefox や DuckDuckGo を含むあらゆるスマホブラウザから**証明書警告ゼロ・スマホ設定ゼロ**でWebカメラ化できます。
  - 通常の `no_camera_install.bat` でも、ローカル PC 向け HTTP (`8765`) と LAN 向け自動自己署名 HTTPS (`8766`) を同時待受し、オフライン・超低遅延でプレイ可能です。
- **動的ステージロード＆可変長ステージ**
  - `stages/` フォルダにステージ JSON を追加するだけで、コード変更なしにメニュー画面へ自動反映されます。

---

## 2. クイックスタート（同梱スクリプトで実行）

### 同梱スクリプト一覧

| スクリプト | 用途 |
|---|---|
| `install.bat` / `install.ps1` | **【WebカメラありPC】** 初回セットアップ（`uv` 導入・依存構築・モデル取得・ステージ確認） |
| `play.bat` / `play.ps1` | **【WebカメラありPC】** Untitled26Dec を起動 |
| `no_camera_install.bat` / `no_camera_install.ps1` | **【WebカメラなしPC・LAN直結】** セットアップ＆ブリッジ起動（`Start Camera` でゲーム自動起動・`Stop` で自動終了／`[P]`キー手動起動も対応） |
| `no_camera_tunnel.bat` / `no_camera_tunnel.ps1` | **【WebカメラなしPC・Firefox / DuckDuckGo 推奨】** 正規 HTTPS トンネル起動＋自動ゲーム起動・終了（警告ゼロ・端末間通信制限も突破） |
| `play_no_camera.bat` / `play_no_camera.ps1` | **【任意・手動起動用】** 別ウィンドウから手動でネットワークカメラモードを起動したい場合に使用 |

> **ダブルクリックで実行したい場合:** `.bat` ファイルを使うと、PowerShell の実行ポリシー制限がある大学 PC でもそのまま動作します（PowerShell から直接 `.ps1` を実行しても同様に動作します）。  
> ※ 学内プロキシ環境でダウンロードに失敗する場合は、事前に環境変数 `HTTP_PROXY` / `HTTPS_PROXY` を設定してから再実行してください。

---

### A. Webカメラがある PC での起動手順

1. **`install.bat`**（または **`install.ps1`**）を実行します。
   - `uv` の導入、Python 3.12 と依存パッケージ同期、MediaPipe モデル `models/hand_landmarker.task` の取得、組み込みステージの確認まで自動完了します。
2. **`play.bat`**（または **`play.ps1`**）を実行してプレイ開始！

---

### B. Webカメラがない PC での起動手順（スマホをカメラとして使う）

利用するスマホブラウザやネットワーク環境に合わせて、以下のいずれかの方法でブリッジサーバーを起動します。

#### パターン 1（おすすめ）：Firefox / DuckDuckGo / Safari / Chrome すべてで一発接続（正規 HTTPS トンネル）
1. **`no_camera_tunnel.bat`**（または **`no_camera_tunnel.ps1`**）を実行します。
   - 初回は `uv`・依存関係・モデルに加え、`cloudflared`（Apache-2.0、アカウント不要・管理者権限不要）を `.tools/` へ自動取得し、正規 SSL 証明書付きの公開 HTTPS URL（`https://xxxx.trycloudflare.com/?token=...`）と **QR コード**をターミナルへ表示します。
   - 外部からの不正アクセスを防ぐため、起動ごとにランダムな **ワンタイム認証トークン** が自動付与されます。
   - 大学 Wi-Fi の端末間通信制限（AP アイソレーション）がある環境でも動作します。
2. **スマホで QR コードを読み取り、`Start Camera` をタップします**（`Flip Camera` で内／外カメラ切替、画質プリセット `320px / 426px / 640px` で速度調整可）。
   - **`Start Camera` を押すと PC 側の Untitled26Dec が自動で起動し、`Stop` を押すと自動で終了します！**（別スクリプトを立ち上げる必要はありません）
   - PC ターミナル側でも **`[P]` キーで起動 / `[S]` キーでゲーム停止 / `[Q]` キーで全終了** が操作できます。

#### パターン 2：完全 LAN 直結・オフライン・超低遅延（自動自己署名 HTTPS）
1. **`no_camera_install.bat`**（または **`no_camera_install.ps1`**）を実行します。
   - ローカル PC 用 HTTP（`http://localhost:8765`）とスマホ用 LAN 自動自己署名 HTTPS（`https://192.168.x.x:8766`）を同時待受し、QR コードを表示します。
2. PC とスマホを同じ Wi-Fi（または USB テザリング）で接続し、表示された QR コード（`https://192.168.x.x:8766`）を開いて初回のみ証明書警告で「続行」を選択 → **`Start Camera`** をタップするだけでゲームが自動起動します！

#### スマホブラウザ別の対応目安

| スマホブラウザ | パターン 1（`no_camera_tunnel.bat`） | パターン 2（LAN 自動 HTTPS） | Android USB + `adb reverse` (`http://localhost:8765`) |
|---|:---:|:---:|:---:|
| **Firefox (Android / PC)** | **◎ 推奨**（警告なし） | △〜○（PC版は○、Android版は証明書警告で制限される場合あり） | **◎**（超低遅延） |
| **DuckDuckGo (Android / iOS)** | **◎ 推奨**（警告なし） | ×〜△（自己署名証明書を拒否しやすい） | **◎**（Androidのみ・超低遅延） |
| **Chrome / Edge / Brave** | **◎**（警告なし） | **○**（初回警告突破・フラグ設定不要） | **◎**（Androidのみ・超低遅延） |
| **Safari (iOS)** | **◎ 推奨**（警告なし） | ○（初回警告突破） | —（非対応） |

> **補足オプション:**
> - **Android + USB 接続（超低遅延・Firefox / DuckDuckGo 対応）:** USB デバッグ有効化後に `adb reverse tcp:8765 tcp:8765` を実行し、スマホブラウザで `http://localhost:8765` を開きます（`localhost` は HTTP でも全ブラウザでカメラ許可対象です）。
> - **同じ Wi-Fi で複数人が同時起動した場合:** 通信先は「各 PC の LAN IP ＋ ポート番号」で区別されるため、別々の PC であれば同じポート（`8765` / `8766`）でも衝突しません。トンネルモードでも起動ごとに別ドメイン＋ワンタイムトークンが発行されます。
> - **Cloudflare 側で `429` や DNS 反映待ちが出る場合:** `no_camera_tunnel.ps1` は既定（`-Provider auto`）でまずワイルドカード DNS で即解決する **`localhost.run`（`*.app.lhr.life`）** を使い、SSH ポート 22 が塞がれている環境では自動で Cloudflare Quick Tunnel へフォールバックします（明示切替: `-Provider localhost.run` / `-Provider cloudflare`）。
> - **接続ログ＆トラブルシューティング:** スマホからアクセスすると、**PC ターミナル側**（`[CONNECT]` / `[TLS-ERROR]` / `[PHONE]` / `[STREAM]` / `[TUNNEL]`）と**スマホ画面内のデバッグログ欄**（`Ping` / `Copy` ボタン付き）の両方に接続状態がリアルタイム表示されます。スマホで URL を開いても PC ターミナルに 1 行もログが出ない場合は、Windows ファイアウォールや Wi-Fi の端末間通信制限で通信が届いていないため `no_camera_tunnel.bat` をお試しください。
> - **独自証明書で起動する場合:** `no_camera_install.ps1 -Cert cert.pem -Key key.pem` を指定できます。
> - **カメラ付き別 PC から映像を送る場合:** 別 PC 側で `camera_sender.py` を使うと、PC の Web カメラ映像（または `--dummy` テストパターン）を中継サーバーへ送信できます。

---

## 3. ゲームの遊び方・操作方法

### カメラ前での基本ポーズ
- **操作状態（アクティブ）:** カメラの前で**両手の人差し指だけを立てる**と、画面上に左右の指カーソル（左＝シアン / 右＝マゼンタ）が表示されます。鏡像反転されているため、鏡を見る感覚で自然に動かせます。
- **一時停止・誤判定防止（握りこぶし）:** 手を**握りこぶし（グー）**にするとトラッキングが一時的に非アクティブになり、メニュー画面での意図しないホバー選択を防げます。  
  ※ ただし、**ゲート通過タイミングやトンネル通過中に握りこぶしにすると即失敗（赤）**となるため、プレイ中は人差し指を立てたまま動かしてください。

### ゲートとトンネルのルール
- **開始前リードイン:** プレイ開始直後はノンバーバル待機リング＆カウントダウンバーが表示され、最初のノーツまで余裕を持って構えられます。
- **ゲート（単発・同時）:**
  - 奥から手前へ迫ってくる長方形枠（左＝シアン／右＝マゼンタ）の内側で、**中心から外側へ広がる相似形の半透明フィルゲージ**が拡大します。
  - 枠の内側には、当たり判定と 1:1 で一致する **緑の矩形枠（クリーン境界）** と **オレンジの外周矩形枠（ギリギリ境界）** が表示され、接近中に指がどのゾーンに入っているかもリアルタイムに強調されます。
  - **フィルゲージが枠の 100% に達した瞬間**がジャスト通過タイミングです。指先を緑の内側矩形に狙ってくぐり抜けます。
- **トンネル（連続追従）:**
  - 入口のフィルゲージが 100% に達してから終点まで、直線またはカーブを描く2.5Dガイドレールに沿って指先をトンネル内に保ち続けます。先頭リングにも **緑／オレンジの矩形判定境界枠** が表示されます。
  - 途中で大きく外れる・一定時間以上外れ続ける・握りこぶしにすると即座に失敗（赤）になります。

### ノンバーバル判定色の意味
| 色 | 判定 | 意味 |
|---|---|---|
| **緑（エメラルド）** | **クリーン** | ゲート中央付近を正確に通過／トンネル内を安定して追従 |
| **オレンジ（アンバー）** | **ギリギリ** | ゲート外縁ギリギリで通過／トンネル内で外縁接触または一瞬の離脱から復帰 |
| **赤（クリムゾン）** | **失敗（ミス）** | 枠外・未検出／トンネル途中での大きな離脱・長時間の離脱・握りこぶし |

### メニュー・リザルト操作
- **指ホバー選択（ハンズフリー）:** メニューやリザルト画面のボタン上に、立てた人差し指を **1.0秒間重ねる**とゲージが溜まり、自動で決定されます（マウスクリックでも操作可能）。
- **キーボードショートカット:**

| キー | 動作 |
|---|---|
| `1` 〜 `3`（最大 `9`） | ステージ選択（メニュー時）／ステージ切替＆即時リスタート（プレイ・リザルト時） |
| `Enter` / `Space` | メニューからプレイ開始 |
| `R` | 現在のステージをリトライ（プレイ・リザルト時） |
| `F3` | MediaPipe デバッグ表示の ON / OFF（21関節骨格・認識状態・推論時間をリアルタイム表示） |
| `Esc` | メニューへ戻る（プレイ・リザルト時）／アプリ終了（メニュー時） |
| `Q` | アプリ終了 |

---

## 4. 自作ステージの追加方法

**`stages/`** フォルダにステージ JSON ファイルを置くだけで、起動時およびメニュー復帰時に自動スキャンされ、メニュー画面のステージカードへ自動的に追加されます（Python コードの編集不要）。

- `duration_sec` を省略すると「最終ノーツ終了時刻 + 余韻 `2.0s`」で自動算出されます（可変長ステージ対応）。
- `lead_in_sec`（または `offset_sec`）で開始前の準備時間を調整できます（未指定時も最低 `2.0s` の余裕を自動保証）。
- 任意メタデータ（`title`, `subtitle`, `order`, `accent_color`, `difficulty_level`）を省略した場合は、ファイル名やノーツ数から自動設定されます。

### ステージ JSON フォーマット例（`stages/custom_sample.json`）
```json
{
  "stage_id": "custom_sample",
  "title": "CUSTOM SAMPLE",
  "subtitle": "MY FIRST STAGE",
  "order": 40,
  "accent_color": "#5FCDFF",
  "difficulty_level": 2,
  "lead_in_sec": 2.0,
  "lead_time_sec": 2.0,
  "duration_sec": 18.0,
  "gates": [
    {
      "time": 2.0,
      "left": { "x": 0.30, "y": 0.52, "width": 0.22 },
      "right": { "x": 0.70, "y": 0.52, "width": 0.22 }
    },
    {
      "time": 4.0,
      "left": { "x": 0.26, "y": 0.48, "width": 0.22 },
      "right": null
    }
  ],
  "tunnels": [
    {
      "start_time": 6.0,
      "end_time": 10.0,
      "side": "right",
      "width": 0.22,
      "path": [
        { "t": 0.0, "x": 0.72, "y": 0.56 },
        { "t": 0.5, "x": 0.64, "y": 0.42 },
        { "t": 1.0, "x": 0.76, "y": 0.50 }
      ]
    }
  ]
}
```
> 座標 `x`, `y` および幅 `width` はすべて `0.0 〜 1.0` の正規化座標です。片手のみのゲートは反対側を `null` にします。トンネルの `path` は `t = 0.0`（始点）〜 `t = 1.0`（終点）の2点以上を指定します。

---

## 5. ディレクトリ構成・アーキテクチャ概要

ゲームロジック（`domain` / `application`）を Pygame・OpenCV・MediaPipe から完全に分離した **4層 OOP アーキテクチャ** を採用しています。すべてのコードファイル（Python・HTML/CSS/JS・テスト含む）を **200行以内・1ファイル最大1クラス** の単一責務モジュールに分割し、見通しと保守性を高めています。

```text
untitled26dec/
├── install.bat / install.ps1                  # WebカメラありPC向け自動セットアップ
├── play.bat / play.ps1                        # WebカメラありPC向け起動ランチャー
├── no_camera_install.bat / .ps1               # WebカメラなしPC向けセットアップ＆LANブリッジ起動（自動ゲーム起動対応）
├── no_camera_tunnel.bat / .ps1                # WebカメラなしPC向け正規HTTPSトンネル起動（Firefox/DuckDuckGo推奨）
├── play_no_camera.bat / .ps1                  # WebカメラなしPC向け手動ゲーム起動ランチャー
├── main.py                                    # エントリーポイント・依存性組み立て・互換ファサード
├── camera_bridge.py                           # カメラ中継サーバー CLI・互換ファサード
├── camera_sender.py                           # 別PC・テスト用カメラ送信CLI（--dummy対応）
├── generate_stages.py                         # 組み込み3ステージ（easy/normal/hard）生成CLI
├── models/                                    # MediaPipeモデル配置先（初回自動ダウンロード）
├── stages/                                    # 動的ロードされるステージJSON群
├── tests/                                     # ユニットテストスイート（109テスト・構造不変条件テスト含む）
└── untitled26dec/
    ├── domain/                                # [Domain層] 純粋モデル・判定ロジック（外部ライブラリ非依存）
    │   ├── constants.py                       # タイミング定数・カラーパレット・型エイリアス
    │   ├── math_utils.py                      # clamp / Catmull-Rom 補間 / RGB 合成 / 矩形正規化距離
    │   ├── models/                            # 1クラス1ファイルの値オブジェクト・ランタイムモデル群
    │   │   ├── gate_side_spec.py / gate_spec.py / gate_side_runtime.py / gate_runtime.py
    │   │   ├── tunnel_waypoint.py / tunnel_spec.py / tunnel_runtime.py
    │   │   ├── stage_metadata.py / stage_data.py
    │   │   ├── finger_state.py / hand_debug_info.py / ui_button_spec.py
    │   │   └── ripple_effect.py / particle_effect.py
    │   ├── events/                            # ドメインイベント群（1クラス1ファイル）
    │   │   ├── judge_event.py                 # 判定確定イベント（JudgeEvent）
    │   │   └── state_changed_event.py         # 画面状態遷移イベント（StateChangedEvent）
    │   └── notes/                             # Strategyパターン判定ロジック（1クラス1ファイル）
    │       ├── note_judge_strategy.py         # 抽象基底ストラテジー（NoteJudgeStrategy）
    │       ├── gate_judge_strategy.py         # ゲート判定（GateJudgeStrategy）
    │       └── tunnel_judge_strategy.py       # トンネル判定（TunnelJudgeStrategy）
    ├── application/                           # [Application層] ゲーム進行・ステージ管理（外部ライブラリ非依存）
    │   ├── engine.py                          # 純粋ゲームエンジン（SlalomGameEngine）
    │   ├── effects.py                         # 波紋・パーティクル・ミスフラッシュ管理（EffectSystem）
    │   ├── strategy_factory.py                # 判定ストラテジー・片手逆引きマップ組み立てヘルパー
    │   ├── stage_repository.py                # Repositoryパターン（StageRepository）
    │   ├── stage_presets.py                   # 組み込み3ステージ譜面プリセット再エクスポート
    │   └── stages/                            # JSON解析・プリセット譜面生成ヘルパー群
    │       ├── metadata_parser.py             # 任意メタデータ解決・アクセント色パーサ
    │       ├── note_parser.py                 # ゲート/トンネル解析・リードイン補正・総時間算出
    │       ├── preset_builders.py             # プリセット用共通ビルダ（make_gate / make_tunnel 等）
    │       └── preset_easy.py / preset_normal.py / preset_hard.py
    ├── infrastructure/                        # [Infrastructure層] ハードウェア・外部I/O・ネットワーク
    │   ├── camera_sources/                    # カメラ取得アダプター群（1クラス1ファイル）
    │   │   ├── frame_source.py                # 抽象インターフェース（FrameSource）
    │   │   ├── camera_stream.py               # 物理Webカメラ非同期取得（CameraStream）
    │   │   ├── network_camera_stream.py       # HTTP/MJPEG受信（NetworkCameraStream）
    │   │   ├── mjpeg_client.py                # HTTP疎通・JPEGデコード・MJPEGパーサ
    │   │   ├── image_crop.py                  # アスペクト比維持センタークロップ
    │   │   └── camera_factory.py              # 物理/ネットワーク切替ファクトリ（open_camera）
    │   ├── hand_tracker.py                    # MediaPipe 軽量ハンドトラッキング（HandTracker）
    │   ├── tracking/                          # モデル取得・バックエンド別検出ヘルパー
    │   │   ├── model_downloader.py            # hand_landmarker.task 自動ダウンロード
    │   │   └── landmark_detector.py           # 縮小RGB変換・Solutions/Tasks検出・左右割当
    │   ├── bridge/                            # カメラ中継サーバー実装群（1クラス1ファイル）
    │   │   ├── bridge_server.py / bridge_handler.py / bridge_auth.py
    │   │   ├── ws_protocol.py / mjpeg_responder.py
    │   │   ├── latest_frame_buffer.py / stream_stats_tracker.py / game_process_controller.py
    │   │   ├── tunnel_discovery.py / cloudflare_tunnel.py / localhost_run_tunnel.py
    │   │   └── bridge_cli.py / bridge_startup.py / bridge_log.py
    │   ├── sender/                            # 別PCカメラ送信クライアント実装群
    │   │   ├── frame_encoder.py               # ダミー画像生成・JPEG圧縮・ローカルカメラ取得
    │   │   └── persistent_frame_poster.py     # Keep-Alive 連続POSTクライアント
    │   ├── camera_bridge_html.py              # モバイル送信 UI HTML アセンブラ
    │   ├── mobile_assets/                     # スマホブラウザ送信 UI 静的アセット群（HTML/CSS/JS）
    │   │   └── template.html / styles.css / state_and_log.js / transport.js / camera_loop.js
    │   ├── tls_certs.py                       # LAN 自動自己署名 TLS 証明書生成・キャッシュ
    │   └── terminal_qr.py                     # ターミナル用 QR コード描画（UTF-8 / cp932 対応）
    └── presentation/                          # [Presentation層] 画面状態・UI・2.5D描画・メインループ
        ├── app_loop.py                        # Pygameイベント処理・カメラポーリング・60fpsループ
        ├── renderer.py                        # Pygame 透過オーバーレイ統合レンダラー（SlalomRenderer）
        ├── course_renderer.py                 # 2.5D コース描画ミックスイン（CourseRenderMixin）
        ├── course/                            # 2.5D 透視投影・ゲート・トンネル・エフェクト描画部品
        │   └── projection.py / zone_guides.py / rail_drawer.py / gate_drawer.py / tunnel_drawer.py / effect_drawer.py
        ├── ui_renderer.py                     # メニュー・リザルト・HUD 描画ミックスイン（UIRenderMixin）
        ├── ui/                                # リードイン・HUD・メニュー・リザルト描画部品
        │   └── lead_in_drawer.py / hud_drawer.py / menu_drawer.py / result_drawer.py
        ├── debug_renderer.py                  # F3デバッグモード（MediaPipe 21関節骨格・認識HUD描画）
        ├── states/                            # Stateパターン画面状態群（1クラス1ファイル）
        │   └── screen_state.py / menu_state.py / playing_state.py / result_state.py
        └── widgets/                           # 指ホバーUI・カード・ボタン部品群
            └── hover_ui_controller.py / stage_cards.py / minimal_button.py
```

---

## 6. 開発者向け（CLI 実行・テスト）

### 動作要件
- **OS:** Windows 10/11（macOS / Linux でも `uv` 経由で動作可能）
- **Python:** 3.12 以上（`uv` が自動管理）

### CLI からの手動セットアップ・起動
```powershell
uv sync
uv run python main.py
```

主なオプション：
- `--stage <stage_id>` : 初期選択ステージを指定（例: `--stage hard`）
- `--camera <index|url>` : カメラデバイス番号（デフォルト `0`）または中継 URL
- `--network-cam` / `--network-url <url>` : ネットワークカメラブリッジ経由で起動
- `--width <px>` / `--height <px>` : 初期ウィンドウサイズ（デフォルト `1280x720`）

### ユニットテスト実行
```powershell
uv run python -m unittest discover -s tests -v
```

---

## 7. ライセンス

本プロジェクトのソースコードおよび同梱ステージ定義は **[MIT License](LICENSE)** のもとで公開されています。著作権表示およびライセンス表記を保持する限り、商用・非商用を問わず自由に使用・改変・再配布できます。

なお、セットアップ時に別途導入される外部ライブラリおよびモデルには、それぞれのライセンスが適用されます：

- **MediaPipe / `hand_landmarker.task`**: Apache License 2.0
- **OpenCV (`opencv-python`)**: Apache License 2.0
- **NumPy**: BSD-3-Clause License
- **cryptography**: Apache License 2.0 / BSD-3-Clause License（デュアルライセンス）
- **segno**: BSD-3-Clause License
- **cloudflared**（`no_camera_tunnel.bat` 利用時のみ自動取得）: Apache License 2.0
- **pygame-ce**: LGPL v2.1（動的インポート利用のため、本プロジェクトのソースコード側へのコピーレフト伝播はありません。単一バイナリとして同梱再配布する場合のみ LGPL v2.1 の条件にご注意ください）
