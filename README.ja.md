# ochinana-ads-mcp

[![test](https://github.com/nanako-dev/ochinana-ads-mcp/actions/workflows/test.yml/badge.svg)](https://github.com/nanako-dev/ochinana-ads-mcp/actions/workflows/test.yml)

English: [README.md](README.md)

**言葉**: 道具の返事・説明・端末の文は、既定は日本語です。環境変数 `ADS_LANG=en` で英語になります。知識ベース（`kb/`）は日本語で、英語版は訳している途中です（このリポジトリにはまだ入っていません。`ADS_KB_DIR_EN` で訳のフォルダを指すと、`_manifest.json` で訳し終えたファイルだけを英語で返します）。

広告の運用を手伝う MCP サーバーです（Google 広告のほか、Meta・ChatGPT・LINEヤフー・Microsoft・TikTok・X の広告と、GA4・Search Console を読めます。Google・Meta・ChatGPT 以外は、本物のアカウントではまだ確かめていません）。MCP サーバーは、Claude などの AI から呼ぶ道具の集まりです。

使う人それぞれが、**自分が運用している広告アカウントを、自分の認証でつないで使います**。自分のコンピューターで動かします。

| 道具と AI がすること | 人がすること |
|---|---|
| 実績を読む・点検する・数字をまとめる・レポートの材料を作る・直し方の案を出す・変える案の下書きを作る | 案を見て決める。変えるときは、管理画面で行うか、自分の端末で `ochinana-ads-change` を動かして下書きを実行する |

- **AI から呼ぶ道具（MCP のサーバー）は、広告アカウントを読むだけです。** AI ができるのは、変える案の下書きを手元のファイルに書くところまでです。
  - アカウントを変える呼び出しは、別のパッケージ `ochinana_ads_change` だけが持ちます。MCP のサーバーはそれを読み込みません（テストで確かめています）。
  - それを使うのは、自分の端末で動かすコマンド `ochinana-ads-change` だけです。既定はオフで（`ADS_ENABLE_CHANGES=1` を付けたときだけ）、確認の語を打ち、上限の中のときだけ動きます。変えられるのは、除外キーワードの追加・一時停止・日予算だけです（入札・入札戦略・公開・再開はできません）。
- **読むアカウントは、自分で決めた許可リストのものだけです。** 入れてよいのは、自分が運用を任されていて、持ち主が AI の道具で扱うことを認めたアカウントです。リストに無い ID は、API を呼ぶ前に断ります。
- **鍵（認証の値）は自分の手元のファイルに置きます。** 道具にはファイルの場所だけを教えます。道具も AI も、鍵の中身を読んだり表示したりしません。
- **計算は道具がします。** AI に暗算させず、根拠の数字と出どころを一緒に返します。

Google の公式の道具ではありません。知識ベースの中身を図と表で読める運用サイト: https://nanako-dev.github.io/ads-analytics-map/

## 何ができるか

### 媒体ごと

| 媒体 | 実績を読む | レポート | 知識ベース |
|---|---|---|---|
| Google 広告 | **API で読む**（読むだけ） | API の数字から作る | あり（いちばん厚い。運用の型・ロジックツリー・Tips・用語集つき） |
| Meta 広告 | 自分のトークンで読む（道具は読むだけ。`meta_list_accounts`・`meta_get_performance`・`meta_get_daily`）。用意しなければ使わなくてよい | 管理画面から書き出した CSV から作る | あり（`media="meta"`。ロジックツリーつき） |
| LINEヤフー広告 | 自分のアプリとトークンで読む（道具は読むだけ。`lineyahoo_*`。本物のアカウントでは未確認） | 管理画面から書き出した CSV から作る | あり（`media="lineyahoo"`） |
| Microsoft 広告 | 自分の開発者トークンと OAuth で読む（道具は読むだけ。`microsoft_*`。本物のアカウントでは未確認） | 管理画面から書き出した CSV から作る | 無い |
| TikTok 広告 | 会社の開発者のアプリと長期トークンで読む（道具は読むだけ。`tiktok_*`。本物のアカウントでは未確認） | 管理画面から書き出した CSV から作る | 無い |
| X の広告 | Ads API の申し込みと OAuth 2.0（ads.read。勧める）か OAuth 1.0a（2027-01-31 まで）の鍵で読む（道具は読むだけ。`x_*`。費用と本物のアカウントでは未確認） | 管理画面から書き出した CSV から作る | 無い |
| ChatGPT の広告 | 自分の API キーで読む（道具は読むだけ。`chatgpt_*`） | 管理画面から書き出した CSV から作る | あり（`media="chatgpt"`） |

- CSV の列の名前は、各媒体の公式の列の説明に合わせています。実物の書き出しのファイルでは、まだ全部は試していません。
- Google 広告の金額は**円のアカウント向け**です。円以外のアカウントは、実績を読む道具が断ります。Meta 広告の道具は、アカウントの通貨のまま返し、円以外なら注記します。

### 道具（87 個）

| まとまり | 道具 |
|---|---|
| つなぐ・確かめる | `check_connection`（認証ファイル → API → 許可リストの各アカウントの順に確かめ、つまずいた所と直し方を返す）、`list_accounts` |
| 読む（Google 広告） | `get_performance`・`get_search_terms`・`get_keywords`・`get_ads_and_assets`・`get_generated_text`・`get_change_history` |
| 読む（Meta 広告。使うときだけ） | `meta_list_accounts`（許可リストの広告アカウント）・`meta_get_performance`（キャンペーン／広告セット／広告の期間の合計）・`meta_get_daily`（日別。全件は CSV）・`report_numbers_meta`・`meta_get_anomalies`・`meta_measure_effect`・`meta_run_checks` |
| 読む（ChatGPT の広告。使うときだけ） | `chatgpt_list_accounts`・`chatgpt_get_performance`・`chatgpt_get_daily` |
| 読む（LINEヤフー・Microsoft 広告。使うときだけ。本物では未確認） | `lineyahoo_list_accounts`・`lineyahoo_get_performance`・`lineyahoo_get_daily`・`microsoft_list_accounts`・`microsoft_get_performance`・`microsoft_get_daily` |
| 読む（TikTok 広告。使うときだけ。本物では未確認） | `tiktok_list_accounts`・`tiktok_get_performance`・`tiktok_get_daily` |
| 読む（X の広告。使うときだけ。本物では未確認） | `x_list_accounts`・`x_get_performance`・`x_get_daily` |
| 読む（GA4・Search Console。使うときだけ） | `ga4_list_properties`・`ga4_landing_pages`（LP × 参照元の成果）・`gsc_list_sites`・`gsc_search_analytics`（検索の流入） |
| 点検する | `run_checks`（入札と成果の設定・広告の有効性・表示オプション・キーワードと広告文のずれ・重複・検索語句・地域・LP の速度・広告ランクと予算で失った表示）、`audit_landing_page` |
| 変化を見る | `measure_effect`（変更の前後の差を偶然の範囲と並べる。因果は判定しない）、`get_anomalies`（いつもの水準からの外れ） |
| 見込む | `forecast_volume`（キーワードプランナー。利用権限が Basic 以上のときだけ）・`forecast_vs_actual` |
| レポート | `report_numbers`（数字の束）、`report_numbers_csv`（媒体の CSV から同じ束を作る。API は呼ばない）、`report_number_check`（文章の数字を束と突き合わせる）、`report_weekly_self`（週次の材料と骨組み）、`report_to_html`、`report_sheet_plan`・`report_sheet_check`（スプレッドシートに書く中身と照らし。シートへは書かない）、`report_monthly`（月次）・`report_external`（社外に出す用）・`report_external_check`（社外に出す前の点検） |
| 計算する（外へ送らない） | `ad_text_check`・`url_builder`・`unit_economics`・`cpa_roas_simulate`・`media_plan_simulate`・`fit_response_curve`・`budget_pace`・`image_spec_check`・`significance`・`data_needed`・`compare_variants`・`list_compare`・`feed_check`・`video_spec_check`・`video_storyboard_check` |
| 判断の記録 | `log_decision`・`list_decisions`（手元のファイルにだけ書く） |
| 決める・朝の定例 | `next_actions`（今やること最大 3 つと今はやらないこと）・`next_actions_all`（つながっている全部の媒体をまとめて）・`morning_routine`（外れ → 点検 → 今やることを全アカウントで回して記録） |
| 変える（下書きまで） | `propose_change`（変える案の下書きを作る。API は呼ばない）・`list_change_drafts`。実行は本人の端末の `ochinana-ads-change` |
| 運用の原則 | `get_principles`（`principles.md` を読む） |
| 知識ベース | `kb_overview`・`kb_search`・`kb_read`・`kb_rules`・`kb_check_claim`・`kb_quiz`・`kb_logic_tree`・`kb_kata`・`kb_tips`・`kb_glossary`（`media` で媒体を選ぶ。その媒体にまだ無い種類のメモは、無いと返す）、`kb_video_guide`（Google 広告の動画） |
| 知見カード | `get_new_intel`・`search_cards`・`match_card_to_account`（カードは同梱していない。`ADS_INTEL_DIR` で指す） |

## 要るもの

- **コンピューター**: Mac・Windows・Linux。[Python](https://www.python.org/) 3.12 以上、[uv](https://docs.astral.sh/uv/)、git。
- **Google 広告のアカウント**: 自分が運用していて、読む権限のある Google のログイン。人から預かっているアカウントは、持ち主が AI の道具で扱うことを認めているかを先に確かめます。
- **Google Cloud のプロジェクト**: 自分で 1 つ作ります。
  - 請求先アカウントをつないだプロジェクトにします。Cloud の無料トライアルのままだと、利用権限の申請が断られます。
  - Google 広告 API の利用そのものに料金はかかりません。
- **パスキー**: 許可を出す Google のログインに、パスキーを登録しておきます（Google 広告 API の決まり）。
- **AI のアプリ**: Claude Code、Claude のデスクトップアプリ、または MCP（stdio）に対応したアプリ。

## 入れ方（上から順に）

### 1. 道具を手元に置く

```bash
git clone https://github.com/nanako-dev/ochinana-ads-mcp.git
cd ochinana-ads-mcp
uv sync
uv run pytest -q
```

テストが通れば、道具は動きます。テストは本物の API を呼びません。

### 2. Google Cloud で Google 広告 API を有効にする

1. [Google Cloud のコンソール](https://console.cloud.google.com/)でプロジェクトを作ります。
2. [Google Ads API のページ](https://console.cloud.google.com/apis/library/googleads.googleapis.com)で「有効にする」を押します。

この時点の利用権限は **Test** です。読めるのはテスト用のアカウントだけです。

### 3. 利用権限を Explorer に上げる

1. Cloud の [Google Ads API の概要](https://console.cloud.google.com/google/ads-apis/overview)を開きます。
2. 「Upgrade access level」から、Explorer を申請します。多くの場合は自動で審査され、数分で通ります。

| 利用権限 | 読めるアカウント | 1 日の上限（本番のアカウント） | キーワードプランナー（`forecast_volume`） |
|---|---|---|---|
| Test | テスト用だけ | — | 使えない |
| Explorer | 本番も | 2,880 操作 | **使えない** |
| Basic | 本番も | 15,000 操作 | 使える（ブランドの確認のあとに申請） |

- 利用権限は、OAuth クライアントを持つ Cloud のプロジェクトに付きます。
- 開発者トークンは 2026-09-09 に廃止されました。発行も、設定に書くことも要りません。

### 4. OAuth の同意画面とクライアントを作る

Cloud の「Google Auth Platform」で、次の 4 つを設定します。

1. **ブランディング**: アプリの名前とサポートのメールを入れます。
2. **対象**: 「外部」を選び、**「本番」に公開**します。
   - 「テスト中」のままだと、認証が **7 日で切れます**。
3. **データアクセス**: スコープに `https://www.googleapis.com/auth/adwords` を足します。
4. **クライアント**: 「作成」で、種類「**デスクトップ アプリ**」を作り、JSON をダウンロードします。

ダウンロードした JSON はこのフォルダに入れず、手元の安全な場所に置きます。

### 5. 認証ファイルを作る（自分の端末で動かす）

```bash
uv run ochinana-ads-connect token --client-secret ~/Downloads/client_secret_XXXX.json --out ~/.config/ochinana-ads/google-ads.yaml
```

ブラウザで Google のログインと許可の画面が開くので、許可します。

- 受け取った値は認証ファイルにだけ書き、画面には出しません。
- ファイルは、本人だけが読める権限（600）で作ります。
- この道具のフォルダの中には作れません。
- マネージャー（MCC）経由で読むときは、`--login-customer-id 1234567890`（マネージャーの 10 桁）を足します。
- **AI に動かさせず、自分の端末で動かしてください。**

<details>
<summary>別の取り方（gcloud・サービスアカウント）</summary>

**gcloud で取る**（Google の推奨の 1 つ。[gcloud CLI](https://cloud.google.com/sdk/docs/install) が要る）:

```bash
gcloud auth application-default login --scopes=https://www.googleapis.com/auth/adwords,https://www.googleapis.com/auth/cloud-platform --client-id-file=~/Downloads/client_secret_XXXX.json
```

認証ファイルには、次の 2 行を書きます。

```yaml
use_application_default_credentials: true
use_proto_plus: true
```

**サービスアカウント**（Google が勧める方法）:

1. Cloud でサービスアカウントと JSON の鍵を作ります。
2. Google 広告の管理画面で、そのメールをユーザーに足します（管理 → アクセスとセキュリティ。権限は「メールのみ」以外）。
3. 認証ファイルに、次の 2 行を書きます。

```yaml
json_key_file_path: "/安全な場所/service-account.json"
use_proto_plus: true
```

見本は `google-ads.yaml.example` にあります。

</details>

### 6. 読むアカウントを選ぶ（自分の端末で動かす）

```bash
GOOGLE_ADS_CONFIGURATION_FILE_PATH=~/.config/ochinana-ads/google-ads.yaml uv run ochinana-ads-connect check
```

このログインで読めるアカウントが、マネージャーの配下も含めて一覧になります。AI に読ませるアカウントの番号を入れると、許可リストの 1 行が出ます。

```text
ADS_ALLOWED_CUSTOMER_IDS=1234567890
```

この一覧には、AI に読ませると決めていないアカウントが混じることがあります。そのため、端末にだけ出し、AI には渡しません。一覧を AI に貼らないでください。

選ぶのは、自分が運用を任されていて、持ち主が AI の道具で扱うことを認めたアカウントだけにします（運用の原則 5）。許可リストに入れるのは、使う人の責任です。

### 7. AI のアプリに登録する

`/path/to/…` と ID は、自分のものに直してください。

**Claude Code**

```bash
claude mcp add ochinana-ads -e GOOGLE_ADS_CONFIGURATION_FILE_PATH=/path/to/home/.config/ochinana-ads/google-ads.yaml -e ADS_ALLOWED_CUSTOMER_IDS=1234567890 -- /path/to/ochinana-ads-mcp/.venv/bin/ochinana-ads
```

**Claude のデスクトップアプリ**

設定ファイル `claude_desktop_config.json` の `mcpServers` に足します。

- 置き場所: Mac は `~/Library/Application Support/Claude/`、Windows は `%APPDATA%\Claude\`
- 足したら、アプリを終了して開き直します。

```json
{
  "mcpServers": {
    "ochinana-ads": {
      "command": "/path/to/ochinana-ads-mcp/.venv/bin/ochinana-ads",
      "env": {
        "GOOGLE_ADS_CONFIGURATION_FILE_PATH": "/path/to/home/.config/ochinana-ads/google-ads.yaml",
        "ADS_ALLOWED_CUSTOMER_IDS": "1234567890"
      }
    }
  }
}
```

- Windows では `command` を `C:\\path\\to\\ochinana-ads-mcp\\.venv\\Scripts\\ochinana-ads.exe` にします。
- パスは省略せず、ドライブ名や `/` から書きます。

**ほかの MCP のアプリ**

stdio のサーバーとして登録します。設定は次の 2 つです。

- コマンド: `/path/to/ochinana-ads-mcp/.venv/bin/ochinana-ads`（`python -m ochinana_ads.server` でも同じ）
- 環境変数: `GOOGLE_ADS_CONFIGURATION_FILE_PATH` と `ADS_ALLOWED_CUSTOMER_IDS`

### 8. 確かめる

AI に「**check_connection で確かめて**」と頼みます。次の 3 段を順に確かめ、つまずいた段と直し方を返します。

1. 認証ファイル（中身は開かず、有無・権限・置き場所だけ）
2. Google 広告 API
3. 許可リストの各アカウント

ほかの媒体（Meta 広告・ChatGPT の広告・LINEヤフー広告・Microsoft 広告・TikTok 広告・X の広告・GA4・Search Console）も、同じ形の段（鍵のファイル → 許可リスト → 各アカウント）を、媒体の名前の欄に返します。

- 用意していない媒体は「まだつないでいない」と、要るものを返すだけです（使わないなら、そのままでよい）。
- 各段の「確かめの度合い」に、本物のアカウントで確かめた媒体か（Meta・ChatGPT）、公式の仕様と模擬の応答のテストだけで作った媒体か（LINEヤフー・Microsoft・TikTok・X・GA4・Search Console）を出します。
- 読むアカウントは、媒体ごとに自分の端末で選びます（`uv run ochinana-ads-connect check --media meta` など。`--media` は `meta`・`chatgpt`・`lineyahoo`・`microsoft`・`tiktok`・`x`・`ga4`・`gsc`）。一覧には勤務先などのアカウントが混じることがあるので、AI に貼らないでください。
- 媒体ごとの用意の仕方は、下の「Meta 広告を読む」などの節にあります。

「つながった」と出れば終わりです。続けて「list_accounts で読めるアカウントを見せて」と頼むと、名前・通貨・タイムゾーンが出ます。

## Meta 広告を読む（使うときだけ）

Meta 広告は、自分の広告アカウントを、自分で作ったトークンで読みます。読むだけで、広告を変える呼び出しはありません（道具が送るのは GET だけ）。使わないなら、この節は飛ばしてかまいません。

守りは 3 つ重ねます。

1. 道具は GET だけを送り、広告を変える呼び出しを持たない（テストで確かめている）
2. システムユーザーへの広告アカウントの割り当てを「パフォーマンスを確認」（レポートと広告を見る）だけにする。「キャンペーンを管理」「広告アカウントの管理」は付けない。トークンに書き込みの権限が付いていても、これで広告を変えられない
3. トークンを `ads_read` だけにできるアプリなら、そうする（できないアプリがある）

`check_connection` は、トークンに書き込みの権限が付いているとき、止めずに注記を出します。

1. Meta の開発者として登録し（developers.facebook.com）、アプリを作る。ユースケースは「Measure ad performance data with Marketing API」
2. ビジネス設定でシステムユーザーを作り、そのアプリと、読む広告アカウントを割り当てる。広告アカウントのスイッチは「パフォーマンスを確認」だけにする
3. システムユーザーでトークンを作る。期限は「60日間」がおすすめ（切れる前に作り直す）。権限は、アプリによっては `ads_management` と `ads_read` が最初から付いていて外せない（Marketing API のユースケースのアプリで、2026-11-25 に画面で確認）。`ads_read` だけにできるアプリなら、そうする
4. トークンを 1 行だけ書いたファイルを、このフォルダの**外**（例 `~/.config/ochinana-ads/meta-ads-token`）に置き、`chmod 600` にする。チャットには貼らない
5. AI のアプリの設定（環境変数）に `META_ADS_TOKEN_FILE=そのファイルの場所` を足す
6. 自分の端末で、読む広告アカウントを選ぶ（一覧は AI に貼らない）

```bash
uv run ochinana-ads-connect check --media meta
```

7. 出た 1 行（`ADS_ALLOWED_META_ACCOUNT_IDS=…`）を設定に足し、AI のアプリを起動し直して、「check_connection で確かめて」と頼む

- 道具は鍵を、呼ぶ直前にだけファイルから読み、`Authorization: Bearer` のヘッダーで送ります。URL・返事・CSV・エラーの文には出しません。
- 返す列は、表示・リーチ・クリック(すべて)・リンククリック・CTR(リンク)・CPC(リンク)・CPM・消化金額・結果・結果の単価です。
- 返事には次の注記が付きます。
  - 「結果」の数え方は、目的と設定で決まります（種類の違う結果は合計しません）。
  - 窓は広告セットのアトリビューション設定に従います。計上日は mixed です。
  - 直近 28 日の数字はまだ動きます。
- 呼び出しの上限のヘッダーが 80% を超えたら、少し待ってから続けます。
- 本物の広告アカウントで、鍵を `Authorization: Bearer` のヘッダーで送る形が通ることを確かめました（2026-11-26）。配信のあるアカウントでの「結果」の中の形は、まだ確かめていません。

- Meta の数字は、Google と同じ仕組みにも流せます: `report_numbers_meta`（レポートの数字の束。`report_number_check` で突き合わせる）・`meta_get_anomalies`（いつもの水準からの外れ。成果は計上日が mixed なので 2 日前で見る）・`meta_measure_effect`（変更の前後。因果は判定しない）・`meta_run_checks`（Meta 用の小さな点検 5 個。しきい値の出どころと、公式の数字でないものは目安と書く）。
- 束の「コンバージョン」は Meta の「結果」です。結果の種類が 2 つ以上あるときは束を作らず、`result_kind` で 1 つ選ぶよう返します。コンバージョン値は入らないので、ROAS は出ません。

## ChatGPT の広告を読む（使うときだけ）

| 道具 | 中身 | 引数 |
|---|---|---|
| `chatgpt_list_accounts` | ChatGPT の広告の許可リスト（環境変数 `ADS_ALLOWED_CHATGPT_ACCOUNT_IDS`、`adacct_…`）の広告アカウントの ID・名前・通貨・タイムゾーン・状態・審査 | なし |
| `chatgpt_get_performance` | キャンペーン／広告グループ／広告の期間の合計。表示・クリック・CTR・CPC・CPM・費用・成果・成果の単価・クリック後 CVR・売上（購入）・ROAS（購入）と注記 | `account_id`, `start`, `end`, `level`, `top_n`, `click_window_days`, `view_through_days`, `time_basis` |
| `chatgpt_get_daily` | 上を日別に（`time_granularity=daily`）。1 日ごとの合計を返し、全件は `out/` に CSV | `account_id`, `start`, `end`, `level`, `click_window_days`, `view_through_days`, `time_basis` |

- 呼ぶのは GET だけで、呼べる道は `GET /v1/ad_account`・`GET /v1/ad_accounts`・`GET /v1/ad_account/insights` の 3 つに絞っている（`ochinana_ads/connectors/chatgpt.py`）。公式の文書に「読み取り専用のキー」という言葉は出てくるが、作り方の記載は無い（△。2026-11-30 の確認）。そのため、読むだけは道具のコードで守る（GET だけ・決まった道だけ）。
- 鍵は、本人が Ads Manager の「設定 > 一般 > API キー」で作った Advertiser API キー。1 行だけ書いたファイルをこのフォルダの外（例 `~/.config/ochinana-ads/chatgpt-ads.key`）に置いて `chmod 600` にし、場所を `ADS_CHATGPT_KEY_FILE` に入れる。道具は呼ぶ直前に読み、`Authorization: Bearer` で送る。コンバージョン API キーとは別物。
- キー 1 本は広告アカウント 1 つに効く。道具は読む前に、キーの広告アカウントが指定の ID と同じかを確かめ、違えば読まない。
- 許可リストの広告アカウントを選ぶのは、本人が端末で `uv run ochinana-ads-connect check --media chatgpt` を動かして行う。`check_connection` にも ChatGPT の広告の段が付く。
- 成果は既定でクリック 30 日＋ビュー 1 日（公式の既定）。Google の「コンバージョン」と並べるときは `view_through_days=0` で取る。
- 列と注記の根拠は `kb/ChatGPT広告の基礎/65_APIとレポートの取り出し.md` と公式（learn.chatgpt.com/ads/api-overview・learn.chatgpt.com/ads/reporting・developers.openai.com/ads/openapi.json 版 2.3.0）。本物の広告アカウントで、アカウントの情報と、期間の合計・日別の成果（キャンペーン単位）が読めることを確かめた（2026-12-01）。広告グループ・広告の単位と、成果が付いているアカウントでの形は、まだ確かめていない。
- 売上の列を読むので、開始日は 2026-04-15 以降にする（それより前を含むと、API が 400 で断る。2026-12-01 に確かめた）。

## LINEヤフー広告を読む（使うときだけ。本物のアカウントでは未確認）

| 道具 | 中身 | 引数 |
|---|---|---|
| `lineyahoo_list_accounts` | 許可リスト（`ADS_ALLOWED_LINEYAHOO_ACCOUNT_IDS`）の広告アカウントの ID・媒体（検索／ディスプレイ）・名前・状態 | なし |
| `lineyahoo_get_performance` | キャンペーン／広告グループ／広告の期間の合計。表示・クリック・CTR・CPC・費用・コンバージョン・CVR・CPA・コンバージョン（全て）・価値（ディスプレイはクリック経由も）と注記 | `account_id`, `start`, `end`, `level`, `top_n` |
| `lineyahoo_get_daily` | 上を日別に（`DAY`）。1 日ごとの合計を返し、全件は `out/` に CSV | `account_id`, `start`, `end`, `level` |

- LINEヤフー広告 API は、一覧もレポートも **POST の仕様**。そこで `ochinana_ads/connectors/lineyahoo.py` は、決まった 6 つの操作（`BaseAccountService/get`・`AccountService/get`・`ReportDefinitionService/add・get・download・remove`）とトークンの発行の URL にだけ POST し、ほかの URL・メソッドは送らずに断る。
- レポートは、アカウントに**レポートの定義（ジョブ）を作って読み、読み終えたら（失敗しても）そのジョブを消します**（`add` と `remove`。消すのはこの道具が作ったジョブだけで、広告の設定は変えません）。消せなかったときは「注意」に出すので、管理画面のレポートの一覧から手で消してください。
- 鍵は `ADS_LINEYAHOO_TOKEN_FILE` が指す JSON から呼ぶ直前に読む。1 時間のアクセストークンは毎回作ってメモリにだけ置く。
- ID は検索とディスプレイで別なので、`search:1234567` か `display:7654321` と書く。
- 列と注記の根拠は `kb/LINEヤフー広告の基礎/65_APIとレポートの取り出し.md`。

鍵・アプリの作成・申し込みは本人が行う。AI は作らない、貼らない、読まない。

1. LINEヤフー広告の申し込みが済んでいることを確かめる。
2. ルート MCC の管理権限を持つビジネス ID で、広告管理ツールのベースアカウントにルート MCC を選び、右上の「ツール」→「LINEヤフー広告 API お申し込み」→ 案内どおり入力 → 利用約款を読んで同意する（無料。企業単位で 1 つ）。「登録完了のお知らせ」のメールを待つ。
3. API 管理ツール（https://connect-business.yahoo.co.jp/cooperation/ ）の「登録アプリケーション」→「登録」で、名前・説明・リダイレクト URI（手元だけなら `oob`）を入れ、クライアント ID とシークレットを得る。6 か月使わないとアプリが消えることがある。
4. **読むだけにするため、広告アカウントの「参照権限」だけを持つビジネス ID を用意する**（スコープは `yahooads` の 1 つだけで、読み取り専用のスコープは無い。権限で絞るのが二重の守り）。
5. そのビジネス ID でブラウザから `https://biz-oauth.yahoo.co.jp/oauth/v1/authorize?response_type=code&client_id=…&redirect_uri=oob&scope=yahooads&state=…` を開いて認可し、出た認可コード（10 分で切れる）を、手元の端末で `https://biz-oauth.yahoo.co.jp/oauth/v1/token` に **POST**（本文に grant_type=authorization_code・client_id・client_secret・redirect_uri・code）して、更新トークンを得る。更新トークンは期限なし。
6. 次の形の JSON を、この道具のフォルダの外に置き、`chmod 600` にする。

   ```json
   {"client_id": "…", "client_secret": "…", "refresh_token": "…"}
   ```

7. AI のアプリの設定（環境変数）に `ADS_LINEYAHOO_TOKEN_FILE=そのファイルの場所` を足す。
8. 端末で `uv run ochinana-ads-connect check --media lineyahoo` を動かし、読む広告アカウントを選ぶ。出た 1 行（`ADS_ALLOWED_LINEYAHOO_ACCOUNT_IDS=search:…,display:…`）を設定に足す。
9. 一覧に「ベースアカウント …」と出たアカウントは、その数字を `ADS_LINEYAHOO_SEARCH_BASE_ACCOUNT_ID`（検索）か `ADS_LINEYAHOO_DISPLAY_BASE_ACCOUNT_ID`（ディスプレイ）にも足す（`x-z-base-account-id` に入る。無ければ広告アカウントの ID をそのまま使う）。
10. AI のアプリを起動し直し、「check_connection で確かめて」と頼む。
11. 止めたいときは、API 管理ツールの承認済みアプリから解除するか、`https://biz-oauth.yahoo.co.jp/oauth/v1/revoke` にトークンを送る。

- API の版は既定で v20。v21（12/9 の予定）に上げるときは `ADS_LINEYAHOO_API_VERSION=v21`（項目の変わり目を確かめてから）。

## Microsoft 広告を読む（使うときだけ。本物のアカウントでは未確認）

| 道具 | 中身 | 引数 |
|---|---|---|
| `microsoft_list_accounts` | 許可リスト（`ADS_ALLOWED_MICROSOFT_ACCOUNT_IDS`）のアカウントの ID・名前・アカウント番号・状態 | なし |
| `microsoft_get_performance` | キャンペーン／広告グループ／広告の期間の合計。表示・クリック・CTR・CPC・費用・コンバージョン・CVR・CPA・コンバージョン（全て）・収益と注記 | `account_id`, `start`, `end`, `level`, `top_n` |
| `microsoft_get_daily` | 上を日別に（`Aggregation=Daily`）。1 日ごとの合計を返し、全件は `out/` に CSV | `account_id`, `start`, `end`, `level` |

- Bing Ads API の REST も、読み取りの操作が **POST の仕様**。`ochinana_ads/connectors/microsoft.py` は、`AccountsInfo/Query`（GetAccountsInfo）・`GenerateReport/Submit`・`GenerateReport/Poll` とトークンの発行の URL にだけ POST する。レポートのファイルは、Poll が返す 5 分だけ使える URL から、鍵を付けずに GET で落とす。
- コンバージョンは `ConversionsQualified`（古い `Conversions` 列は 2022 年に廃止。公式は「統合した値を返すが、不正確なことがある」と書くので使わない）。

1. Microsoft 広告の **Super Admin** で、開発者の設定（https://ads.microsoft.com/cc/Settings/DevSettings ）から開発者トークンを申請する（ユニバーサルのトークン 1 つでよい）。
2. Microsoft Entra（Azure）の「アプリの登録」でアプリを登録する。対応するアカウントの種類は「任意の組織のディレクトリと個人の Microsoft アカウント」。手元で使うだけならネイティブ（公開クライアント）で、リダイレクト URI は `https://login.microsoftonline.com/common/oauth2/nativeclient`。
3. **読むだけにするため、同意に使うユーザーを Microsoft 広告で「閲覧者（Viewer）」の役割にする**（公式の表では Viewer は「読み取りだけ。全サービスの読み取りの操作が使える」。スコープは `msads.manage` の 1 つだけで、読み取り専用のスコープは無い）。
4. そのユーザーでブラウザから `https://login.microsoftonline.com/common/oauth2/v2.0/authorize?client_id=…&scope=openid%20profile%20https://ads.microsoft.com/msads.manage%20offline_access&response_type=code&redirect_uri=…&state=…&prompt=login` を開いて同意し、出た code を、手元の端末で `https://login.microsoftonline.com/common/oauth2/v2.0/token` に POST して更新トークンを得る。
5. 管理画面の「キャンペーン」の URL の `cid=…`（顧客 ID）と `aid=…`（アカウント ID）を控える。英数字の「アカウント番号」は使わない。
6. 次の形の JSON を、この道具のフォルダの外に置き、`chmod 600` にする（Web アプリとして登録したときだけ `client_secret` も入れる）。

   ```json
   {"client_id": "…", "refresh_token": "…", "developer_token": "…", "customer_id": "…"}
   ```

7. AI のアプリの設定に `ADS_MICROSOFT_TOKEN_FILE=そのファイルの場所` を足す。
8. 端末で `uv run ochinana-ads-connect check --media microsoft` を動かし、読むアカウントを選ぶ。出た 1 行（`ADS_ALLOWED_MICROSOFT_ACCOUNT_IDS=…`）を設定に足す。
9. AI のアプリを起動し直し、「check_connection で確かめて」と頼む。

- Microsoft は、トークンを作るときに新しい更新トークンを返すことがあり、公式は「古いものを捨てて置き換える」と書く。道具は、そのときだけ同じファイルの `refresh_token` を書き換える（ほかの項目はそのまま、権限は 600）。公開クライアントの更新トークンは 90 日などで切れる。パスワードを変えると切れることもある（そのときは 4 からやり直す）。
- ネイティブのアプリの更新トークンは、取った端末でしか更新できないと公式は書く。トークンは道具を動かす同じコンピューターで取る。

## TikTok 広告を読む（使うときだけ。本物のアカウントでは未確認）

TikTok API for Business の Marketing API で、広告アカウントの情報と成果のレポートを読みます。この道具からキャンペーンなどは変えられません。

### 誰が使えるか

- 開発者の登録は**会社だけ**です。会社のドメインのメールと、会社のサイト（公開され、内容がそろい、メールのドメインと合うもの）が要ります。公式に「個人のアカウントや個人の開発者は、いまは受け付けられない」とあります。（本文: register-as-a-developer）
- 登録の種別は Technology Company・Direct Advertiser・Agency の 3 つです。自社の広告を自分で運用する会社は Direct Advertiser です。（本文）
- 会社として登録するときは、会社のドメインのメールと会社のサイトが条件に合うかを、先に確かめます。

### 審査と日数

| 段 | 日数 | 出どころ |
|---|---|---|
| 開発者の登録の審査 | 3 営業日で結果を知らせる | 本文: register-as-a-developer |
| 開発者アプリの審査 | 2〜3 営業日 | 本文: create-a-developer-app |
| あとで権限を足すとき | 2〜3 営業日 | 本文: app-permissions |

- アプリは 1 人の開発者で 5 つまで。リダイレクト URL は 10 個まで（localhost も可）。（本文）
- アプリの説明には、使い道と、社内だけで使うかを書くよう求められます。（本文）

### 認証の流れ

1. アプリの「広告主の承認 URL」を、広告主（自分）がブラウザで開く。
2. 権限の一覧を見て、規約（Platform Service Agreement）に同意し、広告アカウントのメールに届く確認コードで本人確認する。
3. リダイレクト URL に `auth_code` が付いて返る。`auth_code` は **1 時間・1 回だけ**有効。
4. `auth_code` とアプリの `app_id`・`secret` で `/oauth2/access_token/` を呼ぶと、**長期アクセストークン**が返る。**期限はありません**。広告主が承認を取り消すか、`/oauth2/revoke_token/` で無効になります。
5. 応答には `access_token`・`advertiser_ids`（触れる広告アカウント）・`scope`（権限の番号）が入ります。

（どれも本文: marketing-api-authorization・marketing-api-authentication・generic-authentication）

- API を呼ぶときは `Access-Token` ヘッダーでトークンを送ります。（本文: 各端点の Request）
- 短期のアクセストークン（`/oauth/token/` で更新する型）もありますが、期限と使い分けは**未確認**です（目次にはあるが本文を読んでいない）。

この道具の手順は、1〜4 を本人が自分で行い、トークンを受け取るところまでです。**この道具は auth_code の交換もしません**（`secret` を扱わないため）。

### 読むだけの権限

アプリを作るときの権限（Scope of permission）は、次の 2 つだけを選びます。（本文: permission-scope）

- Ad Account Management > Ad Account Information > **Read Ad Account Information**（`/advertiser/info/`）
- Reporting > **Consolidated Report**（`/report/integrated/get/`）

この 2 つなら、キャンペーン・広告グループ・広告を作る・変える権限は付きません。ただし Consolidated Report には、非同期レポートの作成やレポートの配信の登録（`/report/subscription/subscribe/` など）も入ります。広告そのものは変えませんが、純粋に読むだけの権限ではありません。この道具はそれらを呼びません。（本文）

使える端点は、アプリで申し込んだ権限ではなく、**広告主が承認で認めた権限**で決まります。（本文）

### 鍵のファイルの形（この道具の決まり）

```json
{"access_token": "（長期アクセストークン）", "advertiser_ids": ["（広告アカウント ID）", "…"]}
```

- `/oauth2/access_token/` の応答の `data` の `access_token` と `advertiser_ids` を、そのまま写します。`scope` があってもかまいません。アプリの `secret` は**入れません**。
- トークンだけを 1 行で書いた形でも読めます。そのときは端末の一覧（`connect check --media tiktok`）が使えないので、許可リストに広告アカウント ID を直接書きます。
- この道具のフォルダの外に置き、`chmod 600` にして、場所を `ADS_TIKTOK_TOKEN_FILE` に入れます。
- 許可リストは `ADS_ALLOWED_TIKTOK_ADVERTISER_IDS`（数字のカンマ区切り）。本人が端末で `ochinana-ads-connect check --media tiktok` を動かすと、選んだ ID から 1 行を作ります。

公式の広告主の一覧の端点（`GET /oauth2/advertiser/get/`）は、`app_id` と `secret` を URL の引数で送る仕様です。鍵を URL に付けない守りに合わないので、この道具は使いません。（本文: get-authorized-ad-accounts）

### 呼ぶ端点（GET だけ）

| 端点 | 使い道 | 出どころ |
|---|---|---|
| `GET /open_api/v1.3/advertiser/info/` | 広告アカウントの名前・通貨・タイムゾーン・状態 | 本文: get-ad-account-details |
| `GET /open_api/v1.3/report/integrated/get/` | 同期レポート（report_type=BASIC） | 本文: run-a-synchronous-report |

- レポートの引数: `advertiser_id`・`report_type`・`data_level`（`AUCTION_ADVERTISER`／`AUCTION_CAMPAIGN`／`AUCTION_ADGROUP`／`AUCTION_AD`）・`dimensions`・`metrics`・`start_date`・`end_date`（両端を含む、広告アカウントの時間帯）・`page`・`page_size`（1〜1,000）。配列は JSON の文字列で送ります。（本文）
- 期間: 日別（`stat_time_day`）は **30 日まで**、日を含まない合計は **365 日まで**。（本文）
- ページ送り: 応答の `page_info.total_page` まで `page` を上げます。（本文）
- 広告が **2 万件**を超えると上位 2 万件だけ返り、`X-Tt-Ads-Throttle` ヘッダーで知らせます。（本文）
- 削除したキャンペーンなどは、既定の絞り込み（`STATUS_NOT_DELETE`）で入りません。（本文）
- 管理画面から落とした表は非同期レポートと同じ数え方で、同期レポートとは合わないことがあります。（本文）
- 指標の名前: `spend`・`impressions`・`clicks`（遷移先へのクリック）・`ctr`・`cpc`・`cpm`・`reach`・`frequency`・`conversion`（選んだ最適化のイベントの数）・`cost_per_conversion`。値はどれも文字列で、意味の無い値は `-`。（本文: basic-reports-supported-metrics）
- `ctr` などの値の形（1.23 ＝ 1.23% か 0.0123 か）は**未確認**です。だからこの道具は CTR・CPC・CPM・CPA を、表示・クリック・費用・コンバージョンから自分で計算します。

### 上限

| 段階 | 回/秒 | 回/分 | 回/日 |
|---|---|---|---|
| Basic（既定） | 10 | 600 | 864,000 |
| Advanced | 20 | 1,200 | 1,728,000 |
| Premium | 30 | 1,800 | 2,592,000 |
| Ultimate | 50 | 3,000 | 4,320,000 |

- アプリごと・端点ごとの上限です。超えると本文の `code` が 40100。毎分の上限なら 5 分待ち、毎日の上限は UTC の 0 時に戻ります。広告アカウントごとの上限に当たると 40133。（本文: rate-limits・return-codes）
- この道具が 1 回に呼ぶのは、広告アカウントの詳細 1 回とレポートのページの数だけなので、ふつうは届きません。

### 費用

- API の利用料は、公式の本文に記載が見つかりませんでした（**未確認**）。第三者の記事は無料と書きますが、公式ではありません。広告費は別です。

### エラーの形

- HTTP 200 でも、本文の `code` が 0 以外なら失敗です。本文は `code`・`message`・`request_id`。0 は成功、20001 は一部成功。（本文: return-codes）
- よく出るもの: 40001・40125（権限）、40002（引数）、40100・40016・40133（上限）、40102・40104・40105（トークン）、40106・40119（トークンと広告主が合わない）、40300・40301（広告主が無い）、5xxxx（TikTok 側）、60001（保守中）。（本文）
- 問い合わせのときは `request_id` を伝えます。この道具はエラーの文に `request_id` を付けます（トークンは消す）。

### 通貨・タイムゾーン・遅れ

- 金額は広告アカウントの通貨のまま（ISO 4217）。精度は JPY が 1、USD が 0.01。（本文: currency-specific-precision・get-ad-account-details）
- 日付は広告アカウントの時間帯です。`/advertiser/info/` の `display_timezone`（例 Asia/Tokyo）を返事の頭に出します。（本文）
- 費用・表示・クリック・コンバージョンはふつう 30 分（まれに 2 時間以上）遅れ、翌日に直ります。毎日 12:00（UTC）に直しが走るので、その後に取るのがよいとあります。リーチなどの人数の指標は 16 時間。（本文: data-latency-for-reports）

### 版

- いま作ったのは v1.3 です。v1.3 は「終わりは未定」。（本文: timelines）
- 2026-10-23 にレポートの **v2.0** が出ました（基本・オーディエンス・DSA が 1 つの Ad Report にまとまる、1 回に 20 広告主まで、週・月の次元、名前が単数形にそろう）。v2.0 の API リファレンスにはまだ `/advertiser/info/` が無いので、v1.3 で作りました。（本文: changelog/v2.0・api-reference/v2.0）

### まだ確かめていないこと

- 本物のアカウントでは一度も呼んでいません。応答の形は公式の例にそろえた模擬の応答で確かめました。
- API の利用料、`ctr` などの値の形、`/advertiser/info/` に一度に渡せる ID の数、広告アカウントの `status` の値の一覧（`STATUS_ENABLE` だけ確かめた）、短期トークンの決まり。

---

### 使う人が決めること（TikTok）

1. **会社として開発者に登録するか。** 個人は不可。会社のメールのドメインと会社のサイトが条件に合うかを、本人が確かめる。
2. **広告主の一覧の端点（`/oauth2/advertiser/get/`）を使わない形でよいか。** `secret` を URL に付ける仕様なので使わず、鍵のファイルに `advertiser_ids` を一緒に置いてもらう形にした。
3. **権限の選び方。** Consolidated Report にはレポートの配信の登録なども入るので、純粋に読むだけではない。この道具は呼ばないが、トークン自体はそれができる。
4. **v1.3 のままでよいか。** レポートの v2.0 が 2026-10-23 に出た。v1.3 の終わりは未定。v2.0 に移るなら、`/advertiser/info/` の扱いを確かめてから。

## X の広告を読む（使うときだけ。本物のアカウントでは未確認）

**誰が使えるか・申し込み**
- X の開発者のアカウント（console.x.com）を作り、アプリを作り、アプリごとに「Ads API Access Form」で申し込む。【本文】
  https://docs.x.com/x-ads-api/getting-started/step-by-step-guide
- 申し込みの項目: 会社・会社の X アカウント・市区・都道府県・担当者（名前・役職・メール・電話）・Developer App ID・使う目的。【画面】
  https://help.x.com/en/forms/xdev/conversion-api-request（docs.x.com/forms/ads-api-access の飛び先）
- 個人で申し込めるか、会社が要るかは書かれていない。項目は「会社」を前提にしている。【未確認】
- 有料の開発者のプランが要るか: 開発者のアカウントそのものは従量課金（月額なし）で、クレジットは前払い。
  Ads API を使うのにクレジットの購入が要るかは書かれていない。【未確認】

**審査**
- 最大 3 営業日。【本文】https://docs.x.com/x-ads-api/introduction
- 区分は Conversion Only と Standard Access（Analytics・Campaign Management・Creatives・Custom Audiences・Conversion を read & write）。
  **申し込みの区分に、読むだけのものは無い。**（2023 年 7 月より前の申し込みには Analytics の Read-only があった）【本文】
  これは申し込みの区分の話。鍵の側は、OAuth 2.0 のスコープを ads.read だけにすれば読むだけにできる（下の「認証」）。
  Ads API の規約（2025-02-23 発効）には、X が read か read/write を決めるとある。【本文】
- 承認のあと、トークンを作る（OAuth 1.0a なら Access Token を作り直す）。【本文】

**認証**（道は 2 つ。勧めるのは OAuth 2.0）
- X は OAuth 1.0a の利用者の認証を終える。**アプリは 2027-01-31 までに OAuth 2.0 へ移り、その後は OAuth 1.0a の署名の要求は通らない。**
  Ads API（ads-api.x.com）も OAuth 2.0 の利用者のトークンを受け、署名の代わりに `Authorization: Bearer` を送る。【本文】
  https://docs.x.com/fundamentals/authentication/oauth-2-0/oauth-1-0a-token-exchange
  （食い違い: Ads API の認証の頁 https://docs.x.com/x-ads-api/fundamentals/making-authenticated-requests は、まだ OAuth 1.0a だけを書く）
- 基の URL は https://ads-api.x.com、版は /12/。【本文】
- どちらの道でも、道具は Ads API に GET だけを送る（コードで守る。テストで確かめている）。

*OAuth 2.0（ads.read。勧める）*
- スコープを `ads.read` と `offline.access` だけにする（`ads.write` を入れない）と、**鍵の側でも読むだけ**になる。
  1.0a の「Ads read」の権限は ads.read に対応する。【本文】https://docs.x.com/x-ads-api/mcp
- トークンの取り方（道具はサインインをしない。本人が行う）:
  ① 認可コードの流れ（PKCE。code_challenge_method は S256 か plain）でサインインし、`ads.read offline.access` を選ぶ。
  ② すでに OAuth 1.0a のトークンがあれば、公式の「1.0a のトークンを OAuth 2.0 に交換する」手順で換える（交換したトークンは offline.access を必ず含む）。【本文】
  https://docs.x.com/fundamentals/authentication/oauth-2-0/authorization-code
- アクセストークンは **2 時間**で切れる。offline.access が無いと更新トークンが出ず、作り直せない。【本文】
- 更新トークンは**約 6 か月で、1 回限り**。作り直すたびに新しい更新トークンが返り、送った古いものは効かなくなる。【本文】
- 道具は、アクセストークンが切れる 5 分前か 401 が返ったときに、更新トークンで作り直す。
  送る先は `POST https://api.x.com/2/oauth2/token` だけ（値は本文に入れ、URL に付けない。confidential のアプリは Basic、public のアプリは本文の client_id）。
  新しい値は、鍵のファイルの access_token・refresh_token・expires_at・scope だけに書く（ほかの項目はそのまま。権限は 600）。
- X は（アプリ × 利用者）ごとに**生きた承認を 1 つだけ**持つ。別の道具（公式の X Ads MCP など）で同じアプリにサインインすると、
  この道具のトークンが取り消される。**この道具専用のアプリにする。**【本文】
- `ads.read` のトークンで、道具が呼ぶ 9 つの道（accounts・stats など）がどれも読めるかは、公式に端点ごとの一覧が無い。【未確認】

*OAuth 1.0a（2027-01-31 まで）*
- 要求ごとに署名した OAuth 1.0a（HMAC-SHA1）の Authorization ヘッダーを付ける。【本文】
- 4 つの値: API Key（consumer key）・API Key Secret（consumer secret）・Access Token・Access Token Secret。
  アプリの Access Token は、アプリの持ち主のアカウントで使える（1 人で使うなら 3-legged の流れは要らない）。トークンに期限は無い。【本文】
- 1.0a には読むだけのスコープが無い。読むだけに近づける手立て:
  - アプリの権限（OAuth 1.0a）には Read only がある。【本文】ただし Ads API がそれで読めるかは書かれていない。【未確認】
  - 広告アカウントの役割を Campaign analyst（キャンペーンと統計を見るだけ）にしたユーザーのトークンを使う。【本文（役割の説明）】
    API がこの役割でも統計を返すかは本物で確かめる。【未確認】

**鍵のファイル**（`ADS_X_CREDENTIALS_FILE` が指す。この道具のフォルダの外に置き、chmod 600。値は架空）

OAuth 2.0（勧める）:

```json
{
  "access_token": "（アクセストークン）",
  "refresh_token": "（更新トークン）",
  "client_id": "（OAuth 2.0 の Client ID）",
  "client_secret": "（confidential のアプリだけ。public のアプリは書かない）",
  "expires_at": 1798000000,
  "scope": "ads.read offline.access"
}
```
- `access_token` が要る。`refresh_token` と `client_id` があれば、切れたときに道具が作り直す。
- `expires_at` は切れる時刻（UNIX 秒）。分からなければ書かなくてよい（そのときは 401 が返ったときに作り直す）。
- `scope` は取ったときのスコープ。書いておくと `check_connection` に出る。

OAuth 1.0a（2027-01-31 まで）:

```json
{
  "consumer_key": "（API Key）",
  "consumer_secret": "（API Key Secret）",
  "access_token": "（Access Token）",
  "access_token_secret": "（Access Token Secret）"
}
```
  （`api_key`・`api_key_secret` の名前でも読む）
- consumer key・consumer secret・access token secret のどれかがあると、OAuth 1.0a の鍵とみる。2 つを 1 つのファイルに混ぜない。
- 値は返事・エラーの文・CSV・URL に出さない。`check_connection` の X の段に、鍵の方式（OAuth 2.0 か 1.0a か）とスコープが出る。
- 許可リスト: `ADS_ALLOWED_X_ACCOUNT_IDS=広告アカウント ID,…`（英数字。端末で `ochinana-ads-connect check --media x` を動かすと 1 行を作る）。

**上限**【本文】https://docs.x.com/x-ads-api/fundamentals/rate-limiting ・ https://docs.x.com/x-ads-api/analytics
- 同期の統計: 250 回/15 分。広告アカウントの ID 付きの読み取り: 10,000 または 2,000 回/15 分。ID の無い GET accounts: 5 回/15 分。
- 同期の統計は 1 回 7 日まで・対象は 20 個まで・置き場所は 1 つずつ。この道具は 7 日ずつ・20 個ずつに分けて呼び、
  1 回の道具で 120 回を超えそうなら呼ぶ前に断る。期間は 31 日まで（長い期間は非同期の統計の POST が要り、作っていない）。
- 429 は x-rate-limit-reset の時刻まで、503 は retry-after まで待つ（守らないと止められることがある）。
- 上限は上げてもらえない。【本文】

**費用**
- **未確認。** X API の料金の頁（https://docs.x.com/x-api/getting-started/pricing 【本文】と
  https://developer.x.com/#pricing 【画面】）は X API v2 の従量課金（ポストの読み取り 1 件 $0.005 など）だけで、
  Ads API の項目が無い。Ads API の規約にも、X が利用料を取る条項は見当たらない。
  Ads API が無料か、クレジットを使うかは、申し込みのときに X に確かめる。

**数字の決まり**【本文】
- 金額はマイクロ（1,000,000 で割る）。通貨はキャンペーン・広告グループ・支払い方法の currency（広告アカウントには無い）。JPY は小数なし。
- 日時は UTC で返る。日の区切りは広告アカウントの時間帯の 0 時で、オフセットは今日のものを使う。API の end_time は含まない。
- 指標は 24 時間で確定。費用だけ 3 日ほど見込みで、14 日まで変わる（減ることがある）。
- clicks はいいね等のクリックも含む。Google と並べるならリンクのクリック（url_clicks）。
- コンバージョンは公式の式（custom・site_visits・sign_ups・downloads・purchases の合計）。CVR の公式の式は表示あたり。
- 管理画面と合わせるには、置き場所を 3 つ（ALL_ON_TWITTER・SPOTLIGHT・TREND）足す（placements='all'）。

**本物のアカウントで確かめること**
- 成果の指標（conversion_* の JSON）の形。いまは metric の配列を件数として読み、読めなければ 0 にせず注記する。売上（sale_amount）は出していない。
- active_entities の上限の分類。Read only のアプリの権限・Campaign analyst の役割で GET が通るか。Ads API の費用。
- `ads.read` の OAuth 2.0 のトークンで 9 つの道が読めるか。トークンの作り直し（POST）が本物で通るか。

**規約で気をつけること**（Ads API の規約 8.4 条・Exhibit A-1・A-2【本文】。この道具は使う人の内部の利用を前提にしていて、他社に出す画面は作っていない）
https://docs.x.com/developer-terms/ads-api-agreement
- **受け取ったデータを残す期間（8.4 条）**: X から受け取ったデータ（規約の言葉では X Materials。指標などのデータを含む）は、
  正当な業務上の必要が無くなったら消す。遅くとも「最初に受け取ってから 90 日」か「契約が終わってから 30 日」の早いほうまでに消す。
  X から書面（メールでよい）で求められたら、すぐに消す。まとめた数字や自社の広告のデータを外す例外は書かれていない。【本文】
  - この道具が out/ に書く X の CSV（`x_performance_*.csv`・`x_daily_*.csv`）も、**取得から 90 日をこえて残さない。**
  - その数字を写したレポート・スプレッドシート・メモも当たりうる〔推測〕。長く残す日次のシートに X の行を積み上げない。
  - 自社の広告を自社で見る使い方にもこの条が当たるかは、規約に書き分けが無い。【未確認】当たる前提で扱う。
- 他社向けのサービスで X の数字を見せるときは、目的ごとの X の指標（CPE・CPF など）を必ず並べる、という表示の決まりがある。
  レポートで他媒体と並べて見せるときに、確かめる。

## GA4・Search Console を読む（使うときだけ）

| 道具 | 中身 | 引数 |
|---|---|---|
| `ga4_list_properties` | GA4 の許可リスト（`ADS_ALLOWED_GA4_PROPERTY_IDS`）のプロパティの ID・名前・時間帯・通貨 | なし |
| `ga4_landing_pages` | ランディングページ × 参照元/メディア の セッション・エンゲージのあったセッション・エンゲージ率・直帰率・キーイベント・キーイベント/セッション・収益・ユーザー・新規ユーザー・平均セッション時間。全件は `out/` に CSV | `property_id`, `start`, `end`, `top_n`, `by_source`, `with_query`, `page_contains`, `source_contains` |
| `gsc_list_sites` | Search Console の許可リスト（`ADS_ALLOWED_GSC_SITES`）のサイトと権限 | なし |
| `gsc_search_analytics` | クエリ・ページ・日付などごとの クリック・表示・CTR・掲載順位。全体の合計（匿名化を含む）と行の合計。全件は `out/` に CSV | `site`, `start`, `end`, `dimensions`, `top_n`, `search_type`, `data_state`, `page_contains`, `query_contains` |

守り:
- 鍵は JSON のファイル（サービスアカウントか authorized_user）。場所を `ADS_GA4_CREDENTIALS_FILE`・`ADS_GSC_CREDENTIALS_FILE` に入れる（同じファイルでよい）。中身は呼ぶ直前にだけ読み、返り値・エラーの文・CSV には出さない。
- 要求するスコープは `analytics.readonly`・`webmasters.readonly` だけ。
- **POST について**: GA4 の runReport と Search Console の searchAnalytics.query は、Google の仕様で POST（読み取りの問い合わせ）。この道具が POST を送るのはこの 2 つの決まった URL だけで、ほかの POST・PUT・PATCH・DELETE は送らない（`connectors/google_read.py` とテストで確かめる）。readonly のスコープなので、API の側でも書き込めない。
- 許可リストに無いプロパティ・サイトは、API を呼ぶ前に断る。

入れ方（本人が行う）:
1. Google Cloud のプロジェクト（Google 広告の API と同じでよい）で、**Google Analytics Data API**・**Google Analytics Admin API**・**Google Search Console API** を有効にする。
2. 「IAM と管理 → サービスアカウント」でサービスアカウントを作る（ロールは付けなくてよい）。「鍵 → 鍵を追加 → JSON」で鍵を落とし、この道具のフォルダの外（例: `~/.config/ochinana-ads/google-read.json`）に置いて `chmod 600` にする。
   組織のポリシーで鍵を作れない場合がある（その場合は authorized_user の JSON を使う。作り方は、ここでは確かめていない）。
3. GA4: 「管理 → プロパティのアクセス管理 → ＋ → ユーザーを追加」で、サービスアカウントのメール（鍵の `client_email`）を **閲覧者** で足す。読むプロパティごとに行う。
4. Search Console: 「設定 → ユーザーと権限 → ユーザーを追加」で、同じメールを **制限付き** で足す（制限付きで足せるかは未確認。公式に手順が書かれているのはオーナーとして足すやり方だけ）。
5. AI のアプリの設定（環境変数）に `ADS_GA4_CREDENTIALS_FILE=鍵の場所` と `ADS_GSC_CREDENTIALS_FILE=鍵の場所` を足す。
6. 端末で `uv run ochinana-ads-connect check --media ga4` と `--media gsc` を動かし、読むプロパティ・サイトを選ぶ。出た 1 行（`ADS_ALLOWED_GA4_PROPERTY_IDS=…`・`ADS_ALLOWED_GSC_SITES=…`）を設定に足し、AI のアプリを起動し直す。
7. AI に「check_connection で確かめて」と頼む。GA4 と Search Console の段が「よい」になれば読める。

注記（公式で確かめたもの。出どころはコードの冒頭）:
- GA4 のデータは処理に 24〜48 時間かかることがあり、遅れて届くデータは最大 7 日。上限は標準のプロパティで 1 日 200,000 トークン・1 時間 40,000 トークン（ふつうの問い合わせは 10 トークン以下）。
- Search Console のデータは通常 2〜3 日遅れ。匿名化されたクエリは行に出ない（全体の合計には入る）。API で取り出せる行は 1 日・サイト・検索の種類ごとに 50,000 行まで。
- まだ本物のプロパティ・サイトでは試していない（模擬の応答のテストだけ）。

## 決める・朝の定例・変える

### 今やることを決める（`next_actions`）

点検（`run_checks`）・外れ（`get_anomalies`）・判断の記録（`list_decisions`）から、**今やること（最大 3 つ）**と**今はやらないこと（理由つき）**を返します。読むだけです。

- 並べ方: 外れ（大・中）→ 点検の所見を運用の型の段の順（計測 → 成果の定義 → 絞る → 素材 → 構成 → 入札・予算 → 広げる）→ 同じ段は重い順。
- 今はやらないことに回すもの: 検証中のキャンペーン（`ADS_FROZEN_CAMPAIGNS`）、前の判断から 14 日以内のもの（評価の期間）、上流の段に所見があるときの入札と予算（品質が先）。
- 出すものは全部「道具の提案（未承認）」です。決めたら `log_decision` で残すと、次から評価の期間に入ります。

### 朝の定例（`morning_routine`）

許可リストの各アカウントで、外れ → 点検 → 今やること を回し、`out/morning/` に文（Markdown）とデータ（JSON）を残します。読むだけで、変える操作はしません。AI を従量課金の API で呼びません。

毎朝回すには、Claude Code の定期実行に、たとえば次の頼み方を登録します（登録は自分で行います）。

> 毎朝 8 時に ochinana-ads の morning_routine を呼び、アカウントごとの「今やること」を短くまとめて知らせて。変える操作はしない。

### 変える（下書き → 検査 → 承認して実行 → 取り消し）

AI ができるのは**下書きまで**です。実行は、自分の端末でだけ行います。

1. AI が `propose_change` で下書きを作る。種類は `negative_keywords`（除外キーワードを足す）・`pause_keywords`・`pause_ads`（一時停止）・`budget`（日予算。必ず承認の段）です。入札・入札戦略・公開・再開は、下書きも作りません。下書きは `changes/drafts/` に入ります（API は呼びません）。
2. 自分の端末で中身と検査の結果を見る（検査だけの呼び出し `validate_only` を送ります。アカウントは変わりません）。review の記録（中身の照合）を残すので、review のあとに下書きが書き換わると apply は止まります。review から 24 時間を過ぎても止まります。

```bash
uv run ochinana-ads-change review C-20261130-090000-ab12
```

3. よければ実行する。次の 6 つが全部そろったときだけ動きます。
   - `ADS_ENABLE_CHANGES=1` を付けて動かす（AI のアプリの設定には入れない）
   - 自分の端末から直接動かす（入力と出力が端末でないと断る。うっかり防ぎで、偽の端末を作るプログラムまでは防げない）
   - 画面に出た確認の語を打つ
   - 上限（`ADS_CHANGE_LIMITS`）の中にある
   - 許可リストのアカウントである
   - 触るキャンペーンを API で読み、検証中のキャンペーンでない（読めなければ止める）

```bash
ADS_ENABLE_CHANGES=1 uv run ochinana-ads-change apply C-20261130-090000-ab12
```

4. 送る前に必ず検査を通し、実行したら `changes/log.jsonl` に、いつ・何を・取り消しの材料を残します。取り消しは `undo` で行います。

```bash
ADS_ENABLE_CHANGES=1 uv run ochinana-ads-change undo X-20261130-091500-cd34
```

- 上限の既定（`ADS_CHANGE_LIMITS` の JSON で変える）: 1 回 20 件、1 日 50 件（取り消しも数える）。予算の増額は 1 回・1 日とも **0 円**（つまり増やせない）、率は 20% まで。減額は 50% まで、下限は 500 円。増額を許すかと、その額は自分で決めます。
- 予算は、apply の直前にいまの額を読み直し、review のときと違えば止めます。取り消しも、許可リスト・検証中の確認・上限を同じように通します（下げた予算の取り消しは増額として数えます）。
- 一時停止は、いま有効なものだけを止め、元の状態を記録します。もとから止まっていたものは触らず、取り消しでも触りません。
- テストでは、本物のアカウントを 1 つも変えていません（にせの部品だけ）。本物で使う前に、まず `review`（検査だけ）で試してください。

## uvx ですぐ試す

手元に写さずに試すときは、[uvx](https://docs.astral.sh/uv/guides/tools/) で GitHub から直接動かせます。

```bash
uvx --from git+https://github.com/nanako-dev/ochinana-ads-mcp ochinana-ads
```

このサーバーは MCP を stdio でやりとりします。ふつうは手で動かさず、AI のアプリにこのコマンドを登録します。

```bash
claude mcp add ochinana-ads -- uvx --from git+https://github.com/nanako-dev/ochinana-ads-mcp ochinana-ads
```

これは試すための形です。次の点に気をつけてください。

- **知識ベースは入りません。** `kb/` は Python のパッケージの外にあります。そのため `kb_*` の道具と `get_principles` は「見つからない」と返ります。計算の道具（`unit_economics`・`ad_text_check`・`url_builder`・`significance` など）は動きます。
- **保存するものは、消えることのある場所に入ります。** 設定しないと、レポートや判断の記録は uv の一時置き場の中に書かれます。uv はここを消すことがあります。保存するときは `OCHINANA_ADS_OUT_DIR` と `OCHINANA_ADS_LOG_DIR` で自分のフォルダを指してください。
- **依存の版は固定されません。** uvx は `uv.lock` を読まず、`pyproject.toml` で許す新しい版を入れます。毎回同じコードにしたいときは、`@<コミット>` を付けます（例: `git+https://github.com/nanako-dev/ochinana-ads-mcp@<コミット>`）。

知識ベースを使うときは、リポジトリを写して [入れ方](#入れ方上から順に) の手順で入れてください。写すと `kb/` も一緒に来ます。`uv sync` で、固定した版の依存が入ります。

### 自動のテスト（CI）

push と pull request のたびに、GitHub Actions でテストが走ります（`.github/workflows/test.yml`。Ubuntu、Python 3.12・3.13・3.14）。鍵は使いません。本物の API も呼びません。手元で動かすのと同じ 2 つのコマンドです。

```bash
uv sync --locked
uv run --locked pytest -q
```

`--locked` は、`uv.lock` が `pyproject.toml` と合わないときに止まります。依存を変えたら `uv lock` を動かして、`uv.lock` も一緒に commit してください。

## つまずいたとき

| 出たこと | わけ | 直し方 |
|---|---|---|
| `CLOUD_PROJECT_NOT_APPROVED_FOR_PRODUCTION` | 利用権限が Test のまま | 入れ方 3 で Explorer を申請する |
| Explorer の申請が断られる | 無料トライアルのプロジェクトか、請求が止まっている | 請求先アカウントを有料にするか、請求を戻す |
| 1 週間ほどで `invalid_grant` などの認証の失敗 | 同意画面が「テスト中」のまま（7 日で切れる） | 「本番」にして、入れ方 5 を動かし直す |
| `USER_PERMISSION_DENIED` | このログインにアカウントの権限が無い。またはマネージャー経由なのに `login_customer_id` が無い | 認証ファイルに `login_customer_id`（マネージャーの 10 桁）を書く |
| 2026-09-09 より後に上げたのに、本番だけ `AUTHORIZATION_ERROR` | Google の既知の問題 | 公式の回避策は、新しい Cloud プロジェクトで Explorer を申請し直すこと |
| `forecast_volume` が動かない | キーワードプランナーは Basic から | ブランドの確認のあとに Basic を申請する。それまでは、画面で見た月間検索数を渡すと計算できる |
| `RESOURCE_EXHAUSTED` | 1 日の上限（Explorer は 2,880 操作） | 24 時間の幅で数えるので、時間をおく |
| `connect check` が「端末で直接動かす」で止まる | AI や別のプログラムから動かした | 自分の端末で直接動かす |
| 円以外のアカウントで断られる | 円のアカウント向けの作り | — |
| 「知識ベースのフォルダが見つからない」 | `kb/` が無いか、`ADS_KB_DIR` の場所が違う | 場所を確かめる |
| Meta で `code 190` | トークンが無効か期限切れ | システムユーザーのトークンを作り直し、鍵のファイルを書き換える |
| Meta で `code 200`・`code 10` | 権限が足りない | トークンに `ads_read` があるか、システムユーザーに広告アカウントが割り当てられているかを見る |
| Meta で「許可リストに無い」 | `ADS_ALLOWED_META_ACCOUNT_IDS` に無い広告アカウント | `connect check --media meta` で選び直す |

道具の返すエラーには、分かるものに「直し方」を付けています。

## 設定（環境変数）

| 変数 | 中身 | 無いとき |
|---|---|---|
| `GOOGLE_ADS_CONFIGURATION_FILE_PATH` | 認証ファイルの場所 | Google 広告を読む道具が断る |
| `ADS_ALLOWED_CUSTOMER_IDS` | 読んでよいアカウントの ID（カンマ区切り、10 桁） | どのアカウントも断る |
| `ADS_FROZEN_CAMPAIGNS` | 検証中で変えないキャンペーン（JSON: `{"名前": ["最終日", "理由"]}`）。レポートの「次にやること」で、変える案を「様子を見る」に回す | 固定なし |
| `ADS_GA4_CREDENTIALS_FILE`・`ADS_GSC_CREDENTIALS_FILE` | GA4・Search Console を読む鍵（サービスアカウントか authorized_user の JSON）の場所。同じファイルでよい | その道具が、用意の仕方を返す |
| `ADS_ALLOWED_GA4_PROPERTY_IDS`・`ADS_ALLOWED_GSC_SITES` | 読んでよい GA4 のプロパティ（数字）と Search Console のサイト（`sc-domain:example.com` か `https://example.com/`） | その道具が断る |
| `ADS_CHATGPT_KEY_FILE`・`ADS_ALLOWED_CHATGPT_ACCOUNT_IDS` | ChatGPT の広告の API キーのファイルの場所と、読んでよい広告アカウント（`adacct_…`） | その道具が、用意の仕方か断りを返す |
| `ADS_LINEYAHOO_TOKEN_FILE`・`ADS_ALLOWED_LINEYAHOO_ACCOUNT_IDS`・`ADS_LINEYAHOO_API_VERSION` | LINEヤフー広告の鍵（JSON）の場所、読んでよいアカウント（`search:数字`・`display:数字`）、API の版 | その道具が、用意の仕方か断りを返す |
| `ADS_MICROSOFT_TOKEN_FILE`・`ADS_ALLOWED_MICROSOFT_ACCOUNT_IDS` | Microsoft 広告の鍵（JSON）の場所と、読んでよいアカウント | その道具が、用意の仕方か断りを返す |
| `ADS_TIKTOK_TOKEN_FILE`・`ADS_ALLOWED_TIKTOK_ADVERTISER_IDS` | TikTok 広告の鍵（JSON か 1 行）の場所と、読んでよい広告主の ID | その道具が、用意の仕方か断りを返す |
| `ADS_X_CREDENTIALS_FILE`・`ADS_ALLOWED_X_ACCOUNT_IDS` | X の広告の鍵の JSON（OAuth 2.0 なら access_token・refresh_token・client_id など。OAuth 1.0a なら 4 つの値）の場所と、読んでよい広告アカウントの ID | その道具が、用意の仕方か断りを返す |
| `ADS_LANG` | 道具の返事・説明・端末の文の言葉（`en` で英語） | 日本語 |
| `ADS_KB_DIR_EN` | 知識ベースの英語版のフォルダ（`_manifest.json` で訳し終えたファイルだけ使う） | 無ければ日本語を「未訳」の印つきで返す |
| `ADS_CHANGES_DIR` | 変える案の下書きと実行の記録の置き場 | このフォルダの `changes/` |
| `ADS_ENABLE_CHANGES` | `1` のときだけ `ochinana-ads-change apply`・`undo` が動く。**端末で付けるだけ。AI のアプリの設定には入れない** | 実行を断る |
| `ADS_CHANGE_LIMITS` | 変える操作の上限（JSON。`{"1 回の件数": 20, "1 日の件数": 50, "1 回の予算の増額（円）": 0, "1 日の予算の増額（円）": 0, "予算の増額の率（%）": 20, "予算の減額の率（%）": 50, "予算の下限（円）": 500}`） | この既定の値 |
| `META_ADS_TOKEN_FILE` | Meta のシステムユーザーのトークンを書いたファイルの場所（例 `~/.config/ochinana-ads/meta-ads-token`） | Meta の道具が、用意の仕方を返す |
| `ADS_ALLOWED_META_ACCOUNT_IDS` | 読んでよい Meta の広告アカウントの ID（カンマ区切り。`act_` は付けても付けなくてもよい） | Meta の道具が断る |
| `META_ADS_API_VERSION` | Marketing API の版 | `v27.0` |
| `ADS_KB_DIR` | Google 広告の知識ベースのフォルダ | 同梱の `kb/Google広告の基礎` |
| `ADS_KB_DIR_META`・`ADS_KB_DIR_LINEYAHOO`・`ADS_KB_DIR_CHATGPT` | ほかの媒体の知識ベースのフォルダ | `ADS_KB_DIR` と同じ階層の `Meta広告の基礎` など |
| `ADS_INTEL_DIR` | 知見カード（`cards/`）のフォルダ | カードの道具が断る |
| `ADS_BENCHMARK_FILE` | 業種の平均の JSON | 同梱の `kb/_ベンチマーク/benchmarks.json` |
| `OCHINANA_ADS_OUT_DIR`・`OCHINANA_ADS_LOG_DIR` | 書き出しと判断の記録の置き場 | このフォルダの `out/`・`log/` |
| `OCHINANA_FFPROBE_BIN`・`OCHINANA_FFMPEG_BIN`・`OCHINANA_LIGHTHOUSE_BIN` | 手元の ffprobe・ffmpeg・Lighthouse の場所 | PATH から探す |

鍵の実物をリポジトリに入れたり、チャットに貼ったりしないでください。`.gitignore` で `*.yaml`・`*.json`・`.env` を外しています。

## 外へ送るもの

- Google 広告 API へ、読み取りの問い合わせ（GAQL）を送ります。AI の道具（MCP のサーバー）には、変更する呼び出しはありません。
- 本人が端末で `ochinana-ads-change review`・`apply`・`undo` を動かしたときだけ、Google 広告 API へ検査（`validate_only`）と変更の呼び出しを送ります。
- `audit_landing_page` と `run_checks` の LP の点検は、LP の URL を PageSpeed Insights（Google の公開の計測）に送ります。送るのは URL だけです。
- `forecast_volume` は、キーワードの語・地域・言語を Google 広告 API（キーワードプランナー）に送ります。
- `meta_*` の道具は、Meta の Graph API（graph.facebook.com）へ、読み取りの GET を送ります（広告アカウントの情報と Insights）。
- `chatgpt_*` の道具は、ChatGPT の広告の API（api.ads.openai.com）へ、読み取りの GET を送ります。
- LINEヤフー広告: `ADS_ALLOWED_LINEYAHOO_ACCOUNT_IDS`（search:数字 / display:数字）。送る先は ads-search.yahooapis.jp・ads-display.yahooapis.jp の決まった 6 つの操作（読み取りの 5 つと、この道具が作ったレポートのジョブを消す `ReportDefinitionService/remove`）と、biz-oauth.yahoo.co.jp のトークンの発行だけ。
- Microsoft 広告: `ADS_ALLOWED_MICROSOFT_ACCOUNT_IDS`（数字）。送る先は clientcenter / reporting.api.bingads.microsoft.com の決まった 3 つの操作と、login.microsoftonline.com のトークンの発行。レポートのファイルは Poll が返す URL から鍵なしで落とす（ドメインは公式が変わりうると書くので固定しない。https だけ）。
- `tiktok_*` の道具は、TikTok の Marketing API（business-api.tiktok.com）へ、読み取りの GET を送ります（広告主の情報とレポート）。
- `x_*` の道具は、X の Ads API（ads-api.x.com）へ、読み取りの GET を送ります（広告アカウントと同期の統計）。
- `ga4_*`・`gsc_*` の道具は、GA4 の Data API・Admin API と Search Console API へ読み取りの問い合わせを送ります。GA4 の runReport と Search Console の searchAnalytics.query は Google の仕様で POST ですが、送るのはこの 2 つの決まった URL だけで、要求するスコープは readonly だけです。
- `ochinana-ads-connect token` は、許可を受けるために Google のログインの画面とやり取りします。
- そのほかの道具は、外へ何も送りません。

## 知識ベース

`kb/` に、広告の仕様と運用の考え方をまとめた Markdown のメモを入れています。`Google広告の基礎/`・`Meta広告の基礎/`・`LINEヤフー広告の基礎/`・`ChatGPT広告の基礎/` と、業種の平均です。

- `kb_*` の道具はここを引きます。ほかの媒体は `media`（`meta`・`lineyahoo`・`chatgpt`）を付けて引きます。
- 呼ぶたびにフォルダを読み直すので、メモ（章）を足すとすぐ引けます。
- メモは、公式のヘルプや資料で確かめた事実と、実務家の公開情報（仮説として扱う）を分けています。印（`✅`・`△`・`❓`）と確認日を付けています。確認日から日がたった項目は、出典を取り直してください。
- 公開版では、一部の節と行を外しています。そのため、道具が根拠として引く行の一部は「知識ベースに見つからない」と返ります。そのときも、計算は道具の中の値で行います。

## レポートのスプレッドシート版

`report_sheet_plan` は、Google スプレッドシートに送る要求（タブ・値と式・書式・グラフ）を作るだけです。シートへ書くのは、AI が別の道具（Google スプレッドシートの道具）で行います。

- タブの並びは次のとおりです。
  サマリー → 週別の推移 → 日別 → キャンペーン別 → 広告グループ別 → 広告別 → キーワード別 → 検索語句別 → 判断の記録 → 設定 → 日別データ → 日別データ_詳細 → データの出どころ
- 期間は「設定」タブの日付で決まります。ほかのタブの数字は「日別データ」を数える式です。
- `report_sheet_check` で、シートの表示を束と 1 ますずつ照らします。

## 日別データを毎日足すスクリプト（下書き）

`スクリプト/日別データを書き出す.js` は、Google 広告スクリプトの下書きです。

- キャンペーン別・日別の実績を読み、運用シートの「日別データ」タブに書きます。
- 広告アカウントを変える呼び出しはありません。
- `DRY_RUN` の既定は `true` です（書かずにログに出すだけ）。
- 入れ方は `スクリプト/入れ方.md` にあります。入れる・許可する・予約するのは、アカウントの持ち主本人です。

## 運用の原則

`principles.md` に、この道具を使うときの原則を書いています。

1. 品質が先で、入札は後
2. AI は提案までで、変えるのは承認してから
3. 確かめるためだけに広告費を使わない
4. 個人情報を取らない成果地点
5. 読むのは、持ち主が認めたアカウントだけ。アカウントごとのデータを混ぜない。鍵は各自が作って手元に置き、AI に渡さない

## テスト

```bash
uv run pytest -q
```

- 本物の API は呼びません（にせの応答で確かめます）。
- 口座 ID はテスト用の作りものです。

## 公式の出どころ（2026-11-22 に確かめた）

- [Developer token](https://developers.google.com/google-ads/api/docs/api-policy/developer-token)（廃止と、利用権限の移り方、既知の問題）
- [Access levels and permissible use](https://developers.google.com/google-ads/api/docs/api-policy/access-levels)（利用権限ごとの上限と、使えない機能）
- [Python のクライアントの認証](https://developers.google.com/google-ads/api/docs/client-libs/python/authentication)・[サービスアカウント](https://developers.google.com/google-ads/api/docs/oauth/service-accounts)
- [Using OAuth 2.0 to Access Google APIs](https://developers.google.com/identity/protocols/oauth2)（テスト中の 7 日の期限）
- [Connect to local MCP servers](https://modelcontextprotocol.io/docs/2026-07-28/develop/connect-local-servers)（デスクトップアプリの設定ファイル）

## ライセンス

[MIT ライセンス](LICENSE)です（著作権: 株式会社OCHINANA、2026）。

- 使う・写す・直す・配る・売ることができます。そのときは、著作権の表示とライセンスの文を残してください。
- 道具は「そのまま」の提供で、何も保証しません。広告アカウントで何をするかは、使う人が決め、使う人の責任で行います。
- 知識ベース（`kb/`）のメモの文と表も、同じ MIT で扱います。ただし、メモが引いている各社の公式のヘルプや資料の文は、それぞれの持ち主のものです。MIT はそれらには及びません（メモには出典の URL を付けています）。
