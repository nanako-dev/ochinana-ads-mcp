"""言葉の切り替え（段 8、2026-11-30）。既定は日本語。環境変数 ADS_LANG=en で英語にする。

- lang(): 呼ぶたびに環境変数を読む（テストで切り替えられるように）。
- 道具の説明とサーバーの説明: en のときは TOOLS_EN と INSTRUCTIONS_EN を返す（server.py の list_tools で差し替える）。
- 返り値: localize() が dict のキーを KEYS で英語にし、決まった文を英語にする。訳せない文は日本語のまま返し、
  language_note を付ける。日本だけに当てはまる内容には japan_specific を付ける。
- 日本語（既定）のときは、どの関数も受け取ったものをそのまま返す（1 文字も変えない）。

訳はコードに書いた対訳表だけで行う（AI や外の翻訳を呼ばない）。
"""
from __future__ import annotations

import os
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

ENV_LANG = "ADS_LANG"
LANGUAGE_NOTE = "Some values are in Japanese (not translated yet, or names taken from the ad account)."
JAPAN_ONLY = "Based on checks in Japan (Japan-specific)"
KB_NOT_TRANSLATED = "Japanese, not translated yet"

_JP = re.compile(r"[぀-ヿ㐀-鿿ｦ-ﾟ]")


def lang() -> str:
    """ADS_LANG が en（en_US なども）なら en、ほかは ja。"""
    v = os.environ.get(ENV_LANG, "").strip().lower().replace("-", "_")
    return "en" if v == "en" or v.startswith("en_") or v == "english" else "ja"


def is_en() -> bool:
    return lang() == "en"


def t(ja: str, en: str) -> str:
    """端末の文などを 1 か所で切り替える。ja のときは ja をそのまま返す。"""
    return en if is_en() else ja


def has_japanese(s: Any) -> bool:
    return isinstance(s, str) and bool(_JP.search(s))


def _table(block: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for line in block.strip().splitlines():
        if not line.strip() or " = " not in line:
            continue
        ja, en = line.split(" = ", 1)
        out[ja.strip()] = en.strip()
    return out


# ---------------- 返り値のキー（コードの dict のキーから洗い出したもの） ----------------

KEYS = _table("""
0 件の連続 = Consecutive zero days
0件の上限 = Upper bound when zero
1 か月あたりの粗利（1 人） = Monthly gross profit (per customer)
1 件あたりの売上 = Revenue per conversion
1 件の粗利 = Gross profit per conversion
1 回に足す額 = Amount added per step
1 日の上限（2 倍） = Daily cap (2x)
1 日の予算（円、いまの額） = Daily budget (JPY, current)
1 日の予算（円） = Daily budget (JPY)
1 日の平均 = Daily average
1 日の量（2 案の合計） = Daily volume (both variants)
1 案あたりに必要な件数 = Required count per variant
1 案あたりに必要な量 = Required volume per variant
1 案あたりに見込む成果の数 = Expected conversions per variant
1 週間あたり = Per week
1件あたりの値 = Value per conversion
2 万件の打ち切り = Cut off at 20,000 rows
2 案の合計 = Both variants combined
2 案の合計で必要な量 = Required volume (both variants)
2案の差 = Difference between two variants
91 の行 = Row in 91
AI Max が有効なキャンペーン = Campaigns with AI Max on
API の版 = API version
B が A を上回る確率 = Probability B beats A
CPC と CPM = CPC and CPM
CPC(リンク) = CPC (link)
CSV の読み方 = How the CSV was read
CTR と CPC = CTR and CPC
CTR(リンク)（%） = CTR (link) (%)
CTR（%） = CTR (%)
CV に当てた結果 = Results used as conversions
CV に当てた結果の種類 = Result type used as conversions
CVR（%） = CVR (%)
D1 配信の停止 = D1 delivery stopped
Google との違い = Differences from Google
Google の作成ツール = Google creation tools
Google タグ = Google tag
LTV で値を付けるとき = When valued by LTV
Meta の注記 = Meta notes
PageSpeed Insights を使わなかった理由 = Why PageSpeed Insights was not used
ROAS（%） = ROAS (%)
ROAS（購入） = ROAS (purchase)
TikTok からの知らせ = Notices from TikTok
Tips（仮説） = Tips (hypotheses)
ctaの見出し = CTA headline
google-ads ライブラリ = google-ads library
h1 の数 = Number of h1
meta description の文字数 = meta description length
p 値 = p-value
rules の id = rules id
rules.csv の id = rules.csv id
rules.csv の対応 = rules.csv mapping
title の文字数 = title length
あとで = Later
あとで送る要求 = Requests to send later
ある = Available
いちばん重い所見 = Most severe finding
いつもの平均 = Usual average
いつもの平均との比べ = Compared with usual average
いつもの水準 = Usual level
いつもの費用（1 日、円） = Usual cost (per day, JPY)
いつもの（%） = Usual (%)
いつ・何で評価 = When and how to evaluate
いま = Now
いまの CPA との比 = Ratio to current CPA
いまのクリック単価のままなら要るコンバージョン率 = Conversion rate needed at current CPC
いまのコンバージョン率のままなら出せるクリック単価の上限 = Max CPC affordable at current conversion rate
いまのペースでの着地 = Projected landing at current pace
いまの日予算 = Current daily budget
いまの日予算のままなら = At the current daily budget
うち Google が自動で選んだ着地 URL = Of which: final URLs chosen automatically by Google
うち期限つき = Of which: with a deadline
うち期限まで 30 日以内 = Of which: deadline within 30 days
うち期限を過ぎたもの = Of which: past deadline
かかる日数 = Days required
このキーワードの実績 = This keyword's performance
このクリック単価と率での獲得単価 = CPA at this CPC and rate
このログインで直接読めるアカウント = Accounts directly readable with this login
この指標の向き = Direction of this metric
この日予算での 1 日の上限（2 倍） = Daily cap at this daily budget (2x)
この日予算で残りの期間に使われうる上限 = Max spend possible for the rest of the period at this daily budget
この期間に入ったカード = Cards added in this period
この状態に行き着く問い = Questions that lead to this state
この率で払えるクリック単価の上限 = Max CPC affordable at this rate
この節 = This section
この道具 = This tool
この道具がしないこと = What this tool does not do
この道具で呼んだ回数 = Calls made by this tool
これは何か = What this is
しきい値 = Thresholds
しきい値の中身（型91） = Threshold details (型91)
すでに除外語句で止まる見込みなので外した数 = Removed because already likely blocked by negatives
そのときの件数 = Conversions at that point
そのときの平均の CPA = Average CPA at that point
そのときの最後に足した分の CPA = Marginal CPA at that point
そのときの最後の 1 回分の 1 件あたり = Last-step cost per conversion at that point
その決定係数 = Its R-squared
その表示回数の合計 = Total impressions for those
その間の表示回数 = Impressions during that time
それぞれの中の重複（そろえると同じになるもの） = Duplicates within each list (same after normalizing)
そろえた形 = Normalized form
そろえ方 = Normalization
なぜ = Why
なぜ誤答するか = Why people get it wrong
なら = If so
ほかのパラメータ = Other parameters
ほかの型 = Other Playbook files
ほかの広告のリンクの CTR（%） = Link CTR of other ads (%)
ほかの道具へ渡すなら = To pass to other tools
まず切り分ける順番 = Order to isolate first
まず確かめること = Check first
まだ動く = Still changing
まとめ = Summary
もう片方 = The other one
もし = If
よくある誤答 = Common wrong answer
よくある誤答に近い = Close to a common wrong answer
アカウント = Account
アカウントの審査 = Account review
アカウントの状態 = Account status
アカウントの状態（道具で読める範囲） = Account status (what the tool can read)
アカウント番号 = Account number
アップロードと入稿 = Upload and submission
イメージ広告（アップロード） = Image ads (uploaded)
インストリーム = In-stream
インフィード = In-feed
インフィード動画広告 = In-feed video ads
エンゲージのあったセッション = Engaged sessions
エンゲージメント = Engagements
エンゲージ率（%） = Engagement rate (%)
カード = Card
カードの総数 = Total cards
カードの語 = Card terms
キャラクター = Character
キャンペーン = Campaign
キャンペーン ID = Campaign ID
キャンペーンとアカウントに付いている件数 = Count attached at campaign and account level
キャンペーンの種類 = Campaign type
キャンペーンの種類ごとの本数 = Count by campaign type
キーイベント = Key events
キーイベント/セッション（%） = Key events per session (%)
キーワード = Keywords
キーワードに登録済み = Already registered as keyword
キーワードの一致方式 = Keyword match type
キーワードの一致方式別 = By keyword match type
キーワードの状態別 = By keyword status
クエリ = Query
クリック = Clicks
クリック 0 の語句の数 = Terms with zero clicks
クリック 0 の語句の表示回数 = Impressions of zero-click terms
クリック(すべて) = Clicks (all)
クリック単価 = CPC
クリック単価の倍率 = CPC multiplier
クリック単価（円） = CPC (JPY)
クリック後 CVR = Post-click CVR
クリック後 CVR（%） = Post-click CVR (%)
クリック数 = Clicks
クリック数の下振れ = Clicks dropped
クリック率 = CTR
クリック率の下振れ = CTR dropped
クリック率（%） = CTR (%)
クリック（全部） = Clicks (all)
コンテナ = Container
コンバージョン = Conversions
コンバージョンの7日平均 = Conversions 7-day average
コンバージョンの価値 = Conversion value
コンバージョンの変化への寄与（%） = Contribution to conversion change (%)
コンバージョンの注意 = Conversion caveats
コンバージョン値 = Conversion value
コンバージョン値（円） = Conversion value (JPY)
コンバージョン単価 = Cost per conversion
コンバージョン単価（円） = Cost per conversion (JPY)
コンバージョン数 = Conversions
コンバージョン率 = Conversion rate
コンバージョン率（%） = Conversion rate (%)
コンバージョン（クリック経由） = Conversions (via click)
コンバージョン（全て） = Conversions (all)
コールアウト = Callouts
コールアウト文 = Callout text
サイト = Site
サイトリンク = Sitelinks
サフィックス = Suffix
サービスの段 = Service tier
ショート = Shorts
ショート（動画リーチ） = Shorts (video reach)
シート = Sheet
シートに無いもの = Missing from sheet
スカイスクレイパー = Skyscraper
スキップ不可 = Non-skippable
スキップ可能 = Skippable
スキーム = Scheme
スクエア・長方形 = Square / rectangle
セッション = Sessions
セリフ = Dialogue
タイムゾーン = Time zone
タグの番号 = Tag number
タブ = Tab
タブの並び = Tab order
テスト用 = Test account
テレビ画面 = TV screens
テロップ = On-screen text
ディスプレイのコンバージョン = Display conversions
デマンド ジェネレーション = Demand Gen
デマンド ジェネレーション（動画広告） = Demand Gen (video ads)
デマンドジェネレーション = Demand Gen
データ = Data
ナレーション = Narration
ネクストアクションの決まり = Rules for next actions
バンパー = Bumper
パス = Path
パス 1 = Path 1
パス 2 = Path 2
パス1 = Path 1
パス2 = Path 2
パラメータ = Parameters
ビジネスの名前 = Business name
ビジネス名 = Business name
ビッグバナー = Leaderboard
ファイル = File
ファイルごとの当たり（上位） = Hits per file (top)
フォーマット = Format
フォーマットごと = By format
フォーマットの絞り込み = Format filter
フラグメント（# の後ろ） = Fragment (after #)
フリークエンシー = Frequency
フレームレート = Frame rate
ブランドの審査 = Brand review
ブランド名 = Brand name
プロパティ = Property
ヘッダー = Headers
ページの HTML = Page HTML
ページの要素 = Page elements
ページ上部に出すための入札の目安（円） = Top-of-page bid estimate (JPY)
ペース（%） = Pace (%)
ホスト = Host
ボタン = Button
ポイント = Points
ポスト ID = Post ID
マストヘッド = Masthead
マネージャー = Manager
メインの成果 1 件 = Per main conversion
メインの成果から成約への率 = Main conversion to close rate
メイン画像の表示（秒） = Largest contentful paint (s)
メモ = Note
メモの数 = Number of notes
メモ番号 = Note number
モバイル = Mobile
ユーザー = Users
ランディングページ = Landing page
リンクの CPC = Link CPC
リンクの CTR（%） = Link CTR (%)
リンクのクリック = Link clicks
リンククリック = Link clicks
リンクテキスト = Link text
リンク文 = Link text
リーチ = Reach
ルール = Rule
ルール表 = Rule table
レイアウトのずれ = Layout shift
レスポンシブ ディスプレイ広告 = Responsive display ads
レスポンシブ検索広告 = Responsive search ads
ロゴ = Logo
ロジックツリー = Logic tree
一文 = One-line summary
一時停止 = Paused
一時停止で対象外にしたキャンペーンの数 = Campaigns excluded because paused
一時停止で省いたキャンペーン = Campaigns skipped because paused
一緒に出た文 = Text shown with it
一致 = Match
一致した項目 = Matched items
一致方式 = Match type
一致方式の記号（[ ] " -） = Match type marks ([ ] " -)
一言 = Summary line
一部は判定できない = Some cannot be judged
上 = Up
上位の行 = Top rows
上限 = Limit
上限まで積んだとき = When stacked to the limit
上限（3 の法則） = Upper bound (rule of three)
上限（正確） = Upper bound (exact)
下 = Down
下書き = Draft
両方にある = In both
並び = Order
並び順 = Sort order
並べた数 = Number listed
中 = Medium
中核の ABCD と自動で見られる 4 属性 = Core ABCD and the 4 auto-detected attributes
中身 = Contents
主張 = Claim
主張の中の数字 = Numbers in the claim
予算で失った割合（%） = Lost to budget (%)
予算で頭打ち = Capped by budget
予算と件数の曲線（間引き） = Budget vs conversions curve (thinned)
予算の案 = Budget options
事実 = Facts
人が画面で変えたとは限らない経路 = Channels that are not necessarily a person in the UI
人の確認 = Human review
今 = Current
今の期間 = Current period
今の期間の日数 = Days in current period
今の率 = Current rate
今の率の案 = Current rate options
今はやらないこと = Not now
今はやらない理由 = Why not now
今やること = Do now
今日までの費用 = Spend to date
仮置き・補ったもの = Assumed or filled-in values
件 = Items
件数 = Count
件数に数えない決まった額 = Fixed amount not counted
件数の出どころ = Source of counts
件数の振れ幅 = Count variation range
件数は足りているか = Enough volume?
企画 = Planning
低 = Low
何が変わったか = What changed
何をする = What to do
作成 = Created
使い方 = How to use
使った = Used
使った割合・率・単価 = Shares, rates and unit costs used
使った割合（%） = Share used (%)
使った日数 = Days used
使った獲得単価 = CPA used
使った見込み = Estimate used
使った計算 = Calculation used
使った語 = Terms used
使わなかった列 = Columns not used
使わなかった同じ種類の列 = Unused columns of the same kind
例外 = Exceptions
保存先 = Saved to
信頼度 = Confidence
倍 = Times
倍率 = Multiplier
候補 = Candidates
候補が表示に占める割合（%） = Candidates' share of impressions (%)
候補の表示回数 = Candidate impressions
候補（表示の多い順） = Candidates (by impressions)
値 = Value
値（デコード後） = Value (decoded)
偶然で 5% 未満になる日数 = Days below 5% by chance
偶然で出る範囲 = Range expected by chance
偶然で出る範囲の下限 = Lower bound of chance range
元の行 = Original row
先に送る要求 = Requests to send first
入った日 = Date added
入れた値 = Input values
入力 = Input
入口 = Entry
入札 = Bidding
入札の対象になっている成果地点 = Conversion actions used for bidding
入札戦略（有効なキャンペーン） = Bid strategy (enabled campaigns)
入稿した見出し・説明文（表示があったもの） = Submitted headlines/descriptions (with impressions)
全件の CSV = Full CSV
全件の保存先 = Full results saved to
全体 = Overall
全体の合計 = Grand total
全角半角 = Full/half width
全部 = All
全部の結果の保存先 = All results saved to
公式が示す数字 = Official figures
公式の上限 = Official limit
共通の決まり = Common rules
内容 = Content
内訳 = Breakdown
内訳の数 = Breakdown count
円 = JPY
出した日時 = Issued at
出てくる所 = Where it appears
出どころ = Origin
出どころの日付 = Source date
出典 = Source
分野 = Field
分類 = Category
分類（型08） = Category (型08)
列の対応 = Column mapping
初回の売上で値を付けるとき = When valued by first purchase
判定 = Verdict
判定できない = Cannot judge
判定できなかったもの = Could not judge
判定の基準の節（型06§3） = Criteria section (型06§3)
判定の帯 = Verdict band
判定の範囲 = Verdict scope
判断 = Decision
判断の記録 = Decision log
別名 = Aliases
利益 = Profit
削除 = Removed
削除したもの = Removed items
前 = Previous
前の日数 = Days before
前の案から増やした分の CPA = Incremental CPA vs previous option
前の水準なら = At the previous level
前後の差 = Before/after difference
前後の差（判断の日の前後 7 日、アカウント全体） = Before/after difference (7 days around the decision, whole account)
前後の期間 = Before/after periods
前提 = Assumptions
前日の費用（円） = Previous day cost (JPY)
前日も外れたか = Also off the day before?
前（1 日あたり、円） = Before (per day, JPY)
前（1 日あたり） = Before (per day)
前（合計） = Before (total)
効果音 = Sound effects
動き = Motion
動画リーチ = Video reach
動画リーチ（インストリーム） = Video reach (in-stream)
動画再生回数 = Video views
区切り = Separator
匿名化 = Anonymized
単位 = Unit
印 = Marks
印の数 = Mark counts
印の読み方 = How to read marks
印（91 §7） = Mark (91 §7)
印（rules.csv） = Mark (rules.csv)
原則 = Principle
原因を切り分けるには = To isolate the cause
参照 = References
参照元/メディア = Source / medium
収益 = Revenue
収益（全て） = Revenue (all)
取れたか = Retrieved?
取得日 = Retrieved on
台本・絵コンテ = Script and storyboard
合う枠 = Matching slots
合った語 = Matched terms
合わない = Does not match
合計 = Total
合計の成果 = Total conversions
合計の行 = Total row
合計の見込み（月） = Total estimate (month)
同じ効き方の例 = Examples with the same effect
同じ数字 = Same number
同期の統計を呼んだ回数 = Synchronous stats calls
名前 = Name
向き = Direction
含む語 = Contains terms
呼び出しの上限 = Call limits
呼んだ回数 = Calls
商品 = Product
問 = Question no.
問い = Question
問い（全部） = Questions (all)
問題 = Issues
問題なし = No issues
回 = Frequency
回収期間 = Payback period
回転 = Rotation
図 = Chart
国 = Country
国コード = Country code
地域 = Region
地域 ID = Region ID
地域と言語 = Region and language
地域の判定 = Region check
型 = Question type
型08 の規則の数 = Number of Decision rules (型08)
基本の日予算（月の初めから置くなら） = Base daily budget (if set from the start of the month)
場所 = Location
場面 = Scene
場面の数 = Number of scenes
増分率 = Incremental rate
増分率も入れたとき（この道具の拡張） = With incremental rate (this tool's extension)
増減率（%） = Change (%)
売上 = Sales
売上単価 = Sale price
売上（購入） = Revenue (purchase)
変わった項目 = Changed fields
変化率（%） = Change rate (%)
変更 = Change
変更予定 = Scheduled change
変更日 = Change date
変更直後に外した日数 = Days skipped right after the change
外した対象の数 = Excluded targets
外した対象（費用の多い順） = Excluded targets (by cost)
外した費用（円） = Excluded cost (JPY)
外れのまとめ = Anomaly summary
外れの所見 = Anomaly findings
大 = High
大きさ = Size
大きさ（KB） = Size (KB)
大文字小文字 = Case
媒体 = Platform
媒体ごとの額 = Amount by media
字幕 = Captions
字数 = Characters
季節の倍率（平均 1） = Seasonal multiplier (mean 1)
定期実行の仕方 = How to schedule
定義 = Definitions
実績 = Actual
実績 ÷ 見込みの中 = Actual / mid estimate
実績あり = With activity
実績のある対象 = Targets with activity
実績を取った期間 = Period of actuals used
実績ゼロで省いた件数 = Rows omitted (no activity)
実行の記録の件数 = Execution records
容量（KB） = File size (KB)
容量（MB） = File size (MB)
容量（バイト） = File size (bytes)
寄与の割合（%） = Contribution share (%)
審査 = Review
対象 = Target
対象の例 = Example targets
対象の数 = Number of targets
対象アカウント = Target account
小 = Low
尺 = Length
尺（秒） = Length (s)
届く = Reach
届く割合 = Reach rate
届く割合（%） = Reach rate (%)
届けたい人の数 = Target population
属性 = Attributes
工程 = Phase
工程ごとの件数 = Count by phase
差 = Difference
差があると言えるか = Is there a difference?
差の単位 = Difference unit
差（%） = Difference (%)
差（1 日あたり、%） = Difference (per day, %)
差（A に対する割合、%） = Difference (relative to A, %)
差（B − A、ポイント） = Difference (B − A, points)
差（pt） = Difference (pt)
差（実績 − 見込みの中） = Difference (actual − mid estimate)
帯 = Band
幅 = Width
幅（円） = Range (JPY)
平均 = Average
平均の 1 件あたり = Average per conversion
平均の CPA = Average CPA
平均のクリック単価 = Average CPC
平均の回数 = Average frequency
平均クリック単価（円） = Average CPC (JPY)
平均セッション時間（秒） = Average session duration (s)
広げた着地ページ = Expanded landing pages
広げた着地ページと、一緒に出た文 = Expanded landing pages and the text shown with them
広げた着地ページと一緒に出た文 = Expanded landing pages and text shown with them
広告 = Ad
広告 ID = Ad ID
広告との違い = Difference from ads
広告アカウント = Ad account
広告アカウントの点数 = Ad account score
広告グループ = Ad group
広告グループ ID = Ad group ID
広告グループごとに使える件数（上の階層の分を含む） = Count available per ad group (including higher levels)
広告セット = Ad set
広告セットの数 = Number of ad sets
広告ランクで失った割合（%） = Lost to ad rank (%)
広告費 = Ad spend
広告費を引いた利益 = Profit after ad spend
式 = Formula
式の中身（型90） = Formula details (型90)
式の数 = Number of formulas
引いた行 = Rows retrieved
引き方 = How to look up
引ける媒体 = Available media
当たったカード = Matching cards
当たった指標 = Matched metric
当たり = Hits
当たり方 = How it matched
当たり（全部） = Hits (all)
当てた形 = Fitted form
形 = Shape
形式 = File format
役割 = Role
待った秒数 = Seconds waited
後 = After
後の日数 = Days after
後（1 日あたり、円） = After (per day, JPY)
後（1 日あたり） = After (per day)
後（合計） = After (total)
必ず伝えること = Must tell the user
必要なコンバージョン率 = Required conversion rate
必要な件数 = Required count
悪 = Worse
感度の表 = Sensitivity table
成果 = Results
成果の件数 = Number of conversions
成果の単価 = Cost per result
成果の形 = Results shape
成果の遅れ = Conversion lag
成果の遅れとして外した日数 = Days excluded as conversion lag
成果の遅れとして見る日数 = Days treated as conversion lag
成果を確定とみなした最後の日 = Last day treated as final for conversions
成果を見た日 = Date conversions checked
成約 1 件 = Per closed deal
所見 = Findings
所見のある行 = Rows with findings
所見の数 = Number of findings
所見の種類ごと = By finding type
扱い = Handling
扱いが未決のカード（全期間） = Cards with undecided handling (all time)
扱い方 = How to handle
承認 = Approval
承認の状態 = Approval status
抜粋 = Excerpt
拡張子 = Extension
持っている項目 = Fields present
指すしきい値 = Referenced thresholds
指す式 = Referenced formulas
指名以外の件数 = Non-brand count
指定 = Specifier
指標 = Metric
指標が違う疑い = Possibly wrong metric
指標の一覧 = Metrics
指標の定義 = Metric definitions
指針 = Guidelines
採算の線 = Break-even line
探し方 = How searched
推奨の 1 本 = Recommended piece
推奨の寸法 = Recommended size
推奨の組み合わせのどれに当たるか = Which recommended combination it matches
推奨の組み合わせの見方 = How to read recommended combinations
推定 = Estimated
推測 = Guess
推移の期間 = Trend period
推移の行 = Trend rows
掲載順位 = Position
描画を止めている資源（上位） = Render-blocking resources (top)
提案 = Suggestion
換算 = Unit conversion
損益分岐の CPA = Break-even CPA
損益分岐の CPA との差 = Difference from break-even CPA
損益分岐の ROAS = Break-even ROAS
損益分岐の単価で獲得したとき（月） = When acquired at break-even CPA (month)
損益分岐の獲得単価 = Break-even CPA
撮影・素材 = Shooting and assets
操作 = Operation
操作を受け付けない時間の合計（ミリ秒） = Total blocking time (ms)
操作別 = By operation
数え方 = How counted
数字 = Numbers
数字の数 = Number of numbers
数字の突き合わせ = Number check
数字の読み方 = How to read the numbers
文 = Text
文の出どころの読み方 = How to read text sources
文字 = Text on screen
文字コード = Encoding
文字列 = String
文字数（そのまま） = Characters (raw)
文字数（半角換算） = Characters (half-width units)
文脈 = Context
新しく入ったもの = Newly added
新規ユーザー = New users
方法 = Method
既定の国 = Default country
既定の言語 = Default language
既定値の根拠 = Basis for defaults
日 = Day
日予算の案 = Daily budget options
日付 = Date
日付の無い行 = Rows without date
日付の範囲 = Date range
日別 = Daily
日別の合計 = Daily totals
日数 = Days
日時 = Date and time
日間 = Span (days)
映像 = Video
映像の形式 = Video format
時刻 = Time
時刻つき = With time
時間帯 = Timezone
時間帯の切り替え = Timezone switch
時間帯の切り替え（UTC） = Timezone switch (UTC)
曜日 = Weekday
曜日の数 = Weekday counts
書かれた形 = As written
書き方 = How to write
書く値 = Values to write
最初に読むもの = Read first
最初の表示（秒） = First contentful paint (s)
最後に足した分 = Last increment
最後に足した分の CPA = Marginal CPA
最後の 1 回分の 1 件あたり = Last step per conversion
最終 URL = Final URL
最終ページ URL = Final URL
最終ページ URL のサフィックス（入力欄に入れる） = Final URL suffix (to enter in the field)
最終ページ URL（入力欄に入れる） = Final URL (to enter in the field)
最適化 = Optimization
月 = Month
月ごと = By month
月のクリック数の上限 = Monthly click cap
月の上限（30.4 倍。月の初めから同じ日予算のとき） = Monthly cap (30.4x, same daily budget from the start of the month)
月の予算 = Monthly budget
月の予算との差 = Difference from monthly budget
月の合計 = Monthly total
月の日数 = Days in month
月の費用の見込み（中、円） = Monthly cost estimate (mid, JPY)
月の重み = Month weight
月末の着地の予測（いまのペースのまま） = Month-end projection (at current pace)
月次の報告 = Monthly report
月間検索数 = Monthly searches
有効 = Enabled
有効なキャンペーン = Enabled campaigns
有効なキーワードの数 = Enabled keywords
有効な広告の数 = Enabled ads
有効な部分一致のキーワードの数 = Enabled broad-match keywords
有効性 = Ad strength
有意水準 = Significance level
有無 = Present?
期間 = Period
期間のクリック数 = Clicks in period
期間の分け方 = How periods are split
期間の判断の記録 = Decisions in period
期間の成果 = Results in period
期間の日数 = Days in period
期間の結果 = Results for period
期間の表示回数 = Impressions in period
期間の費用（円） = Cost in period (JPY)
期間中の変更 = Changes during period
期間内の平均購入回数 = Average purchases in period
期限 = Deadline
期限まで（日） = Days to deadline
未決で期限つきのもの（期限の近い順） = Undecided with deadline (soonest first)
未確定の日のコンバージョン = Conversions on non-final days
未確定の日数 = Non-final days
未確認 = Unverified
本当の平均の幅 = Range of the true mean
本文 = Body
材料 = Inputs
材料の数 = Number of inputs
束 = Bundle
束ID = Bundle ID
束に無い = Not in bundle
束に足した数字 = Numbers added to bundle
束の値 = Bundle value
条件 = Conditions
枝 = Branches
枠 = Slot
核となる理解（90） = Core understanding (90)
根拠 = Evidence
根拠の数字 = Evidence numbers
根拠の点検 = Related checks
根拠の知見カード = Evidence cards
根拠の種類 = Evidence type
根拠の種類の一覧 = Evidence types
根拠の種類の読み方 = How to read evidence types
根拠の行 = Evidence rows
案 = Option
検出力 = Power
検索 = Search
検索の上限に届いた = Hit search cap
検索の上限に届く予算 = Budget to hit search cap
検索の層 = Search layers
検索の層の上限 = Search layer cap
検索の買い方 = Search buying plan
検索ボリュームが少ないキーワードの数 = Low search volume keywords
検索以外 = Non-search
検索以外の媒体 = Non-search media
検索数の出どころ = Source of search volume
検索語句 = Search terms
検証と改善 = Testing and improvement
検証の報告 = Test report
業種 = Industry
業種平均 = Industry average
業種（英語） = Industry (English)
構造化スニペット = Structured snippets
権限 = Permission
横 = Horizontal
機械で照らせなかった語 = Terms not machine-checkable
機械用の表 = Machine-readable tables
次にやることの候補 = Next action candidates
次に引くもの = Look up next
次に本人がすること = Next step for the operator
次の手 = Next move
止まっている理由（原文） = Reason stopped (original)
止めている時間（ミリ秒） = Blocking time (ms)
止めている除外キーワード = Blocking negative keywords
止めてよいかの目安 = OK to stop? (guide)
止められているキーワード = Blocked keywords
正方形 = Square
正解 = Correct answer
残り = Remaining
残りの予算 = Remaining budget
残りの日の目標（1 日あたり） = Target per remaining day
残り日数 = Remaining days
段 = Stage
段ごと = By stage
毎日のまとめ = Daily summary
比べた単価の出どころ = Source of compared unit cost
比べた単価（円） = Compared unit cost (JPY)
比べた広告の数 = Ads compared
比べた相手 = Compared with
比べ方 = Comparison method
比例 = Linear
比率 = Aspect ratio
比率が合わない枠 = Slots with mismatched ratio
比率の許容 = Ratio tolerance
比率は合うが条件を満たさない枠 = Ratio matches but other conditions fail
比率（幅÷高さ） = Ratio (width ÷ height)
比較期間 = Comparison period
比較期間の日数 = Days in comparison period
比較検討 = Consideration
気になる点 = Concerns
決まり = Rules
決まり文句 = Stock phrases
決め方 = How decided
決定係数 = R-squared
決定木の場所 = Decision tree location
決定木（そのまま） = Decision tree (verbatim)
注意 = Warnings
注記 = Notes
注記_使いすぎ = Notes_overspend
消化金額 = Amount spent
消化金額（円） = Amount spent (JPY)
深さ = Depth
渡した獲得単価のとき（月） = At the given CPA (month)
測った結果 = Measured results
測り方 = Measurement method
測れたか = Measured?
測れなかった道具 = Tools that could not measure
点 = Data points
点の出どころ = Source of points
点検 = Checks
点検した範囲 = Scope checked
点検していない決まり = Rules not checked
点検のまとめ = Check summary
点検の一覧 = Checks list
点検の全部の結果 = All check results
点検の所見 = Check findings
点検の期間 = Check period
点検の範囲 = Check scope
点検表 = Checklist
無いもの = Missing
無い種類と広告グループ = Missing types and ad groups
照らした数 = Number checked
照らした点 = Points checked
片方 = Only one
版 = Version
状態 = Status
状態ごとの使い方（型08） = Usage by state (型08)
状態ごとの打ち手（型06§5） = Actions by state (型06§5)
状態の使い方（型08 の使い方の表） = How to use states (型08 usage table)
状態（原文） = Status (original)
獲得に使ってよい割合 = Share allowed for acquisition
獲得単価（実績か予定） = CPA (actual or planned)
率 = Rate
率の幅 = Rate interval
理由 = Reason
生データの保存先 = Raw data saved to
生涯の粗利（LTV） = Lifetime gross profit (LTV)
用語 = Term
画 = Visual
略号 = Abbreviation
番号 = Ref
番号つきのしきい値の数 = Numbered thresholds
異常の速報 = Anomaly alert
監査の重大度（35 §2-6） = Audit severity (35 §2-6)
目印 = Signals
目安 = Guide
目標 = Goal
目標に対する割合（%） = Share of target (%)
目標の CPA = Target CPA
目標の CPA に届くには = To reach target CPA
目標の ROAS = Target ROAS
目標の ROAS を CPA に直すと = Target ROAS as CPA
目標の件数 = Target conversions
目標の件数に要る予算 = Budget needed for target conversions
目標・計画との差 = Vs target and plan
目標広告費用対効果の下限 = Minimum target ROAS
目次 = Table of contents
目的 = Objective
目的・フォーマットに合わせた問い = Questions by objective and format
直し方 = How to fix
直し方の案 = Suggested fix
直すもの = To fix
直前の指標 = Preceding metric
直帰率（%） = Bounce rate (%)
直接の権限 = Direct permission
直近 3 か月の平均 = Last 3 months average
直近 30 日の成果の件数 = Conversions in last 30 days
着地 URL = Landing URL
着地 URL の見本 = Sample landing URLs
知らせ = Notices
知見の種類 = Insight type
知識ベース = Knowledge base
知識ベースの出どころ = Knowledge base source
知識ベースの根拠 = Knowledge base evidence
知識ベースの表に無い属性（点検していない） = Attributes not in the KB table (not checked)
知識メモ = Notes
決定木 = decision tree
教える = Teach
渡す = Supply
囲う = Scope
換える = Price
束ねる = Group
事業を変える = Change the business
判断の規則集 = Decision rules
用語集 = Glossary
解説 = Notes
暫定 = provisional
判定不能 = inconclusive
比べる相手は前の期間だけでなく、目標と計画も（target_cpa_yen・target_roas・plan_* を渡すと「目標・計画との差」が出る） = Compare not only with the previous period but also with targets and plan (pass target_cpa_yen, target_roas, plan_* to get "Vs target and plan")
CSV の数字は書き出した時点のもの = CSV numbers are as of export time
成果は後から足されるので、同じ期間でも API や後の書き出しと合わないことがある = Conversions are added later, so they may differ from the API or later exports for the same period
スプレッドシートにするときは report_sheet_plan(束ID, levels=False) = For a spreadsheet use report_sheet_plan(bundle ID, levels=False)
広告グループ別などの階層のタブは API の束だけ = Level tabs such as by ad group are only for API bundles
媒体が分からなかった = Could not tell the media
コンバージョン値の列が無いので、値は 0 とした（ROAS は出ない） = There is no conversion value column, so value was set to 0 (no ROAS)
カンマ = comma
月 = Mon
火 = Tue
水 = Wed
木 = Thu
金 = Fri
土 = Sat
日 = Sun
回 = times
件 = items
確定 = settled
未確定（遅れて足される） = provisional (added later)
掛ける = multiply
割る = divide
媒体の指定なし = Media not specified
（名前なし） = (no name)
広告が表示された回数 = Number of times ads were shown
広告がクリックされた回数 = Number of times ads were clicked
使った金額 = Amount spent
成果の件数（媒体の数え方のまま。小数は媒体のアトリビューションで按分されたもの） = Number of conversions (as the platform counts them; decimals come from the platform's attribution split)
成果に付いた値の合計 = Total value attached to conversions
クリック数 ÷ 表示回数 = Clicks ÷ impressions
費用 ÷ クリック数 = Cost ÷ clicks
コンバージョン ÷ クリック数 = Conversions ÷ clicks
費用 ÷ コンバージョン（CPA） = Cost ÷ conversions (CPA)
コンバージョン値 ÷ 費用 = Conversion value ÷ cost
コンバージョン値 ÷ コンバージョン = Conversion value ÷ conversions
費用 ＝ 表示回数 × クリック率 × クリック単価 = Cost = impressions × CTR × CPC
コンバージョン ＝ 表示回数 × クリック率 × コンバージョン率 = Conversions = impressions × CTR × conversion rate
コンバージョン単価 ＝ クリック単価 ÷ コンバージョン率 = Cost per conversion = CPC ÷ conversion rate
増減率 = Change
変化率 = Change rate
要因と寄与の割合 = Factors and contribution share
費用の変化への寄与 = Contribution to cost change
コンバージョンの変化への寄与 = Contribution to conversion change
前週 = Previous week
前年同期 = Same period last year
前年の同じ日付 = Same dates last year
前年の同じ日付（2/29 は 365 日前） = Same dates last year (2/29 maps to 365 days earlier)
CSV の日付のまま（媒体の管理画面のタイムゾーン） = Dates as in the CSV (the ad platform UI's time zone)
今の期間は全部、成果を確定とみなした日より前 = The whole current period is before the day treated as final for conversions
今の期間のコンバージョン・コンバージョン率・コンバージョン単価は、確定すると良くなる向きに動く = Conversions, conversion rate and cost per conversion in the current period will move in a better direction once final
比較期間は確定しているので、今の期間が不利に見える = The comparison period is final, so the current period looks worse
文章では「暫定」と書く = Write "provisional" in the text
前後の差は原因の証明ではない = A before/after difference does not prove the cause
期間の中の変更は get_change_history、前後の差の確からしさは measure_effect で見る = Use get_change_history for changes in the period and measure_effect for how reliable the before/after difference is
レポートの数字の束 = Report number bundle
数字はここで決まった定義で計算した = The numbers were calculated here with fixed definitions
文章を書いたら report_number_check で、文章の数字が全部この束にあるかを確かめる = After writing the text, check with report_number_check that every number in it is in this bundle
表は「表」の欄をそのまま使い、打ち直さない = Use the "Table" field as is; do not retype it
金額は円、率は %、率の差は pt = Amounts in JPY, rates in %, rate differences in pt
内訳はキャンペーンごと = Breakdown by campaign
内訳は広告グループごと = Breakdown by ad group
目標以内 = within target
目標以上 = at or above target
目標を超えている = over target
目標に届いていない = below target
健全（90〜110%） = healthy (90 to 110%)
注意（80〜90% か 110〜120%） = caution (80 to 90% or 110 to 120%)
危険（80% 未満か 120% 超） = danger (under 80% or over 120%)
割れない（費用 0） = cannot divide (cost 0)
割れない（コンバージョン 0 件） = cannot divide (0 conversions)
分けられない（要因のどれかが 0） = cannot split (one of the factors is 0)
分けられない（前か今が 0 か、割れない） = cannot split (previous or current is 0, or cannot divide)
比較期間に実績なし（新しく出た） = no activity in the comparison period (new)
今の期間に実績なし（止まった） = no activity in the current period (stopped)
コンバージョン値が今も前も 0 なので、ROAS と 1件あたりの値は出していない = Conversion value is 0 in both periods, so ROAS and value per conversion are not shown
確かめの段ごと = Per check step
1. 認証ファイル = 1. Credentials file
2. Google 広告 API = 2. Google Ads API
3. 許可リスト = 3. Allowlist
3. 許可リストのアカウント = 3. Accounts in the allowlist
3. 許可リストの広告アカウント = 3. Ad accounts in the allowlist
1-2. トークンの権限 = 1-2. Token permissions
読める = readable
読めない = not readable
はい = yes
いいえ = no
よい = OK
無し = none
確かめられなかった（止めない） = could not check (not stopping)
注意（止めない） = caution (not stopping)
無い（マネージャー経由。認証ファイルに login_customer_id が要る） = No (through a manager; the credentials file needs login_customer_id)
API につながらないので、ここで止めた = Stopped here because the API cannot be reached
理由の「直し方」を見る = See "How to fix" in the reason
API にはつながる = The API can be reached
読むアカウントがまだ決まっていない = The accounts to read are not chosen yet
認証ファイルが無いので、ここで止めた = Stopped here because there is no credentials file
README の「入れ方」の 5〜7 を見る = See steps 5 to 7 of the installation section in the README
読めないアカウントがある = Some accounts cannot be read
行の「理由」を見る = See "Reason" in each row
行の理由を見る = See the reason in each row
読めない広告アカウントがある = Some ad accounts cannot be read
Meta もつながった = Meta is connected too
許可リストの広告アカウントを読める = The ad accounts in the allowlist can be read
Meta の用意がまだ（使わないなら、このままでよい） = Meta is not set up yet (if you do not use it, leave it as is)
マネージャーのアカウントには実績が無い = Manager accounts have no performance
配下のアカウントの ID を許可リストに入れる = Put the IDs of the accounts under it in the allowlist
知識メモ・運用の型 = Notes and Playbook notes
短い見出し = Short headlines
短い説明文 = Short description
確かめ = Check
確かめの度合い = Verification level
確かめること = What to check
確かめる範囲 = Range to check
確認の問い = Check questions
確認日 = Checked
確認日が書かれていないファイル = Files without a checked date
確認日の範囲 = Checked date range
種類 = Type
種類ごと = By type
種類の名前 = Type name
種類別 = By kind
空の行 = Empty rows
空白 = Whitespace
窓 = Window
窓と基準 = Window and basis
符号が違う = Sign differs
答え合わせ = Answer check
管理アカウント = Manager account
管理画面との違い = Differences from the UI
節 = Section
節の字数 = Section length
節の数 = Number of sections
範囲 = Range
範囲の中か = Within range?
粗利 = Gross profit
粗利率 = Gross margin
終了 = End
組 = Pair
組み合わせの見出しの作り手 = Who made the combined headline
経路 = Route
経路別 = By route
経過分の実績 = Actuals so far
経過日数 = Days elapsed
経過日数で按分した計画 = Plan prorated by days elapsed
結果 = Results
結果が 0 件で種類の分からない対象 = Targets with 0 results and unknown type
結果が 0 件で種類の分からない対象（残した） = Targets with 0 results and unknown type (kept)
結果の単価 = Cost per result
結果の種類 = Result type
結果の読み方 = How to read results
結論 = Conclusion
絞り込み = Filter
絞り込み（結果の種類） = Filter (result type)
続き = Continue
総合点（100 点満点） = Overall score (out of 100)
総額 = Total amount
編集 = Editing
編集基準の根拠 = Editorial policy evidence
縦 = Vertical
置き場所 = Placement
考え方 = The approach
自動で作られた見出し・説明文 = Auto-generated headlines/descriptions
良 = Better
色 = Color
行 = Rows
行き先 = Destination
行の中身 = Row contents
行の合計 = Row total
行動 = Action
行動を促すフレーズ = Call to action
行動を促すフレーズに付く見出し = Headline attached to call to action
行動を促すフレーズの見出し = Call-to-action headline
行動を促す文 = Call-to-action text
行数 = Row count
行番号 = Line number
表 = Table
表の行 = Table rows
表示 = Impressions
表示 ID = Display ID
表示 url = Display URL
表示URL = Display URL
表示url = Display URL
表示あたりの CVR（%） = CVR per impression (%)
表示される割合（%） = Impression share (%)
表示した行 = Rows shown
表示していない分の費用（今・前） = Cost of rows not shown (current, previous)
表示しているキャンペーン = Campaigns shown
表示している件数 = Count shown
表示している広告 = Ads shown
表示している数 = Number shown
表示できた割合（%） = Share displayed (%)
表示オプション（アカウント単位） = Assets (account level)
表示オプション（キャンペーン単位） = Assets (campaign level)
表示オプション（広告グループ単位） = Assets (ad group level)
表示パス = Display path
表示回数 = Impressions
表示回数の下振れ = Impressions dropped
表示回数・CPM = Impressions and CPM
表示速度の生データ = Page speed raw data
表示速度（スマホ） = Page speed (mobile)
裁定 = Ruling
補足 = Supplement
要る予算 = Budget needed
要る媒体費 = Media spend needed
要因 = Causes
要因の分解 = Factor decomposition
要因の変化率（%） = Factor change (%)
要求するスコープ = Requested scopes
見えた上限のヘッダー = Rate limit headers seen
見えている検索語句の数 = Visible search terms
見えない範囲 = Not visible
見たもの = Checked items
見た数字 = Numbers seen
見た日 = Date checked
見た日の数字 = Numbers on the date checked
見た日の費用（円） = Cost on the date checked (JPY)
見つかった印 = Marks found
見つかった目印 = Signals found
見つからない = Not found
見つからなかった目印 = Signals not found
見つけたい率 = Target rate
見つけたい率の案 = Target rate options
見ていない = Not checked
見ておきたい変更（自動適用・自動ルール・スクリプト・API など） = Changes worth checking (auto-apply, automated rules, scripts, API, etc.)
見出し = Headlines
見出しと着地 URL の組み合わせ = Headline and landing URL combinations
見出しの本数 = Number of headlines
見出しの行 = Header rows
見出し・説明文の出どころ = Source of headlines/descriptions
見込みを出せない理由 = Why no estimate
見込み（月） = Estimate (month)
見込み（期間に換算） = Estimate (converted to period)
規則 = Rule set
規則の番号 = Rule ID
言葉 = Words
言語 = Language
言語 ID = Language ID
言語の指定 = Language targeting
言語の指定の件数 = Language targeting count
言語コード = Language code
計上日 = Attribution date
計測の条件 = Measurement conditions
計画に対する消化（%） = Spend vs plan (%)
計画の日数 = Plan days
計画の期間 = Plan period
計画（期間の全体） = Plan (whole period)
計算 = Calculation
計算の時間（秒） = Computation time (s)
計算方法 = Calculation method
記録 = Record
記録した内容 = Recorded content
記録の id = Record id
記録の仕方 = How to record
設定 = Settings
許可（allow） = Allowed (allow)
許容できる獲得単価 = Acceptable CPA
許容の単価で獲得したとき（月） = When acquired at acceptable CPA (month)
評価の時期 = When to evaluate
試算（この予算のとき） = Estimate (at this budget)
該当するキーワード = Matching keywords
詳細の行 = Detail rows
認知 = Awareness
語 = Terms
語が 1 つも出てこないキーワードの数 = Keywords whose terms never appear
語（すべて含む） = Terms (all included)
語（問いと分野にすべて含む） = Terms (all in question and field)
説明文 = Descriptions
説明文 1 = Description 1
説明文 2 = Description 2
説明文1 = Description 1
説明文2 = Description 2
説明文の本数 = Number of descriptions
読み手 = Audience
読み方 = How to read
読み方の注意 = Reading caveats
読むには = To read
読めた = Readable
読めない理由 = Why not readable
読めない行 = Unreadable rows
読めなかった = Could not read
読めなかったアカウント = Accounts not readable
読めなかった材料 = Inputs not readable
読めなかった理由 = Why it could not be read
読んだ場面 = Scenes read
読んだ行 = Rows read
誰が・いつ・どれだけ = Who, when, how much
誰の判断 = Whose decision
誰の判断か = Whose decision
誰の意見 = Whose opinion
誰の提案 = Proposed by
誰の案 = Whose proposal
費用 = Cost
費用の7日平均 = Cost 7-day average
費用の変化への寄与（%） = Contribution to cost change (%)
費用の構成比（%） = Cost share (%)
費用（円） = Cost (JPY)
資源 = Resources
購入 = Purchases
転送先 = Redirect target
近さ = Closeness
返した = Returned
返らなかった ID = IDs not returned
追加・除外の状態 = Added/excluded status
逆算 = Reverse calculation
通貨 = Currency
週次_社外用 = Weekly_external
週次_自分用 = Weekly_self
進み具合（%） = Progress (%)
遅れ = Delay
運用の型 = Playbook notes
運用の型の規則（型08。いつ・何をするか） = Decision rules (型08: when and what to do)
道具の版 = Tool version
選び方 = How chosen
選んだ形 = Chosen form
部品 = Parts
配り方 = Allocation
配信の状況（原文） = Delivery status (original)
配信地域 = Delivery region
重さ = Severity
重複の組 = Duplicate pairs
重複の組の数 = Number of duplicate pairs
金額 = Amount
鈍り始める額 = Saturation start amount
鈍る = Saturating
鈍る形の S（鈍り始める額） = S of the saturating form (saturation start)
長い見出し = Long headlines
長さ = Duration
長さ（秒） = Duration (s)
開始 = Start
関係しそうな記述 = Possibly related statements
関係する基準と点検 = Related criteria and checks
関係する設定 = Related settings
除外の一致方式 = Negative match type
除外キーワード = Negative keywords
除外キーワードの置き場所別 = Negative keywords by location
階層ごとのタブ = Tabs by level
難しさ = Difficulty
音 = Sound
音のロゴ = Sonic logo
音声 = Audio
音声の形式 = Audio format
音楽 = Music
項目 = Fields
項目ごとの本数 = Count per field
順 = Rank
頭打ち = Capped
題名 = Title
飛ばした行 = Skipped rows
食い違いの内容 = Conflict details
食い違いの記述 = Conflicting statements
骨組み = Outline
骨組みの保存先 = Outline saved to
高 = High
高さ = Height
設定の状態 = Setting status
大きさの目安 = Size guide
認証ファイル = Credentials file
Google 広告 API = Google Ads API
許可リスト = Allowlist
各アカウント = Each account
次にすること = Next steps
つまずいた段 = Step that failed
段の結果 = Step results
読めた件数 = Readable count
出典 URL = Source URL
元の場所 = Original location
主に引く分類 = Main categories to look up
触ってはいけないもの = What not to touch
できる／できない = Can / cannot
確かめ方 = How to verify
なぜそうなるか = Why it happens
打ち手 = Actions (fixes)
副作用・注意 = Side effects and cautions
誰の主張か・出典 = Whose claim and source
時期 = Timing
条件・反対意見 = Conditions and opposing views
接頭辞 = Prefix
6 類との対応 = Mapping to the 6 categories
優先の順位 = Priority order
条件・例外 = Conditions and exceptions
英語 = English name
略語・別名・旧称 = Abbreviations, aliases, old names
意味 = Meaning
間違えやすい点 = Common mistakes
くわしく = Details in
引く場所 = Where to look up
使う状態 = States used
可否 = Allowed?
核となる理解 = Core understanding notes
ルール統合表 = Integrated rule table
理解度テスト = Quiz
裏取りの記録 = Verification records
もっともらしい誤り = Plausible mistake
正しくは = Correct version
なぜ間違えるか = Why it is mistaken
核となる理解・運用の型（体系） = Core understanding and the Playbook
表記 = Notation
運用の型（体系） = the Playbook
置く類 = Category placed in
理由（直接書き換える入力口） = Reason (input it directly rewrites)
副次の効き先 = Secondary effects
何を決めるか = What it decides
主な効き先 = Main effect
効くまでの時間 = Time to take effect
戻せるか = Reversible?
副作用 = Side effects
学習への影響 = Effect on learning
根拠と参照 = Evidence and references
スイッチ（§3 の ID） = Switch (ID in §3)
人が決めていたどの類を任せるか = Which human-decided category is delegated
任せたあと人に残る制御 = Control left to humans after delegating
任せる前に満たすべき前提 = Prerequisites before delegating
該当する規則 = Applicable rules
矛盾しない理由 = Why it does not conflict
起きやすい症状 = Typical symptoms
何を疑うか = What to suspect
最初に見る画面 = First screen to look at
見る点 = Points to look at
中身（ABCD ほか、38） = Contents (ABCD etc., 38)
Meta 広告 = Meta Ads
ChatGPT の広告 = ChatGPT Ads
LINEヤフー広告 = LINE Yahoo Ads
Microsoft 広告 = Microsoft Ads
TikTok 広告 = TikTok Ads
X の広告 = X Ads
Google 広告 = Google Ads
方式 = Auth method
スコープ = Scopes
アクセストークンの期限（UTC） = Access token expiry (UTC)
""")

# 返り値のキーを作る f 文字列（{...} の所は英語にしてはめる）
KEY_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"^確認日から (\d+) 日を過ぎたファイル$"), "Files more than {0} days past the checked date"),
    (re.compile(r"^候補（クリック 0・表示 (\d+) 回以上・まだ除外されていない）の数$"),
     "Candidates (0 clicks, {0}+ impressions, not yet excluded)"),
    (re.compile(r"^(.+?) だけ$"), "Only in {0}"),
    (re.compile(r"^(.+?) の中の重複$"), "Duplicates in {0}"),
    (re.compile(r"^(.+?) の表記$"), "As written in {0}"),
    (re.compile(r"^Insights の (.+)$"), "Insights {0}"),
    (re.compile(r"^結果（(.+)）$"), "Results ({0})"),
    (re.compile(r"^前（1 日あたり、(.+)）$"), "Before (per day, {0})"),
    (re.compile(r"^後（1 日あたり、(.+)）$"), "After (per day, {0})"),
    (re.compile(r"^(.+?)（今）$"), "{0} (current)"),
    (re.compile(r"^(.+?)（前）$"), "{0} (previous)"),
    (re.compile(r"^コンバージョン率 ×(.+?)（(.+)）$"), "Conversion rate ×{0} ({1})"),
    (re.compile(r"^(.+?)ごと$"), "By {0}"),
    (re.compile(r"^([A-Za-z_0-9]+): (.+)$"), "{0}: {1}"),
]

# 媒体の名前（文の中にはめ込まれる）
LABELS = {
    "Google 広告": "Google Ads", "Google広告": "Google Ads", "Meta 広告": "Meta Ads", "Meta": "Meta",
    "LINEヤフー広告": "LINE Yahoo Ads", "LINEヤフー": "LINE Yahoo", "ChatGPT の広告": "ChatGPT Ads", "ChatGPT 広告": "ChatGPT Ads",
    "Microsoft 広告": "Microsoft Ads", "TikTok 広告": "TikTok Ads", "X の広告": "X Ads", "GA4": "GA4",
    "Search Console": "Search Console", "開始日": "Start date", "終了日": "End date",
}

# ---------------- よく出る決まった文（文ごとに丸ごと） ----------------

VALUES = _table("""
ある = present
無い = missing
見つからない = not found
有効 = enabled
指定なし（いまの設定） = Not specified (current settings)
なし（知識ベース） = None (knowledge base)
いまのファイル（呼ぶたびに読み直す） = Current files (re-read on every call)
ファイル 1 本ごと = Per file
まだ無い = Not yet available
AI の提案（未承認） = AI suggestion (not approved)
道具の提案（未承認） = Tool suggestion (not approved)
場所を確かめる = Check the location
場所を確かめる（connect token で作れる） = Check the location (you can create it with connect token)
ほかのユーザーも読める権限になっている = Other users can read this file
chmod 600 で本人だけにする = Run chmod 600 so only you can read it
この道具のフォルダの中にある = It is inside this tool's folder
誤って公開しないよう、フォルダの外へ移す = Move it outside the folder so it is not published by mistake
鍵のファイルの JSON が読めない（中身は表示しない） = The key file's JSON cannot be read (contents not shown)
鍵のファイルの形が違う = The key file has the wrong format
鍵だけを 1 行で書く（中身は表示しない） = Write only the key, on one line (contents not shown)
英語 = English
日本語（未訳） = Japanese (not translated yet)
直接 = Direct
通常 = Standard
問題なし = No issues
判定できない = Cannot judge
当てはまる = Applies
当てはまらない = Does not apply
判断できない = Cannot decide
読むだけ = Read-only
数字は知識ベースの行と合う = The numbers match the knowledge base rows
公式 = official
指定なし = Not specified
未決 = undecided
部分一致 = broad match
経験則 = rule of thumb
仮説 = hypothesis
仕様・挙動 = specs and behavior
まだ = not yet
合う = matches
まだ（AI の下書き） = not yet (AI draft)
広告とアセット = Ads and assets
公式ヘルプ = official help
知識ベースの行を引いた = Looked up knowledge base rows
該当なし = None applicable
根拠に経験則・推測を含む。仮説として扱う = The evidence includes rules of thumb or guesses. Treat it as a hypothesis.
指定なし（いまのファイル） = Not specified (current files)
指定なし（全部） = Not specified (all)
なし（計算） = None (calculation)
1. 鍵のファイル = 1. Key file
2. 許可リスト = 2. Allowlist
3. 各広告アカウント = 3. Each ad account
本物のアカウントでは未確認（公式の仕様と模擬の応答のテストで作った） = Not yet verified on real accounts (built from official specs and tests with mocked responses)
直す = fix
必須の欠け = Missing required attribute
必須の属性が空 = A required attribute is empty
その他 = Other
条件つき = conditional
データあり = with data
できない = cannot
できる = can
API のエラー名 = API error name
文字数と本数 = Characters and counts
（なし） = (none)
意味の文の中 = In the meaning text
名前・略語・旧称の一部 = Part of a name, abbreviation or old name
第三者 = third party
研究 = research
推測 = guess
知識メモ = Notes
知識ベースの記述と合う = Matches the knowledge base statement
収まる = fits
率は 0〜1 の割合 = Rates are fractions from 0 to 1
知識ベース全体を、最初に 1 回読む形にまとめたもの = The whole knowledge base condensed to read once at the start
運用の型（体系）の地図。どの問いでどの章を開くか = Map of the Playbook: which chapter to open for which question
3. 鍵のファイルの中身 = 3. Key file contents
4. 許可リストのアカウント = 4. Accounts in the allowlist
X の広告もつながった = X Ads is connected too
許可リストのアカウントを読める = The accounts in the allowlist can be read
X の広告の鍵のファイルの形が違う = The X Ads key file has the wrong format
X の広告の API を読めなかった = Could not read the X Ads API
段の理由を見る = See the reason in each stage
無かった = none
返らなかった = not returned
4 つの値がある（中身は表示しない） = The 4 values are present (contents not shown)
古い更新トークンはもう効かないので、OAuth 2.0 の手順でトークンを取り直す = The old refresh token no longer works, so get a new token with the OAuth 2.0 steps
""")

# 長い決まった文（文の中で、そのまま英語に置き換える）
SUBSTRINGS = _table("""
許可リストが空です。本人が端末で `ochinana-ads-connect check` を動かして読むアカウントを選ぶか、AI のアプリの設定の環境変数 ADS_ALLOWED_CUSTOMER_IDS に ID（カンマ区切り、10 桁）を入れて、起動し直してください = The allowlist is empty. Run `ochinana-ads-connect check` in your own terminal to choose the accounts to read, or put the IDs (comma-separated, 10 digits) in the environment variable ADS_ALLOWED_CUSTOMER_IDS in the AI app's settings, then restart it.
Google Cloud のプロジェクトの利用権限が Test のまま（テスト用のアカウントしか読めない）。Cloud の「Google Ads API の概要」のページで Explorer を申請する。無料トライアルのプロジェクトや、請求が止まっているプロジェクトは断られる = The Google Cloud project's access level is still Test (only test accounts can be read). Apply for Explorer on the "Google Ads API overview" page in Cloud. Free-trial projects and projects with billing stopped are rejected.
このログインにアカウントを読む権限が無い。マネージャー（MCC）経由で読むなら、認証ファイルに login_customer_id（マネージャーの 10 桁）を書く = This login has no permission to read the account. To read through a manager (MCC) account, write login_customer_id (the manager's 10 digits) in the credentials file.
アカウントが有効でない（停止・解約・作りかけ）。管理画面で状態を確かめる = The account is not enabled (suspended, cancelled or not finished). Check its status in the Google Ads UI.
開発者トークンは 2026-09-09 に廃止された。認証ファイルの developer_token の行を消す = Developer tokens were retired on 2026-09-09. Delete the developer_token line from the credentials file.
認証の期限が切れた。connect token で取り直す = The authorization expired. Get a new one with connect token.
認証が取り消された。connect token で取り直す = The authorization was revoked. Get a new one with connect token.
認証ファイルの値が正しくない。connect token で取り直す = The values in the credentials file are wrong. Get new ones with connect token.
1 日の操作の上限に達した（Explorer は本番のアカウントへ 2,880 操作、Basic は 15,000 操作。24 時間の幅で数える） = The daily operation limit was reached (Explorer: 2,880 operations on production accounts, Basic: 15,000, counted over a rolling 24 hours).
短い時間に呼びすぎた。少し待ってから呼び直す = Too many calls in a short time. Wait a little and call again.
2026-09-09 より後に利用権限を上げたプロジェクトで、本番のアカウントだけ AUTHORIZATION_ERROR になる既知の問題がある（テスト用のアカウントは読める）。公式の回避策は、新しい Cloud プロジェクトで Explorer を申請し直すこと = There is a known issue where projects upgraded after 2026-09-09 get AUTHORIZATION_ERROR only on production accounts (test accounts can be read). The official workaround is to apply for Explorer again with a new Cloud project.
キーワードプランナー（forecast_volume）は、利用権限が Basic 以上のプロジェクトでだけ動く（Explorer では使えない）。Basic はブランドの確認のあとに申請する = Keyword Planner (forecast_volume) only works for projects with Basic access or higher (not Explorer). Apply for Basic after brand verification.
リフレッシュトークンが切れたか、取り消された。OAuth の同意画面が「テスト中」だと 7 日で切れるので、「本番」にしてから connect token で取り直す = The refresh token expired or was revoked. If the OAuth consent screen is in "Testing", tokens expire after 7 days, so switch it to "In production" and get a new one with connect token.
つながった。許可リストのアカウントを全部読める。キーワードプランナー（forecast_volume）だけは、Cloud プロジェクトの利用権限が Basic 以上のときに動く。 = Connected. All accounts in the allowlist can be read. Only Keyword Planner (forecast_volume) needs the Cloud project to have Basic access or higher.
①Meta のビジネスポートフォリオ ②開発者のアプリ ③システムユーザーのトークン（広告アカウントの割り当ては「パフォーマンスを確認」だけにすると二重の守り。ads_read だけにできるアプリならそうする） ④その鍵のファイルと環境変数 ⑤許可リスト。手順は README の「Meta 広告を読む」 = (1) a Meta business portfolio (2) a developer app (3) a system user token (assigning the ad account with only "View performance" is a second safeguard; use ads_read only if the app allows it) (4) the key file and the environment variable (5) the allowlist. Steps are in the README section on reading Meta Ads.
①Google Cloud のプロジェクトで Google Analytics Data API と Google Analytics Admin API を有効にする ②サービスアカウントと鍵（JSON）を作る ③そのメールを GA4 のプロパティに閲覧者で足す ④鍵のファイルの場所を ADS_GA4_CREDENTIALS_FILE に入れる ⑤許可リスト（ADS_ALLOWED_GA4_PROPERTY_IDS）。手順は README の「GA4・Search Console を読む」 = (1) enable the Google Analytics Data API and the Google Analytics Admin API in a Google Cloud project (2) create a service account and key (JSON) (3) add its email to the GA4 property as a Viewer (4) put the key file path in ADS_GA4_CREDENTIALS_FILE (5) the allowlist (ADS_ALLOWED_GA4_PROPERTY_IDS). Steps are in the README section on reading GA4 and Search Console.
①Google Cloud のプロジェクトで Google Search Console API を有効にする ②サービスアカウントと鍵（JSON）を作る（GA4 と同じでよい） ③そのメールを Search Console のプロパティにユーザーとして足す ④鍵のファイルの場所を ADS_GSC_CREDENTIALS_FILE に入れる ⑤許可リスト（ADS_ALLOWED_GSC_SITES）。手順は README の「GA4・Search Console を読む」 = (1) enable the Google Search Console API in a Google Cloud project (2) create a service account and key (JSON) (the same as GA4 is fine) (3) add its email to the Search Console property as a user (4) put the key file path in ADS_GSC_CREDENTIALS_FILE (5) the allowlist (ADS_ALLOWED_GSC_SITES). Steps are in the README section on reading GA4 and Search Console.
①Ads Manager で、その広告アカウントの管理者の役割があるかを確かめる ②「設定 > 一般 > API キー」で Advertiser API キーを作る（キーは広告アカウント 1 つに効く。読むだけのキーは無いので、道具の側で読むだけにしている） ③キーを 1 行だけ書いたファイルをこの道具のフォルダの外に置き、chmod 600 にする ④その場所を ADS_CHATGPT_KEY_FILE に入れる ⑤許可リスト（ADS_ALLOWED_CHATGPT_ACCOUNT_IDS）。手順は README の「ChatGPT の広告を読む」 = (1) check in Ads Manager that you have the admin role on the ad account (2) create an Advertiser API key under Settings > General > API keys (one key works for one ad account; there are no read-only keys, so the tool itself only reads) (3) put a file containing only the key on one line outside this tool's folder and chmod 600 it (4) put its path in ADS_CHATGPT_KEY_FILE (5) the allowlist (ADS_ALLOWED_CHATGPT_ACCOUNT_IDS). Steps are in the README section on reading ChatGPT ads.
①LINEヤフー広告 API の申し込み（ルート MCC の管理権限のビジネス ID で、管理画面の「ツール」から。無料） ②API 管理ツールでアプリを登録（クライアント ID・シークレット） ③広告アカウントの「参照権限」だけを持つビジネス ID で認可し、更新トークンを得る（読むだけの二重の守り） ④その 3 つを書いた JSON の場所を ADS_LINEYAHOO_TOKEN_FILE に入れる ⑤許可リスト（ADS_ALLOWED_LINEYAHOO_ACCOUNT_IDS）。手順は README の「LINEヤフー広告を読む」 = (1) apply for the LINE Yahoo Ads API (with a business ID that has admin rights on the root MCC, from Tools in the UI; free) (2) register an app in the API management tool (client ID and secret) (3) authorize with a business ID that only has read permission on the ad accounts and get a refresh token (a second read-only safeguard) (4) put the path of a JSON file with those 3 values in ADS_LINEYAHOO_TOKEN_FILE (5) the allowlist (ADS_ALLOWED_LINEYAHOO_ACCOUNT_IDS). Steps are in the README section on reading LINE Yahoo Ads.
①Microsoft 広告の Super Admin が開発者トークンを申請する ②Microsoft Entra（Azure）でアプリを登録する ③「閲覧者（Viewer）」の役割のユーザーで同意し、更新トークンを得る（読むだけの二重の守り） ④client_id・refresh_token・developer_token・customer_id を書いた JSON の場所を ADS_MICROSOFT_TOKEN_FILE に入れる ⑤許可リスト（ADS_ALLOWED_MICROSOFT_ACCOUNT_IDS）。手順は README の「Microsoft 広告を読む」 = (1) a Microsoft Ads Super Admin applies for a developer token (2) register an app in Microsoft Entra (Azure) (3) consent with a user that has the Viewer role and get a refresh token (a second read-only safeguard) (4) put the path of a JSON file with client_id, refresh_token, developer_token and customer_id in ADS_MICROSOFT_TOKEN_FILE (5) the allowlist (ADS_ALLOWED_MICROSOFT_ACCOUNT_IDS). Steps are in the README section on reading Microsoft Ads.
①会社として TikTok for Business の開発者に登録する（会社のメールとサイトが要る。個人は不可。審査 3 営業日） ②開発者アプリを作り、権限は「Read Ad Account Information」と「Reporting > Consolidated Report」だけにする（審査 2〜3 営業日） ③広告主として承認 URL を開いて承認し、auth_code で長期アクセストークンを受け取る（期限なし） ④トークン（と advertiser_ids）を書いたファイルをこの道具のフォルダの外に置き、chmod 600 にして、その場所を ADS_TIKTOK_TOKEN_FILE に入れる ⑤許可リスト（ADS_ALLOWED_TIKTOK_ADVERTISER_IDS）。手順は README の「TikTok 広告を読む」 = (1) register as a TikTok for Business developer as a company (needs a company email and website; individuals cannot; review takes 3 business days) (2) create a developer app with only the "Read Ad Account Information" and "Reporting > Consolidated Report" permissions (review 2 to 3 business days) (3) open the authorization URL as the advertiser, authorize, and get a long-term access token with auth_code (no expiry) (4) put a file with the token (and advertiser_ids) outside this tool's folder, chmod 600 it, and put its path in ADS_TIKTOK_TOKEN_FILE (5) the allowlist (ADS_ALLOWED_TIKTOK_ADVERTISER_IDS). Steps are in the README section on reading TikTok Ads.
①X の開発者のアカウント（console.x.com）を作り、アプリを作る ②アプリごとに「Ads API Access Form」で Ads API を申し込む（審査は最大 3 営業日。区分は Standard Access。申し込みに読むだけの区分は無いので、道具の側で GET だけにしている） ③承認のあと、トークンを作る（勧めるのは OAuth 2.0。スコープを ads.read と offline.access だけにすると、鍵の側でも読むだけになる。OAuth 1.0a は 2027-01-31 で使えなくなる。1.0a なら Access Token と Secret を作り直し、その広告アカウントで Campaign analyst の役割のユーザーのトークンにする） ④鍵を JSON で書いたファイルをこの道具のフォルダの外に置き、chmod 600 にする ⑤その場所を ADS_X_CREDENTIALS_FILE に入れる ⑥許可リスト（ADS_ALLOWED_X_ACCOUNT_IDS）。手順は README の「X の広告を読む」 = (1) create an X developer account (console.x.com) and an app (2) apply for the Ads API per app with the "Ads API Access Form" (review up to 3 business days; tier Standard Access; the application has no read-only tier, so the tool itself only sends GET) (3) after approval, create a token (OAuth 2.0 is recommended: with only the ads.read and offline.access scopes, the token itself is read-only. OAuth 1.0a stops working on 2027-01-31; for 1.0a, regenerate the Access Token and Secret and use the token of a user with the Campaign analyst role on that ad account) (4) put a JSON key file outside this tool's folder and chmod 600 it (5) put its path in ADS_X_CREDENTIALS_FILE (6) the allowlist (ADS_ALLOWED_X_ACCOUNT_IDS). Steps are in the README section on reading X Ads.
認証ファイルを connect token で作り直すと直ることが多い。 = Recreating the credentials file with connect token usually fixes this.
Meta のシステムユーザーのアクセストークンを 1 行だけ書いたファイルを作り、chmod 600 にする = Create a file containing only the Meta system user's access token on one line, and chmod 600 it
Google Cloud でサービスアカウントの鍵（JSON）を作り、chmod 600 にして、この道具のフォルダの外に置く（GA4 と同じファイルでよい） = Create a service account key (JSON) in Google Cloud, chmod 600 it, and put it outside this tool's folder (the same file as GA4 is fine)
Google Cloud でサービスアカウントの鍵（JSON）を作り、chmod 600 にして、この道具のフォルダの外に置く = Create a service account key (JSON) in Google Cloud, chmod 600 it, and put it outside this tool's folder
Ads Manager の「設定 > 一般 > API キー」で作った Advertiser API キーを 1 行だけ書いたファイルを、この道具のフォルダの外に作り、chmod 600 にする（コンバージョン API キーとは別物） = Create a file outside this tool's folder containing only the Advertiser API key (made in Ads Manager under Settings > General > API keys) on one line, and chmod 600 it (this is not the Conversions API key)
LINEヤフー広告 API のクライアント ID・クライアントシークレット・更新トークンを JSON で書いたファイルを作り、chmod 600 にして、この道具のフォルダの外に置く（README の「LINEヤフー広告を読む」） = Create a JSON file with the LINE Yahoo Ads API client ID, client secret and refresh token, chmod 600 it, and put it outside this tool's folder (see the README section on reading LINE Yahoo Ads)
client_id・refresh_token・developer_token・customer_id を JSON で書いたファイルを作り、chmod 600 にして、この道具のフォルダの外に置く（README の「Microsoft 広告を読む」） = Create a JSON file with client_id, refresh_token, developer_token and customer_id, chmod 600 it, and put it outside this tool's folder (see the README section on reading Microsoft Ads)
TikTok API for Business で、広告主の承認のあと /oauth2/access_token/ で受け取った長期アクセストークンを、JSON（{"access_token": "…", "advertiser_ids": ["…"]}）か 1 行だけで書いたファイルを、この道具のフォルダの外に作り、chmod 600 にする（アプリの secret は入れない） = Create a file outside this tool's folder with the long-term access token received from /oauth2/access_token/ after the advertiser's authorization in TikTok API for Business, either as JSON ({"access_token": "…", "advertiser_ids": ["…"]}) or on one line, and chmod 600 it (do not include the app secret)
鍵の JSON のファイルを、この道具のフォルダの外に作り、chmod 600 にする。勧めるのは OAuth 2.0（スコープ ads.read と offline.access だけ）の access_token・refresh_token・client_id（confidential のアプリなら client_secret も）。OAuth 1.0a なら、開発者コンソール（console.x.com）のアプリの「Keys and tokens」の 4 つの値（API Key・API Key Secret・Access Token・Access Token Secret）。OAuth 1.0a は 2027-01-31 で使えなくなる = Create a JSON key file outside this tool's folder and chmod 600 it. Recommended: OAuth 2.0 (scopes ads.read and offline.access only) with access_token, refresh_token and client_id (plus client_secret for a confidential app). For OAuth 1.0a, the 4 values (API Key, API Key Secret, Access Token, Access Token Secret) from "Keys and tokens" of your app in the X developer console (console.x.com). OAuth 1.0a stops working on 2027-01-31
OAuth 2.0 のアクセストークンが切れたか、取り消された。アクセストークンは 2 時間で切れる。鍵のファイルに refresh_token と client_id があれば道具が作り直す。別の道具（公式の X Ads MCP など）で同じアプリにサインインすると、前のトークンは取り消される = The OAuth 2.0 access token expired or was revoked. Access tokens expire after 2 hours. If the key file has refresh_token and client_id, the tool refreshes it. Signing in to the same app from another tool (such as the official X Ads MCP) revokes the earlier token
この広告アカウントを読む権限が無いか、トークンのスコープに ads.read が無い。ads.read と offline.access で取り直す = The token has no permission to read this ad account, or its scopes do not include ads.read. Get a new token with ads.read and offline.access
更新トークンが使えない。更新トークンは 1 回限りで、使った古いものは効かない。約 6 か月で切れる。別の道具で同じアプリにサインインすると取り消される。ads.read と offline.access でトークンを取り直し、鍵のファイルを書き換える = The refresh token cannot be used. Refresh tokens are single-use, and an old one that was used no longer works. They expire after about 6 months. Signing in to the same app from another tool revokes them. Get a new token with ads.read and offline.access and update the key file
鍵のファイルの client_id・client_secret を確かめる = Check client_id and client_secret in the key file
OAuth 2.0 のアクセストークンが切れているか無いが、鍵のファイルに refresh_token と client_id が無いので作り直せない。スコープに offline.access を入れてトークンを取り直し、refresh_token と client_id も書く = The OAuth 2.0 access token has expired or is missing, and the key file has no refresh_token and client_id, so it cannot be refreshed. Get a new token with offline.access in the scopes, and write refresh_token and client_id too
トークンを作り直しても通らなかった（2 回で止めた）。スコープに ads.read があるか、広告アカウントの役割を確かめる = Refreshing the token did not help (stopped after 2 tries). Check that the scopes include ads.read, and check the role on the ad account
鍵のファイルに access_token が無い（OAuth 2.0 なら access_token、更新するなら refresh_token と client_id も。中身は表示しない） = The key file has no access_token (for OAuth 2.0, access_token; to refresh, also refresh_token and client_id; contents not shown)
鍵のファイルの expires_at は数（UNIX 秒）にする = expires_at in the key file must be a number (UNIX seconds)
OAuth 1.0a には読むだけの区分が無い（Ads API の申し込みの区分は読み書き）。道具は GET だけを呼ぶが、鍵の側でも読むだけにするなら、OAuth 2.0 のスコープ ads.read と offline.access だけのトークンに替える（勧める） = OAuth 1.0a has no read-only tier (the Ads API application tier is read/write). The tool only sends GET, but to make the token itself read-only, switch to an OAuth 2.0 token with only the ads.read and offline.access scopes (recommended)
X は OAuth 1.0a の利用者の認証を終える。アプリは 2027-01-31 までに OAuth 2.0 へ移り、その後は 1.0a の署名は通らない（公式の移行の頁） = X is retiring OAuth 1.0a user authentication. Apps must move to OAuth 2.0 by 2027-01-31; after that, 1.0a signatures stop working (official migration page)
スコープに ads.write がある（書き込みもできるトークン）。道具は GET だけを呼ぶが、鍵の側でも読むだけにするなら、ads.read と offline.access だけでトークンを取り直す = The scopes include ads.write (the token can also write). The tool only sends GET, but to make the token itself read-only, get a new token with only ads.read and offline.access
スコープは ads.read で、ads.write が無い。鍵の側でも読むだけ = The scope is ads.read without ads.write. The token itself is read-only
スコープに ads.read が無い。ads.read と offline.access でトークンを取り直す = The scopes do not include ads.read. Get a new token with ads.read and offline.access
スコープに offline.access が無いので、アクセストークンは約 2 時間で切れて作り直せない = The scopes do not include offline.access, so the access token expires in about 2 hours and cannot be refreshed
refresh_token と client_id がそろっていないので、アクセストークン（2 時間）が切れたら作り直せない = refresh_token and client_id are not both present, so the access token (2 hours) cannot be refreshed when it expires
更新トークンは約 6 か月で 1 回限り。別の道具（公式の X Ads MCP など）で同じアプリにサインインすると、この道具のトークンは取り消される。この道具専用のアプリにする = Refresh tokens last about 6 months and are single-use. Signing in to the same app from another tool (such as the official X Ads MCP) revokes this tool's tokens. Use an app dedicated to this tool
鍵のファイルに scope が無いので分からない（作り直したときに X が返した scope を書き足す） = Unknown because the key file has no scope (add the scope X returns when the token is refreshed)
同期の統計 250 回/15 分、広告アカウントの ID 付きの読み取り 10,000 または 2,000 回/15 分、ID の無い読み取り（GET accounts）5 回/15 分 = Synchronous stats 250 calls / 15 min, reads with an ad account ID 10,000 or 2,000 calls / 15 min, reads without an ID (GET accounts) 5 calls / 15 min
""")

# 文の形（{0} などに、英語にした中身をはめる）
PATTERNS: List[Tuple[re.Pattern, str]] = [(re.compile(p), r) for p, r in [
    (r"^(.+?)の?の許可リストが空$", "The {0} allowlist is empty"),
    (r"^本人が端末で `([^`]+)` を動かし、出た 1 行（(\w+)=…）を AI のアプリの設定に足す$",
     "Run `{0}` in your own terminal and add the printed line ({1}=…) to the AI app's settings"),
    (r"^アカウント (\d+) は許可リストに無いので読まない$", "Account {0} is not in the allowlist, so it is not read"),
    (r"^使えるのは (.+)$", "Allowed accounts: {0}"),
    (r"^(\S+) は(.+?)の許可リストに無いので読まない（API は呼んでいない）$",
     "{0} is not in the {1} allowlist, so it is not read (the API was not called)"),
    (r"^(.+?)の鍵のファイルが無い$", "The {0} key file is missing"),
    (r"^ファイルの場所を環境変数 (\w+) に入れて、AI のアプリを起動し直す$",
     "Put the file path in the environment variable {0} and restart the AI app"),
    (r"^環境変数 (\w+) に認証ファイルの場所を入れて、AI のアプリを起動し直す$",
     "Put the credentials file path in the environment variable {0} and restart the AI app"),
    (r"^環境変数 (\w+) が設定されていない$", "The environment variable {0} is not set"),
    (r"^認証ファイル（google-ads\.yaml）の場所を指定して起動し直す$",
     "Set the path of the credentials file (google-ads.yaml) and restart"),
    (r"^認証ファイルが見つからない: (.+)$", "Credentials file not found: {0}"),
    (r"^(開始日|終了日)は YYYY-MM-DD で指定する（受け取った値: (.+)）$", "{0} must be YYYY-MM-DD (got: {1})"),
    (r"^(開始日|終了日)が実在しない日付: (.+)$", "{0} is not a real date: {1}"),
    (r"^開始日 (\S+) が終了日 (\S+) より後になっている$", "Start date {0} is after end date {1}"),
    (r"^単位は campaign / ad_group / keyword のどれか（日本語でも可）$",
     "level must be one of campaign / ad_group / keyword (Japanese names are also accepted)"),
    (r"^単位は (.+) のどれか（日本語でも可。受け取った値: (.+)）$",
     "level must be one of {0} (Japanese names are also accepted; got: {1})"),
    (r"^level は (.+) のどれか（受け取った値: (.+)）$", "level must be one of {0} (got: {1})"),
    (r"^アカウント ID は 10 桁の数字で指定する（受け取った値: (.+)）$", "The account ID must be 10 digits (got: {0})"),
    (r"^キャンペーン ID は数字で指定する（受け取った値: (.+)）$", "The campaign ID must be a number (got: {0})"),
    (r"^Google 広告 API を呼べなかった（(\w+)）$", "Could not call the Google Ads API ({0})"),
    (r"^Google の認証に失敗した（(\w+)）$", "Google authentication failed ({0})"),
    (r"^API のエラー（HTTP (\d+)）: (.*)$", "API error (HTTP {0}): {1}"),
    (r"^(.+)の許可リストの (\d+) 件$", "{1} in the {0} allowlist"),
    (r"^許可リストの (\d+) 件（(.+)）$", "{0} in the allowlist ({1})"),
    (r"^許可リストの (\d+) 件$", "{0} in the allowlist"),
    (r"^(\d+) バイト$", "{0} bytes"),
    (r"^([-+]?[\d,]+(?:\.\d+)?) ?円$", "{0} JPY"),
    (r"^(\d+) 日$", "{0} days"),
    (r"^(\d+) 件$", "{0} items"),
    (r"^(\d+(?:\.\d+)?) 秒$", "{0} s"),
    (r"^(\S+)〜(\S+)$", "{0} to {1}"),
    (r"^ファイル (.+) に当たるメモが無い$", "No note matches file {0}"),
    (r"^媒体 (.+) は知識ベースに無い$", "Media {0} is not in the knowledge base"),
    (r"^google／meta／lineyahoo／chatgpt のどれかで指定する$", "Use one of google / meta / lineyahoo / chatgpt"),
    (r"^(.+?)の知識ベースのフォルダが見つからない: (.+?)（環境変数 (.+)で場所を指す）$",
     "The {0} knowledge base folder was not found: {1} (set the location with the environment variable {2})"),
    (r"^受け取った値: (.+)$", "Got: {0}"),
    (r"^(.+?)の広告アカウント ID は数字（act_ は付けても付けなくてもよい）$", "The {0} ad account ID must be a number (act_ is optional)"),
    (r"^TikTok の広告アカウント ID（advertiser_id）は数字だけの形（管理画面の広告アカウント ID）$",
     "The TikTok ad account ID (advertiser_id) must be digits only (the ad account ID shown in the UI)"),
    (r"^ChatGPT の広告アカウント ID は adacct_ で始まる形（Ads Manager の設定か GET /v1/ad_account の id）$",
     "The ChatGPT ad account ID starts with adacct_ (from Ads Manager settings or the id of GET /v1/ad_account)"),
    (r"^GA4 のプロパティ ID は数字（properties/ は付けても付けなくてもよい）$", "The GA4 property ID must be a number (properties/ is optional)"),
    (r"^Microsoft 広告のアカウント ID は数字（管理画面の URL の aid=…）$", "The Microsoft Ads account ID must be a number (aid=... in the UI URL)"),
    (r"^英数字の「アカウント番号」ではない$", "It is not the alphanumeric \"account number\""),
    (r"^Search Console のサイトは sc-domain:example\.com か https://example\.com/ の形$",
     "A Search Console site must look like sc-domain:example.com or https://example.com/"),
    (r"^期間は (\d+) 日まで（(.+)）$", "The period can be up to {0} days ({1})"),
    (r"^受け取った期間は (\d+) 日$", "the period given is {0} days"),
    (r"^(\w+) は (.+) のどれか（受け取った値: (.+)）$", "{0} must be one of {1} (got: {2})"),
    (r"^(\w+): (.+)$", "{0}: {1}"),
    (r"^通貨が (\w+)$", "The currency is {0}"),
    (r"^この道具は円のアカウント向けで、実績を読む道具は円以外のアカウントを断る$",
     "This tool is built for JPY accounts; the tools that read performance refuse non-JPY accounts"),
    (r"^(\d+) 件（ID と名前はここに出さない。本人が端末で connect check を動かすと見られる）$",
     "{0} (IDs and names are not shown here; run connect check in your own terminal to see them)"),
    (r"^(.+?)はまだつないでいない（使わないなら、このままでよい）$", "{0} is not connected yet (if you do not use it, leave it as is)"),
    (r"^用意するもの: (.+)$", "What you need: {0}"),
    (r"^本人が端末で `([^`]+)` を動かし、読む広告アカウントを選んで出た 1 行（(\w+)=…）を設定に足す$",
     "Run `{0}` in your own terminal, choose the ad accounts to read, and add the printed line ({1}=…) to the settings"),
    (r"^本物の広告アカウントで、読むだけの呼び出しが通ることを確かめた（(\d{4}-\d{2}-\d{2})）$",
     "Verified on a real ad account that read-only calls work ({0})"),
    (r"^確かめで止まった: (.+)$", "The check stopped: {0}"),
    (r"^([\d.]+)（(\d{4}-\d{2}-\d{2})）$", "{0} ({1})"),
    (r"^今（(.+?)〜(.+?)）$", "Current ({0} to {1})"),
    (r"^前（(.+?)〜(.+?)）$", "Previous ({0} to {1})"),
    (r"^今: (\S+?)〜(\S+?)（(\d+) 日）$", "Current: {0} to {1} ({2} days)"),
    (r"^比較: (\S+?)〜(\S+?)（(\d+) 日、(.+)）$", "Comparison: {0} to {1} ({2} days, {3})"),
    (r"^直前の同じ日数（(\d+) 日）$", "the same number of days just before ({0} days)"),
    (r"^CSV（(.+?)。手元のファイルを読むだけ）$", "CSV ({0}; only reads the local file)"),
    (r"^CSV: (.+?)（(.+)）$", "CSV: {0} ({1})"),
    (r"^(.+?)の変化（([-+][\d.]+%)）のうち、いちばん大きいのは(.+?)（([-\d.]+%)）$",
     "Of the change in {0} ({1}), the largest factor is {2} ({3})"),
    (r"^(.+?)は逆向きに動いて、変化を打ち消している（割合がマイナス）$",
     "{0} moved the other way and offsets the change (negative share)"),
    (r"^(.+?) ([-+][\d.]+%)（寄与 ([-\d.]+)%）$", "{0} {1} (contribution {2}%)"),
    (r"^([-+]?[\d,]+(?:\.\d+)?) ?回$", "{0}"),
    (r"^([-+]?[\d,]+(?:\.\d+)?) ?件$", "{0}"),
    (r"^media で「Google 広告」「Meta」「LINEヤフー」「ChatGPT 広告」などを指定する$",
     "Specify media, e.g. 「Google 広告」 (Google Ads), 「Meta」, 「LINEヤフー」 (LINE Yahoo) or 「ChatGPT 広告」 (ChatGPT ads)"),
    (r"^(型\d+) に「(.+?)」の節が見つからない（見出しが変わった可能性がある）$",
     "No \"{1}\" section was found in {0} (the headings may have changed)"),
    # X の広告（connectors/x_ads.py）の鍵の項目と誤り
    (r"^([A-Za-z_]+)・([A-Za-z_]+)・([A-Za-z_]+)・([A-Za-z_]+) がある（中身は表示しない）$", "{0}, {1}, {2} and {3} are present (contents not shown)"),
    (r"^([A-Za-z_]+)・([A-Za-z_]+)・([A-Za-z_]+) がある（中身は表示しない）$", "{0}, {1} and {2} are present (contents not shown)"),
    (r"^([A-Za-z_]+)・([A-Za-z_]+) がある（中身は表示しない）$", "{0} and {1} are present (contents not shown)"),
    (r"^([A-Za-z_]+) がある（中身は表示しない）$", "{0} is present (contents not shown)"),
    (r"^X の広告の API のエラー（HTTP (\d+)、([A-Z0-9_]+)）: (.+?) 直し方: (.+)$", "X Ads API error (HTTP {0}, {1}): {2} How to fix: {3}"),
    (r"^X の広告の API のエラー（HTTP (\d+)、([A-Z0-9_]+)） 直し方: (.+)$", "X Ads API error (HTTP {0}, {1}). How to fix: {2}"),
    (r"^X の広告の API のエラー（HTTP (\d+)）: (.+?) 直し方: (.+)$", "X Ads API error (HTTP {0}): {1} How to fix: {2}"),
    (r"^X の広告の API のエラー（HTTP (\d+)） 直し方: (.+)$", "X Ads API error (HTTP {0}). How to fix: {1}"),
    (r"^X の広告の API のエラー（HTTP (\d+)、([A-Z0-9_]+)）: (.+)$", "X Ads API error (HTTP {0}, {1}): {2}"),
    (r"^X の広告の API のエラー（HTTP (\d+)、([A-Z0-9_]+)）$", "X Ads API error (HTTP {0}, {1})"),
    (r"^X の広告の API のエラー（HTTP (\d+)）: (.+)$", "X Ads API error (HTTP {0}): {1}"),
    (r"^X の広告の API のエラー（HTTP (\d+)）$", "X Ads API error (HTTP {0})"),
    (r"^X のトークンを作り直せなかった（HTTP (\d+)、([A-Za-z0-9_.-]+)）: (.+)$", "Could not refresh the X token (HTTP {0}, {1}): {2}"),
    (r"^X のトークンを作り直せなかった（HTTP (\d+)、([A-Za-z0-9_.-]+)）$", "Could not refresh the X token (HTTP {0}, {1})"),
    (r"^X のトークンを作り直せなかった（HTTP (\d+)）: (.+)$", "Could not refresh the X token (HTTP {0}): {1}"),
    (r"^X のトークンを作り直せなかった（HTTP (\d+)）$", "Could not refresh the X token (HTTP {0})"),
    (r"^X のトークンの発行の口につながらなかった（(\w+)）$", "Could not reach the X token endpoint ({0})"),
    (r"^新しいトークンを鍵のファイルに保存できなかった（(\w+)）$", "Could not save the new token to the key file ({0})"),
    (r"^鍵のファイルの ([A-Za-z_]+) は文字列にする（中身は表示しない）$", "{0} in the key file must be a string (contents not shown)"),
    (r"^鍵のファイルの ([A-Za-z_]+) に空白が入っている（中身は表示しない）$", "{0} in the key file contains whitespace (contents not shown)"),
    (r"^問 (\d+)$", "Q{0}"),
    (r"^超過（(\d+) 超える）$", "over (by {0})"),
]]


# ---------------- 訳す部品 ----------------

def _group(g: Optional[str]) -> Optional[str]:
    """文の形にはめる中身。日本語が無ければそのまま。訳せなければ None。"""
    if g is None:
        return ""
    g = g.strip()
    if not has_japanese(g) or re.fullmatch(r"型\d+(?:§[\d-]+)?|状\d|規\w{1,2}-\d+|閾\d+", g):  # ID と参照はそのまま
        return g
    for table in (LABELS, VALUES, KEYS):
        if g in table:
            return table[g]
    out, ok = _sentence(g)
    return out if ok else None


def key(k: Any) -> Any:
    """返り値の dict のキーを英語に。訳せなければそのまま。"""
    if not isinstance(k, str) or not has_japanese(k):
        return k
    if k in KEYS:
        return KEYS[k]
    for pat, rep in KEY_PATTERNS:
        m = pat.match(k)
        if m:
            parts = [_group(g) for g in m.groups()]
            if all(p is not None for p in parts):
                return rep.format(*parts)
    return k


def _split_sentences(s: str) -> List[str]:
    """「。」で切る。かっこの中の「。」では切らない。"""
    out, cur, depth = [], [], 0
    for ch in s:
        if ch in "（(「『[【":
            depth += 1
        elif ch in "）)」』]】" and depth:
            depth -= 1
        if ch == "。" and depth == 0:
            out.append("".join(cur).strip())
            cur = []
            continue
        cur.append(ch)
    rest = "".join(cur).strip()
    if rest:
        out.append(rest)
    return [x for x in out if x]


def _one(sent: str) -> Optional[str]:
    """1 文を英語に。訳せなければ None。"""
    if not has_japanese(sent):
        return sent
    for table in (VALUES, KEYS, LABELS):
        if sent in table:
            return table[sent]
    for pat, rep in PATTERNS:
        m = pat.match(sent)
        if m:
            parts = [_group(g) for g in m.groups()]
            if all(p is not None for p in parts):
                return rep.format(*parts)
    for sep, join in (("／", " / "), ("、", ", ")):  # 並び（「A、B、C」）は、1 つずつ訳せたときだけ
        if sep in sent and not _inside_brackets(sent, sep):
            items = [_one(x.strip()) for x in sent.split(sep)]
            if all(x is not None for x in items):
                return join.join(items)
    return None


def _inside_brackets(s: str, sep: str) -> bool:
    """区切りの文字が、かっこの中にしか無いか（そのときは並びとして切らない）。"""
    depth = 0
    for ch in s:
        if ch in "（(「『[【":
            depth += 1
        elif ch in "）)」』]】" and depth:
            depth -= 1
        elif ch == sep and depth == 0:
            return False
    return True


def _sentence(s: str) -> Tuple[str, bool]:
    """1 行の文。全部の文が訳せたときだけ英語にする（半分だけ英語にしない）。"""
    if not has_japanese(s):
        return s, True
    for table in (VALUES, KEYS):
        if s in table:
            return table[s], True
    work = s
    for ja, en in SUBSTRINGS.items():
        if ja in work:
            work = work.replace(ja, en.rstrip("."))  # 「。」は残して、あとで文に切る
    if not has_japanese(work.replace("。", "")):
        parts = [x.strip() for x in work.split("。") if x.strip()]
        return ". ".join(p.rstrip(".") for p in parts) + ("." if len(parts) > 1 or s.rstrip().endswith("。") else ""), True
    # Google 広告 API のエラー（client.explain_api_error の形）
    if work.startswith("Google 広告 API のエラー。"):
        body = work[len("Google 広告 API のエラー。"):]
        hint = ""
        if " 直し方: " in body:
            body, hint = body.split(" 直し方: ", 1)
        body = re.sub(r"（request_id (\S+?)）", r" (request_id \1)", body)
        text = "Google Ads API error. " + body + (f" How to fix: {hint}" if hint else "")
        return (text, True) if not has_japanese(text) else (s, False)
    parts = _split_sentences(work)
    done = []
    for p in parts:
        r = _one(p)
        if r is None:
            return s, False
        done.append(r.rstrip(".") if r.endswith(".") else r)
    tail = "." if s.rstrip().endswith("。") or len(done) > 1 else ""
    return ". ".join(done) + tail, True


_LINE_HEAD = re.compile(r"^(\s*(?:#{1,6}\s+|[-*・]\s*|\d+\.\s+|>\s*)?)(.*?)(\s*)$")


def _cell(c: str) -> Tuple[str, bool]:
    s = c.strip()
    if not has_japanese(s):
        return c, True
    if s in VALUES:  # 表のますは値として先に見る（曜日の「月」「日」など）
        return c.replace(s, VALUES[s]), True
    r = key(s) if s in KEYS or any(p.match(s) for p, _ in KEY_PATTERNS) else None
    if r is not None and r != s:
        return c.replace(s, r), True
    out, ok = _sentence(s)
    return (c.replace(s, out), ok)


def text(s: Any, multiline: bool = True) -> Tuple[Any, bool]:
    """値の文を英語に。(結果, 全部訳せたか)。

    1 行の文は、全部の文が訳せたときだけ英語にする。複数行は、Markdown の表のますは 1 つずつ訳し
    （キャンペーン名などは残る）、表でない行は全部の行が訳せたときだけ英語にする。
    multiline=False（知識ベースの本文など）は、複数行の文を触らない。
    """
    if not isinstance(s, str) or not has_japanese(s):
        return s, True
    if "\n" not in s:
        return _sentence(s)
    if not multiline:
        return s, False
    lines, all_ok, prose_ok = [], True, True
    for ln in s.split("\n"):
        if not has_japanese(ln):
            lines.append(ln)
            continue
        if ln.lstrip().startswith("|"):
            cells = ln.split("|")
            new = []
            for c in cells:
                out, ok = _cell(c)
                all_ok &= ok
                new.append(out)
            lines.append("|".join(new))
            continue
        m = _LINE_HEAD.match(ln)
        head, body, tail = m.group(1), m.group(2), m.group(3)
        out, ok = _sentence(body)
        all_ok &= ok
        prose_ok &= ok
        lines.append(head + out + tail)
    if not prose_ok:  # 表でない行が 1 つでも訳せなければ、表のますを含めて元のまま返す（半分だけ英語にしない）
        return s, False
    return "\n".join(lines), all_ok


def error_text(msg: str) -> str:
    """ToolError にする文。en のときだけ英語に。訳せなければ日本語の文に印を付ける。"""
    if not is_en():
        return msg
    out, ok = text(msg)
    return out if ok else f"{msg} [Japanese only: not translated yet]"


# ---------------- 返り値にかける ----------------

class _State:
    def __init__(self, multiline: bool = True):
        self.untranslated = False
        self.files: List[str] = []
        self.multiline = multiline


_PATHLIKE = re.compile(r"(^/|^\.\./|\.(md|csv|tsv|jsonl|json|html|svg|txt|yaml)$)")


def _walk(o: Any, st: _State) -> Any:
    if isinstance(o, dict):
        new: Dict[Any, Any] = {}
        for k, v in o.items():
            if k == "ファイル" and isinstance(v, str):
                st.files.append(v)
            nk = key(k)
            if nk != k and (nk in new or nk in o):  # 英語にすると重なるときは元のキーのまま
                nk = k
            if isinstance(nk, str) and has_japanese(nk):
                st.untranslated = True
            new[nk] = _walk(v, st)
        return new
    if isinstance(o, list):
        return [_walk(x, st) for x in o]
    if isinstance(o, tuple):
        return tuple(_walk(x, st) for x in o)
    if isinstance(o, str):
        out, ok = text(o, st.multiline)
        if not ok and not _PATHLIKE.search(o):  # ファイル名・場所は名前なので、訳せていない文に数えない
            st.untranslated = True
        return out
    return o


def rows_en(rows: List[dict]) -> List[dict]:
    """CSV に書く行の列の名前を英語に（値はそのまま）。ja のときは受け取ったものを返す。"""
    if not is_en():
        return rows
    out = []
    for r in rows:
        new: Dict[Any, Any] = {}
        for k, v in r.items():
            nk = key(k)
            if nk != k and (nk in new or nk in r):
                nk = k
            new[nk] = v
        out.append(new)
    return out


KB_TOOLS = ("kb_overview", "kb_search", "kb_read", "kb_rules", "kb_logic_tree", "kb_glossary", "kb_tips",
            "kb_check_claim", "kb_kata", "kb_quiz", "kb_video_guide")


def japan_specific(tool: str, kwargs: Optional[dict], result: Any, files: Iterable[str]) -> List[str]:
    """日本だけに当てはまる内容の印（en のときに付ける）。"""
    kwargs = kwargs or {}
    out = []
    media = str(kwargs.get("media", "") or "").lower()
    if tool.startswith("lineyahoo_") or (tool.startswith("kb_") and media in ("lineyahoo", "line", "yahoo", "lineヤフー")):
        out.append(f"{JAPAN_ONLY}: LINE Yahoo Ads is an ad platform for Japan; its specs and notes are written for the Japanese market.")
    if any(re.match(r"^(\.\./)?31_", f) or "日本の広告法規" in f for f in files):
        out.append(f"{JAPAN_ONLY}: knowledge base note 31 covers Japanese advertising law and policy (e.g. the Premiums and "
                   "Representations Act, the Pharmaceutical and Medical Device Act). It does not cover other countries' laws.")
    if tool == "ad_text_check":
        out.append(f"{JAPAN_ONLY}: character counts use Google's width rule (half-width = 1, full-width = 2). The limits and "
                   "editorial signals were checked with Japanese ad text; for English text every character counts as 1.")
    if tool in ("cpa_roas_simulate",) and kwargs.get("industry"):
        out.append(f"{JAPAN_ONLY}: industry averages are US medians converted to JPY at usd_jpy; amounts are in JPY.")
    return out


def localize(result: Any, tool: str = "", kwargs: Optional[dict] = None, ja_fallback: str = "") -> Any:
    """道具の返り値を英語にする。ja のときは受け取ったものをそのまま返す。"""
    if not is_en():
        return result
    if isinstance(result, str):  # 文書をそのまま返す道具（get_principles）は、訳さずに印だけ付ける
        return ("[Note: this document is written in Japanese (not translated yet). " + LANGUAGE_NOTE + "]\n\n" + result
                if has_japanese(result) else result)
    st = _State(multiline=tool not in KB_TOOLS)  # 知識ベースの本文（複数行）は、行ごとに混ぜて訳さない
    out = _walk(result, st)
    if not isinstance(out, dict):
        return out
    extra: Dict[str, Any] = {}
    js = japan_specific(tool, kwargs, result, st.files)
    if js:
        extra["japan_specific"] = js
    if tool in KB_TOOLS or tool.startswith("kb_") or tool in ("video_spec_check", "video_storyboard_check", "ad_text_check",
                                                              "feed_check", "image_spec_check", "url_builder"):
        from . import kb  # 循環を避けて、ここで読む

        status = kb.translation_status(st.files, (kwargs or {}).get("media", ""))
        if tool in KB_TOOLS:
            extra["kb_marks"] = KB_MARKS
            extra["kb_terms"] = KB_TERMS
            extra["kb_legend_note"] = KB_LEGEND_NOTE
            if tool == "kb_kata":
                extra["kb_states"] = KB_STATES
        if status:
            extra["kb_language"] = status
            if status.get(KB_NOT_TRANSLATED):
                extra["kb_note"] = ("Some knowledge-base files have no English version yet, so their text is returned in "
                                    f"Japanese ({KB_NOT_TRANSLATED}).")
                st.untranslated = True
    if ja_fallback:
        extra["kb_fallback"] = ("This tool could not read the English version of a knowledge base file (it reads the Japanese "
                                "headings), so it used the Japanese originals for this call. Reason: " + error_text(ja_fallback))
        st.untranslated = True
    if st.untranslated:
        extra["language_note"] = LANGUAGE_NOTE
    return {**out, **extra}


# 知識ベースの札の読み方（運用サイト/i18n/訳し方.md の決まり。札と ID は英語版の中でも日本語のまま残る）
KB_MARKS = {
    "✅": "verified in official sources", "△": "sources disagree (report both)", "❓": "unverified",
    "〔公式〕": "official (the platform's own materials)", "〔データ〕": "data (research or surveys)",
    "〔経験則〕": "rule of thumb (practitioners' claims)", "〔推論〕": "inferred by the Playbook from its formulas (a guide, not an official figure)",
    "〔推測〕": "guess", "〔未確認〕": "unverified", "〔仕様〕": "spec", "〔公式の推奨〕": "official recommendation",
    "〔実務家・仮説〕": "practitioner claim (hypothesis)",
}
KB_STATES = {
    "状0": "0 Stopped", "状1": "1 Measurement unreliable", "状2": "2 Teaching the wrong thing", "状3": "3 Not enough data",
    "状4": "4 Held back by a constraint", "状5": "5 Poor efficiency", "状6": "6 Room to grow", "状7": "7 Plateaued (maintain)",
    "状8": "8 In transition (wait)",
}
KB_TERMS = {
    "運用の型": "the Playbook", "型NN (型04, 型08...)": "a Playbook file (運用の型/NN)", "型08": "Decision rules",
    "6 類（型05）": "Teach / Supply / Scope / Price / Group / Change the business",
    "工1〜工6 / 状0〜状8 / 門 / 問 / 穴": "Step / State / Gate / Q / Gap",
    "閾NN": "threshold NN", "式 N": "formula N", "裁定 N": "ruling N", "規XX-NN": "decision rule ID",
}
KB_LEGEND_NOTE = ("Marks (✅ △ ❓), 〔…〕 tags and IDs stay in Japanese inside the knowledge base text, also in the English files. "
                  "Read them with kb_marks; kb_kata states are listed in kb_states.")


# ---------------- サーバーの説明（英語版） ----------------

INSTRUCTIONS_EN = (
    "OCHINANA's ad operations toolkit. It reads two personal Google Ads accounts and cannot change them (change ideas only go as far "
    "as a draft file via propose_change; the operator runs them in their own terminal with ochinana-ads-change). Check IDs with "
    "list_accounts. Google Ads amounts are in JPY (the Google tools only accept JPY accounts). Meta Ads can be read with "
    "meta_list_accounts, meta_get_performance and meta_get_daily only when the operator has prepared their own token and allowlist "
    "(read-only). For Meta report bundles, anomalies, before/after comparison and checks use report_numbers_meta, meta_get_anomalies, "
    "meta_measure_effect and meta_run_checks. ChatGPT ads are read the same way with chatgpt_list_accounts, chatgpt_get_performance "
    "and chatgpt_get_daily (read-only). LINE Yahoo Ads, Microsoft Ads, TikTok Ads and X Ads can be read with lineyahoo_*, microsoft_*, "
    "tiktok_* and x_* (read-only; not yet verified on real accounts). GA4 and Search Console can be read with ga4_list_properties, "
    "ga4_landing_pages, gsc_list_sites and gsc_search_analytics when the operator has prepared a key and allowlist (read-only). "
    "If nothing connects or the toolkit was just installed, call check_connection.\n"
    "Language: this server runs in English because ADS_LANG=en. Many knowledge-base notes are still in Japanese; when a file has no "
    "English version the text comes back in Japanese and the response says so (kb_language / language_note). Some tool inputs "
    "take Japanese values (listed in each tool's description); you can pass them as shown. Terms: 運用の型 = the Playbook, 型08 = "
    "Decision rules, 6 類 = Teach / Supply / Scope / Price / Group / Change the business. Marks (✅ △ ❓), 〔…〕 tags such as 〔公式〕 and "
    "〔推論〕, and IDs stay in Japanese in the knowledge base; kb_* responses include kb_marks to read them.\n"
    "1. Before answering an ad operations question, always consult the knowledge base. Once at the start of a conversation read "
    "kb_overview and kb_read(file='90') (the core understanding; if missing, kb_read(file='型00')).\n"
    "2. Which tool for which question: can / cannot, limits -> kb_rules. Why -> kb_read (00 and the relevant note). A metric moved "
    "-> kb_logic_tree. What to do next -> kb_kata (kind='状態' to answer the decision tree questions and find the state, then "
    "state='状N' for that state's rules). Advice on how to do something -> kb_tips (say it is a hypothesis). Is a claim true -> "
    "kb_check_claim. Terms -> kb_glossary. Broad search by words -> kb_search. Meta, LINE Yahoo or ChatGPT ads -> add media "
    "(meta / lineyahoo / chatgpt) to kb_* (if that media has no note of that kind, the tool says so) (for numbers use the meta_*, "
    "chatgpt_*, lineyahoo_*, microsoft_* tools, or report_numbers_csv on a CSV exported from the ad platform). Calculations -> the "
    "small tools (ad_text_check, url_builder, unit_economics, budget_pace, cpa_roas_simulate, media_plan_simulate, "
    "fit_response_curve, image_spec_check, significance, data_needed, compare_variants, list_compare, feed_check); never do mental "
    "math. Account diagnosis -> run_checks. Who changed what and when -> get_change_history. Before/after a change -> "
    "measure_effect (only the before/after difference; do not claim causation). What is off the usual level -> get_anomalies. "
    "Reports: for the weekly self report, get the inputs and outline from report_weekly_self; for a monthly report use report_monthly; "
    "for a report to send outside (clients, managers) use report_external, and run report_external_check before sending it; otherwise first build the number "
    "bundle with report_numbers (report_numbers_csv for a platform CSV), write the text only from those numbers, paste the bundle's "
    "table as is, and finally run report_number_check on the text until 'To fix' is 0. Video: production know-how (ABCD and the "
    "process from planning to submission and testing) -> kb_video_guide (filter the process with phase). Script or storyboard "
    "review -> video_storyboard_check (returns questions, not verdicts). Duration, aspect ratio and resolution of a video file -> "
    "video_spec_check. Character counts of video ads -> ad_text_check (video types).\n"
    "3. Marks: say 'unverified' for ❓ and for anything not in the knowledge base. For △ report both statements. Say that 〔推論〕 "
    "(inferred) thresholds are 'a guide, not an official figure'. Tips are hypotheses.\n"
    "4. Before proposing bid or budget changes, check that the upstream steps of the Playbook are settled (measurement -> "
    "definition of results -> narrowing -> assets -> structure -> bids and budget -> expansion) and the time rules (evaluation "
    "period and counts: kb_kata with 閾02 and 閾04, kb_read(file='型04')). Also read get_principles, and get the operator's approval "
    "for any change.\n"
    "5. For items whose checked date is more than 30 days old, suggest re-fetching the source.\n"
    "Specifying files: top-level notes by number (12); files in 運用の型/ (the Playbook) as 型NN (型12; appendices 型90 to 型94). "
    "If one file cannot be determined, candidates are returned; specify again with one of those names."
)


def instructions(ja: str) -> str:
    return INSTRUCTIONS_EN if is_en() else ja


def tool_text(name: str, title: Optional[str], description: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """道具の題名と説明。en のときは英語版（無ければ元のまま）。"""
    if not is_en() or name not in TOOLS_EN:
        return title, description
    en_title, en_desc = TOOLS_EN[name]
    return en_title, en_desc


_TOOLS_RAW = r'''
### check_connection | Check the connection
Call this first after installing or when nothing connects. Checks, in order, the credentials file -> the Google Ads API -> each
account in the allowlist, and returns the step that failed and how to fix it.

The credentials file is never opened (only whether it exists, its permissions and its location). IDs and names of accounts that
are not in the allowlist are not returned (only how many are directly readable). The operator chooses which accounts to read by
running `uv run ochinana-ads-connect check` in their own terminal.
The Meta Ads steps (key file -> allowlist -> each ad account) are also returned under "Meta Ads". If they are not set up, it
returns what is needed.
### meta_list_accounts | Meta Ads accounts
Returns ID, name, currency, time zone and status of the Meta ad accounts in the Meta allowlist (environment variable
ADS_ALLOWED_META_ACCOUNT_IDS).

Read-only (GET only). The key is the operator's system user token, read from the file that the environment variable
META_ADS_TOKEN_FILE points to. Check the account_id to pass to other meta_* tools here (with or without act_).
### meta_get_performance | Meta Ads performance for a period
Returns Meta Ads performance as period totals by campaign / ad set / ad (level = campaign / adset / ad).

Columns: impressions, reach, clicks (all), link clicks, CTR (link), CPC (link), CPM, amount spent, results, result type, cost per
result. top_n rows, by amount spent. When there are many rows, all of them go to a CSV in out/. Amounts are in the ad account's
currency (a note is added when it is not JPY).
"Results" count different things depending on objective and settings, so rows with different result types are not added up.
Notes (attribution window, attribution date, numbers that may still change) are also returned.
start / end: YYYY-MM-DD (dates in the ad account's time zone).
### meta_get_daily | Meta Ads daily performance
Reads Meta Ads performance by day (time_increment=1). Returns daily totals (reach is not summed, so it is not shown); all rows
(day x campaign / ad set / ad) go to a CSV in out/. Columns and notes are the same as meta_get_performance.
Numbers for the last 28 days may still change. start / end: YYYY-MM-DD.
### list_accounts | Accounts you can use
Returns ID, name, currency and time zone of the Google Ads accounts that may be read, plus default country and language.

Check the customer_id to pass to other tools here. The default country and language come from the most common setting in the
campaigns' targeting, returned with the evidence.
### get_performance | Read performance
Returns performance for a period (impressions, clicks, cost, conversions) at the chosen level.

customer_id: the 10-digit account ID.
start / end: YYYY-MM-DD (dates in the account's time zone, both inclusive).
level: campaign / ad_group / keyword.
top_n: rows to show (default 20, max 100). Totals are computed over all rows.
Cost is returned in JPY. The Google Ads API micros (1/1,000,000 JPY) are never exposed.
CTR and unit costs are returned already calculated. Rows with no activity in the period are omitted.
### get_search_terms | Read search terms
Returns the terms people actually searched, with impressions, clicks and cost (JPY).

Returns the top top_n (default 20) and totals over all rows. All rows are saved to a CSV and only its path is returned.
sort_by: 費用 (cost) / クリック (clicks) / 表示 (impressions) — pass the Japanese value.
Terms with little search volume are hidden by Google. P-MAX terms are not included.
These are searched terms; registered keywords and negative keywords are read with get_keywords.
### get_keywords | Read keywords and negative keywords
Returns registered keywords with match type and status. No performance numbers (use get_performance).

Bidding keywords ("Keywords", negative: false) and negative keywords ("Negative keywords", negative: true) are returned in
separate sections. Negative keywords are collected from three places: ad groups, campaigns and shared negative lists. Each
section has up to top_n rows (default 20). All rows are saved to a CSV.
### get_principles | Read the operating principles
Returns the full text of the principles set by the operator (order of work and prohibitions). The text is in Japanese.

This document ranks above platform recommendations and collected insights. Read it before putting together proposals about
bids, budgets, ad copy, negatives and so on.
### get_ads_and_assets | Read ads and assets
Returns, per ad group, the ads (number of headlines and descriptions and their text), ad strength, review status, and the count
and status of assets.

Assets (sitelinks, callouts, structured snippets, images and others) are counted per level they are attached to (account,
campaign, ad group). The four main types are always shown, even with 0.
only_enabled: true returns only enabled campaigns, ad groups and ads (default).
include_text: false returns only counts.
### get_generated_text | Read text Google generated automatically
Returns headlines and descriptions that Google generated automatically and their landing URLs, with performance for the period.

Returns four things: auto-generated text; headline and landing URL combinations produced by AI Max; landing URLs and how they
were chosen (specified by the advertiser / selected automatically by Google); and expanded landing pages (the URL clicks
actually went to, and whether it has a ? query) with the text shown with them. Missing items return "Not yet available";
items that could not be read come with a reason.
Auto-generated text is text whose source (either on the link or on the asset itself) is "automatically created" (both sources
are returned). Combined headlines carry "who made the combined headline" (joined from submitted text / includes text Google
added, etc.).
start / end: YYYY-MM-DD. Amounts in JPY.
### report_numbers_meta | Build a report number bundle from Meta Ads
Builds the same number bundle as report_numbers and report_numbers_csv from Meta Ads Insights (daily, read-only).

Counting: clicks are link clicks (not clicks (all)); conversions are Meta "results".
Results count different things per objective and settings, so if there are two or more result types no bundle is built and the
list of types is returned. Choose one with result_kind (e.g. actions:offsite_conversion.fb_pixel_purchase) to build it from
targets of that type only (targets of other types are removed with their cost; the removed targets and cost appear under
"Results used as conversions"). You can also narrow to one campaign with campaign_id.
Conversion value is not included (no ROAS). JPY accounts only.
account_id: an ID from meta_list_accounts. start / end: YYYY-MM-DD (ad account time zone; end date up to yesterday).
compare: previous / week / yoy, or compare_start / compare_end. level: campaign / adset.
lag_days: recent days treated as provisional (default 7; Insights numbers move for 28 days after attribution).
After writing the text, check it with report_number_check(text, bundle ID). Use the bundle's "Table" as is.
### meta_get_anomalies | Find Meta Ads items off their usual level
Compares Meta Ads numbers on the checked date (default yesterday) with the level of the previous lookback_days days (default 28)
and returns anomalies as findings. Same calculation as get_anomalies (Poisson distribution and a two-proportion test).

Checks: delivery stopped (0 impressions), drops in impressions and link clicks, drop in link CTR, consecutive days with 0 results
and sudden doubling.
Results use mixed attribution dates and recent days come out low, so results are checked conv_lag_days days before the checked
date (default 2, at least 2).
Spend against budget is not checked because budgets cannot be read from Insights. Results are not judged for targets that mix
result types.
Paused campaigns and campaigns past their end date are excluded (effective_status is read with GET).
Each finding has severity (high / medium / low), evidence numbers and "what to check" from the Meta knowledge base (36 §3-1); all
are "AI suggestion (not approved)".
level: campaign / account.
### meta_measure_effect | Compare Meta Ads before and after a change
Lines up Meta Ads performance before and after a change date (impressions, link clicks, cost, results, link CTR, CPC (link), cost
per result) and returns whether the difference exceeds the range expected by chance. Same calculation as measure_effect.
Causation is not judged (only "before/after difference").

change_date: the date of the change (YYYY-MM-DD); that day is excluded. days_before / days_after: default 14 (multiples of 7 keep
weekdays balanced).
level: campaign / adset / account. Narrow to one campaign with campaign_id. Totals that mix result types are not judged on
results.
lag_days: recent days excluded from the results comparison (default 7; "the last 7 days are provisional", 35 J08).
skip_days: days to skip right after the change (skip the learning phase after major edits).
Meta change history cannot be read with this tool. Check other changes in Activity history in Ads Manager.
### meta_run_checks | Run Meta Ads checks
Runs 5 small checks (MC01 to MC05) on Meta Ads and returns a list of findings. Judged only from Insights GET (period totals for
ad sets and ads).

MC01 spend but 0 results (3x the cost per result of the same optimization; 3x target_cpa_yen if given), MC02 ad sets under 50
per week (official figure), MC03 ads with low link CTR (under half of other ads with the same objective), MC04 ad sets with high
frequency (3 or more within a period of up to 14 days), MC05 campaigns mixing result types. Thresholds are listed in "Checks
list" with their source; ones that are not official figures say so.
Each finding has severity (high / medium / low), audit severity (35 §2-6), evidence numbers, a suggested fix and the
knowledge-base source (file, section, rules id); all are "AI suggestion (not approved)". Status, budget and attribution
settings in the Delivery column are not read, so the suggestions say what to check in Ads Manager.
start / end: YYYY-MM-DD (end up to yesterday; the 50-per-week check needs 7+ days, the frequency check a period of up to 14 days).
### chatgpt_list_accounts | ChatGPT Ads accounts
Returns ID, name, currency, time zone, status and review of the ad accounts in the ChatGPT ads allowlist (environment variable
ADS_ALLOWED_CHATGPT_ACCOUNT_IDS).

Read-only (only GET /v1/ad_account). The key is the Advertiser API key the operator created in Ads Manager, read from the file
that the environment variable ADS_CHATGPT_KEY_FILE points to. One key works for one ad account, so other accounts appear under
"Why not readable".
Check the account_id (adacct_...) to pass to other chatgpt_* tools here.
### chatgpt_get_performance | ChatGPT Ads performance for a period
Returns ChatGPT ads performance as period totals by campaign / ad group / ad (level = campaign / ad_group / ad).

Columns: impressions, clicks, CTR (%), CPC, CPM, cost, results, cost per result, post-click CVR (%), revenue (purchase), ROAS
(purchase). top_n rows by cost; all rows go to a CSV in out/ when there are many. Amounts are in the ad account's currency units
as is (a note is added when not JPY).
Results default to 30-day click + 1-day view (the official default, same as the UI). To line up with Google use
view_through_days=0. The window and basis are always sent explicitly. Impressions, clicks and cost do not depend on the window.
start / end: YYYY-MM-DD (dates in the ad account's time zone, both inclusive, up to 365 days).
### chatgpt_get_daily | ChatGPT Ads daily performance
Reads ChatGPT ads performance by day (time_granularity=daily). Returns daily totals; all rows (day x campaign / ad group / ad)
go to a CSV in out/. Columns and notes are the same as chatgpt_get_performance.
Cost is finalized with a delay and results need at least 1 day. Today's results are provisional. start / end: YYYY-MM-DD.
### lineyahoo_list_accounts | LINE Yahoo Ads accounts
Returns ID, media, name and status of the ad accounts in the LINE Yahoo Ads allowlist (environment variable
ADS_ALLOWED_LINEYAHOO_ACCOUNT_IDS). LINE Yahoo Ads is an ad platform for Japan.

Read-only. The LINE Yahoo Ads API uses POST even for reads, so it only POSTs to fixed read-operation URLs.
IDs are "search:<number>" (search ads) or "display:<number>" (display ads). Check the account_id for other lineyahoo_* tools here.
### lineyahoo_get_performance | LINE Yahoo Ads performance for a period
Returns LINE Yahoo Ads performance as period totals by campaign / ad group / ad (level = campaign / adgroup / ad).

Columns: impressions, clicks, CTR, CPC, cost, conversions, CVR, CPA, conversions (all), conversion value (display also has
conversions (via click)). top_n rows by cost; all rows go to a CSV in out/ when there are many. Amounts in JPY.
Conversions include the platform's estimates. Notes (estimates, attribution date, numbers that may still change) are returned.
account_id: an ID from lineyahoo_list_accounts (search:... or display:...). start / end: YYYY-MM-DD (Japan time).
### lineyahoo_get_daily | LINE Yahoo Ads daily performance
Reads LINE Yahoo Ads performance by day (the DAY field). Returns daily totals; all rows (day x campaign / ad group / ad) go to a
CSV in out/. Columns and notes are the same as lineyahoo_get_performance. Today's numbers are provisional. start / end: YYYY-MM-DD.
### microsoft_list_accounts | Microsoft Ads accounts
Returns ID, name, account number and status of the accounts in the Microsoft Ads allowlist (environment variable
ADS_ALLOWED_MICROSOFT_ACCOUNT_IDS).

Read-only. The Bing Ads API REST uses POST even for reads, so it only POSTs to fixed read-operation URLs.
The ID is the numeric account ID (aid=... in the UI URL), not the alphanumeric "account number".
### microsoft_get_performance | Microsoft Ads performance for a period
Returns Microsoft Ads performance as period totals by campaign / ad group / ad (level = campaign / adgroup / ad).

Columns: impressions, clicks, CTR, CPC, cost, conversions (ConversionsQualified), CVR, CPA, conversions (all), revenue, revenue
(all), currency. top_n rows by cost; all rows go to a CSV in out/ when there are many. Amounts in the account's currency (a note
is added when not JPY).
It requests a report -> waits for it to finish (up to 2 minutes) -> downloads it, so it takes a little time.
start / end: YYYY-MM-DD (given in Japan time).
### microsoft_get_daily | Microsoft Ads daily performance
Reads Microsoft Ads performance by day (Aggregation=Daily). Returns daily totals; all rows go to a CSV in out/.
Columns and notes are the same as microsoft_get_performance. The most recent days are still processing and may change.
start / end: YYYY-MM-DD.
### tiktok_list_accounts | TikTok Ads accounts
Returns ID, name, currency, time zone and status of the ad accounts in the TikTok Ads allowlist (environment variable
ADS_ALLOWED_TIKTOK_ADVERTISER_IDS).

Read-only (only GET /advertiser/info/; fields such as email, phone and address are not requested). The token is the long-term
access token the operator received after authorizing as the advertiser, read from the file that ADS_TIKTOK_TOKEN_FILE points to
and sent in the Access-Token header.
Accounts not covered by the token's authorization appear under "Why not readable". Check the advertiser_id (number) for other
tiktok_* tools here.
### tiktok_get_performance | TikTok Ads performance for a period
Returns TikTok Ads performance as period totals by ad account / campaign / ad group / ad (level = advertiser / campaign / adgroup
/ ad) (synchronous report GET /report/integrated/get/, report_type=BASIC).

Columns: impressions, clicks, cost, conversions, CTR (%), CPC, CPM, CVR (%), CPA, reach. CTR and the like are calculated by this
tool from the counts.
top_n rows by cost; all rows go to a CSV in out/ when there are many. Amounts in the ad account's currency (a note is added when
not JPY).
Conversions are counts of the optimization event chosen in each ad group, so different kinds may be mixed. Reach is not summed.
start / end: YYYY-MM-DD (dates in the ad account's time zone, both inclusive, up to 365 days).
### tiktok_get_daily | TikTok Ads daily performance
Reads TikTok Ads performance by day (stat_time_day in dimensions). Returns daily totals; all rows (day x level) go to a CSV in
out/. Columns and notes are the same as tiktok_get_performance.
The period can be up to 30 days (API rule). Cost, impressions and clicks are usually about 30 minutes behind, people metrics
about 16 hours. start / end: YYYY-MM-DD.
### x_list_accounts | X Ads accounts
Reads the X (formerly Twitter) ad accounts in the allowlist (read-only).

Returns name, time zone, approval status, currency (of the funding instrument) and the token user's role.
Check the account_id (alphanumeric string) for other x_* tools here.
If the token has a role that can write (Account administrator, etc.), a warning recommends a read-only role (Campaign analyst).
The key is OAuth 2.0 (scopes ads.read and offline.access only; recommended) or OAuth 1.0a (stops working on 2027-01-31).
The OAuth 2.0 access token (2 hours) is refreshed with the refresh token.
### x_get_performance | X Ads performance for a period
X Ads performance for a period (read-only; synchronous stats GET stats/accounts/:account_id).

start and end are YYYY-MM-DD (both inclusive, dates in the ad account's time zone). Up to 31 days (called in 7-day chunks).
level: campaign / line_item (ad group) / promoted_tweet (ad).
placements: ALL_ON_TWITTER (default) / all (adds SPOTLIGHT and TREND, to match the UI; 3x the calls).
Columns: impressions, engagements, clicks (all), link clicks, CTR, link CTR, CPC, link CPC, CPM, cost, conversions (the official
Total Conversions formula), CVR (per link click), CVR per impression, CPA, purchases.
Amounts are in the ad account's currency (not necessarily JPY). Rows beyond top_n go to a CSV in out/.
Under the X Ads API Agreement (section 8.4), do not keep the CSV files in out/ more than 90 days after retrieval.
### x_get_daily | X Ads daily performance
X Ads daily performance (read-only). Returns daily totals; all rows (day x level) go to a CSV in out/.

Arguments and columns are the same as x_get_performance. Days start at 00:00 in the ad account's time zone.
Under the X Ads API Agreement (section 8.4), do not keep the CSV files in out/ more than 90 days after retrieval.
### ga4_list_properties | GA4 properties
Returns ID, name, time zone, currency and type of the GA4 properties in the GA4 allowlist (environment variable
ADS_ALLOWED_GA4_PROPERTY_IDS). If nothing connects or it was just installed, call check_connection.
### ga4_landing_pages | GA4 landing page performance
Returns GA4 landing page performance as period totals by landing page x source / medium (page only when by_source=False).

Columns: sessions, engaged sessions, engagement rate, bounce rate, key events, key events per session, revenue, users, new
users, average session duration. Rates are calculated from counts. Totals are GA4's totals (TOTAL).
top_n rows by sessions; all rows go to a CSV in out/ when there are many.
with_query=True gives pages with query strings. page_contains and source_contains filter by "contains" (case-insensitive).
Thresholding, (other) rows and sampling are reported under "Warnings". The last 2 to 3 days may still change (notes).
start / end: YYYY-MM-DD (dates in the property's time zone).
### gsc_list_sites | Search Console sites
Returns the sites in the Search Console allowlist (environment variable ADS_ALLOWED_GSC_SITES) and this key's permission.
Sites not in the allowlist are not returned.
### gsc_search_analytics | Search Console search traffic
Returns organic search clicks, impressions, CTR and position as period totals per dimensions (query / page / date / device /
country / searchAppearance; combinable).

site: sc-domain:example.com or https://example.com/. top_n rows by clicks; all rows go to a CSV in out/.
Shows "Grand total" (including anonymized queries) next to "Row total" (only rows returned). Position is not summed.
search_type: web (default) / image / video / news / discover / googleNews.
data_state: final (final data only, default) or all (includes fresh data; partial days are flagged under "Warnings").
Data is usually 2 to 3 days behind. start / end: YYYY-MM-DD (Pacific Time dates).
### next_actions | Decide what to do now
From checks (run_checks), anomalies (get_anomalies) and the decision log (list_decisions), returns what to do now (up to 3) and
what not to do now (with reasons). Read-only; makes no changes.

Order: anomalies (high, medium) -> check findings in the order of the Playbook stages (measurement -> definition of results
-> narrowing -> assets -> structure -> bids and budget -> expansion).
Campaigns under test, items within 14 days of a previous decision, and bid/budget items with upstream findings go to "Not now".
Everything returned is a "Tool suggestion (not approved)". Record decisions with log_decision. start / end: YYYY-MM-DD.
### morning_routine | Morning routine
Morning routine (read-only). For each account in the allowlist, runs anomalies -> checks -> what to do now, and saves a record
in out/morning/.

end: the date to check (default yesterday). days: days in the check period (default 28). Makes no changes.
Designed to be called every morning from a Claude Code scheduled task (the operator sets up the schedule).
### propose_change | Create a change draft
Creates one "draft" of a change to the ad account in a local file. It does not call the API and the account does not change.

kind: negative_keywords (add negative keywords) / pause_keywords (pause keywords) / pause_ads (pause ads) / budget (change a
daily budget; always needs the approval step). params depend on kind (e.g. {"campaign_id": "123", "keywords": ["free"],
"match_type": "EXACT"}).
No drafts are made for bids, bid strategies, publishing or resuming. Campaigns under test are refused.
The operator runs it in their own terminal with `ochinana-ads-change review` -> `apply` (typing a confirmation word). The AI can
neither approve nor run it (principle 2).
### list_change_drafts | List change drafts
Returns the drafts created, their status (draft / executed) and the number of execution records. Read-only.
### run_checks | Run checks
Runs 10 checks (C01 to C10) on enabled campaigns and returns a list of findings. The account is only read.

Each finding has severity (high / medium / low), evidence numbers and a suggested fix. Suggested fixes are machine-generated and
all are "AI suggestion (not approved)". Suggestions touching bids or budgets are placed last.
Checks that cannot be decided for lack of data return "Cannot judge" with a reason.
start / end: the period for performance and search terms (YYYY-MM-DD).
include_lp: true also measures mobile page speed of the ads' final URLs (tens of seconds each, up to 3).
### audit_landing_page | Audit a landing page
Returns the mobile page speed of one landing page and whether its basic elements and tags are present.

Page speed is measured with PageSpeed Insights (Google's public measurement, no key); only the overall score, first contentful
paint, largest contentful paint and the top render-blocking resources are returned. Only the URL is sent out.
The page is fetched once to check title, meta description, h1, canonical, and whether the Google tag is present.
Raw results are saved and only the path is returned. Pass the URL of a public page. Takes tens of seconds.
### data_needed | Calculate the data needed
Calculates the volume and days needed to detect a difference in rate between two variants, and how to handle the test.

baseline_rate: current rate (0 to 1; 0.02 for 2%). target_rate: rate you want to detect (same form).
daily_volume: daily volume (the denominator of the rate; both variants combined).
Three outcomes: collected within 14 days = test / within 60 days = look at an upstream metric or interim results / longer = do
not test. Formulas and assumptions are returned too. Use this tool's numbers; do not do mental math.
### compare_variants | Compare two variants
Returns each variant's rate, the probability that B beats A, and a guide to whether it is OK to stop.

success is the number of successes and total the number of trials (impressions, clicks, visits, etc.).
If a variant has 5 or fewer successes or failures, it says the probability is unreliable and must not be used to stop.
### log_decision | Record a decision
Appends one decision to a local file (log/decisions.jsonl). Nothing is written to the ad account.

decision: what was decided. reason: why. target: the target (campaign name etc., optional).
decided_by: one of 「AI の提案」 (AI suggestion), 「運用者の承認」 (operator approved), 「運用者の却下」 (operator rejected) — pass
the Japanese value. Use the operator values only when the operator actually said so in this conversation.
check_ids: check IDs used as evidence (e.g. ["C06"]). card_ids: insight card IDs used as evidence.
### list_decisions | Read the decision log
Returns recorded decisions, newest first. Empty customer_id returns all accounts. limit defaults to 20 (max 100).
### forecast_volume | Forecast volume
Returns monthly impressions, clicks and cost estimates per keyword with a range (low, mid, high). The ad account is only read.

Formula: monthly searches x impression share x CTR x CPC. Monthly searches come from Keyword Planner (read-only; no keyword
plans are created); share, rate and CPC come from your own performance.
Keywords with little data use account-wide values, and this is stated. Region and language use the account defaults.
keywords: list of keywords (up to 50). daily_budget_yen: daily budget (JPY); if given, cost is capped there.
monthly_searches: when Keyword Planner is not available, pass monthly searches seen in the UI as {keyword: number}.
history_start / history_end: the period for share, rate and CPC (default: the 180 days up to yesterday).
record: true saves the forecast to the local log/forecasts.jsonl (compare it with actuals later in forecast_vs_actual).
### forecast_vs_actual | Compare forecast and actuals
Lines up a recorded forecast with actuals for a period and returns the difference.

With start / end (YYYY-MM-DD), the monthly forecast is converted to that number of days and compared with actuals, and it
returns whether actuals fell within the range.
Without forecast_id the newest forecast is used. Without start / end, the list of forecast records is returned.
### get_new_intel | Read newly added insights
Returns insight cards added since a date, and the count and list of cards with undecided handling (title, tier, date, deadline).

since: YYYY-MM-DD (default 7 days ago). Only reads the local insight cards; cards are not changed.
Card summaries are AI drafts. Tier B is a hypothesis. The operator decides the handling. Card text is in Japanese.
### search_cards | Search insight cards
Searches insight cards by words, handling and tier, and returns their key points (what changed, tier, confidence, handling,
deadline, source URL).

query: words separated by spaces (all must be included). Empty returns everything.
status: 未決 (undecided) / 無視 (ignore) / 見張る (watch) / 確かめる (verify) / 基準に反映する (apply to standards) — pass the
Japanese value. tier: A / A' / B / C.
### match_card_to_account | Match an insight card to the account
Lines up one insight card's "related settings" with the account's current state and returns whether it applies. The account is
only read.

Looks at what the tool can read: campaign types, bid strategies, whether AI Max is on, language targeting, conversions in the
last 30 days, and the API version this tool uses. Verdict: applies / does not apply / cannot decide.
Terms that cannot be checked by machine are not judged and are listed as is. If the card is an AI draft not yet reviewed by a
person, or its confidence is a hypothesis, that goes into "Must tell the user".
### get_change_history | Read change history
Returns when, through which route and what was changed (change history), newest first. The account is only read.

Each item: date and time, type (campaign, budget, ad group criterion, etc.), operation (create, update, remove), route (UI,
automated rules, scripts, auto-applied recommendations, API, etc.), campaign name, and changed fields before and after (amounts in
JPY). The email address of the person who made the change is not read.
start / end: YYYY-MM-DD. By API rule only the last 30 days can be read (default: last 30 days).
Look at Change history in the Google Ads UI for older changes. Changes made in Google Ads Editor are not returned by the API.
All rows are saved to a CSV and only its path is returned.
### measure_effect | Compare before and after a change
Lines up performance before and after a change date (impressions, clicks, cost, conversions, CTR, CPC, conversion rate, cost per
conversion) and returns whether the difference exceeds the range expected by chance. Causation is not judged (only "before/after
difference").

change_date: the date of the change (YYYY-MM-DD); that day is excluded.
days_before / days_after: days before and after (default 14; multiples of 7 keep the weekday mix the same).
level: campaign (each campaign and total) / ad_group / account (total only). Narrow to one campaign with campaign_id.
lag_days: recent days excluded from conversion comparisons as conversion lag (default 7; provisional value from knowledge base
90 §5-3).
skip_days: days to skip right after the change (skip the learning period after bid or budget changes).
Metrics with too little volume return "Cannot judge", which does not mean there is no difference.
### get_anomalies | Find items off their usual level
Compares numbers on the checked date (default yesterday) with the level of the previous lookback_days days (default 28) and
returns anomalies as findings. Input for the morning check.

Checks: delivery stopped (D1), drops in impressions and clicks, drop in CTR, overspend (over 1.6x the daily budget for 2 days in a
row, D2) and underspend (D3), consecutive days with 0 conversions and 3x or more (D4). The chance range uses the Poisson
distribution and a two-proportion test.
Each finding has severity (high / medium / low), evidence numbers and "what to check" from knowledge base 36; all are "AI
suggestion (not approved)".
Items whose usual level is too small to decide return "Cannot judge". level: campaign / account.
### report_numbers | Build the report number bundle
Always call this before writing a report. It calculates the numbers for the period and the comparison period with fixed
definitions and puts them in a "bundle" (do not let the AI calculate).

Returns: totals (current, previous, difference, change rate; rate differences in pt), factor decomposition (cost = impressions x
CTR x CPC, conversions = impressions x CTR x conversion rate, cost per conversion = CPC / conversion rate, ROAS = value per
conversion x conversion rate / CPC, split by log differences with each factor's contribution share), breakdown (per campaign or
ad group, with contribution to change), vs target and plan, conversion lag caveats (the last lag_days days are not final), daily
(with 7-day averages), a ready-to-paste Markdown table, and the bundle ID.
start / end: YYYY-MM-DD (end up to yesterday). compare: previous (the same number of days just before) / week (7 days earlier) /
yoy (same period last year). compare_start / compare_end compare with those dates.
target_cpa_yen / target_roas (%): targets. plan_cost_yen / plan_conversions: plan (values for the whole plan_start to plan_end;
if omitted, treated as values for the current period). Progress is prorated by days elapsed.
After writing the text, check with report_number_check(text, bundle ID) that every number is in this bundle. Use the "Table" as
is.
### report_numbers_csv | Build the report number bundle from a CSV
Builds the same number bundle as report_numbers from a CSV exported from an ad platform's UI (a local file). Does not call any API.

Google Ads, Meta, LINE Yahoo, ChatGPT ads, etc. Daily rows are required (CSVs without a date column are refused).
Encodings (UTF-8, Shift_JIS, UTF-16), title rows, total rows, "¥", "," and "--" are handled by the tool. Column names are looked
up in Japanese or English.
csv_path: .csv or .tsv. start / end: YYYY-MM-DD. compare: previous / week / yoy, or compare_start / compare_end.
The current and comparison periods are split by date within the same CSV (if there are no rows for the comparison period, it
says so under "Warnings").
media: e.g. "Google 広告", "Meta", "LINEヤフー", "ChatGPT 広告". If omitted, it is guessed from the column names.
columns: mapping when column names are not found (e.g. {"cost": "Spend", "date": "Day"}). Fields: date, campaign, campaign_id,
media, impressions, clicks, cost, conversions, value, currency. Set a value to "" to not use a column for that field.
"How the CSV was read" in the bundle shows which column was read as what. Check it before writing.
After writing the text, check it with report_number_check(text, bundle ID).
### report_number_check | Check the text's numbers against the bundle
Checks by machine whether the numbers in a finished report text (Markdown allowed) are in the report_numbers bundle.

Results: match / not in bundle (suspected copy error, mental math or outside number) / possibly wrong metric (the number is in
the bundle but not under the metric written just before it) / sign differs. Numbers are compared rounded to the digits written
("about 12 thousand JPY" is rounded to thousands).
Dates, times, heading and list numbers, IDs and counts like "3 items" are ignored.
allow: numbers outside the bundle with a clear source (e.g. targets in the decision log). Fix until "To fix" is 0 before
sending.
### report_weekly_self | Inputs and outline for the weekly report (for yourself)
Call this when writing the weekly operations report for yourself. Compares the 7 days up to yesterday (or end) with the 7 days
before.

Collects (all read-only): the number bundle (report_numbers), anomalies (get_anomalies), changes during the period
(get_change_history), check findings (run_checks; landing pages are not measured), and the decision log (last 28 days, with the
difference 7 days before/after each decision and when to evaluate).
Returns: the template (section order, contents, length, rules), an outline (tables and machine-writable lines are filled in;
text parts are marked 【書く: …】 = "write: ..."), next action candidates (in the order of action stages; bids and budget last as
"if still not enough"), and the bundle ID.
Numbers from anomalies, changes and decisions are added to the bundle too, so after writing check everything with
report_number_check(text, bundle ID).
target_cpa_yen / target_roas / plan_*: same as report_numbers (also compared with targets and plan).
### report_to_html | Turn a report into a local HTML page
Turns a finished report (Markdown) into an easy-to-read HTML page saved locally (not published).

md_path: the report's .md (writes a .html with the same name next to it). Or pass Markdown in text (written to out/).
bundle_id: if omitted, the bundle ID in the text is used. Charts (main number cards, daily cost and conversions, campaign cost,
action stages) are drawn from the bundle.
Runs report_number_check first and returns its result too (the page is made even if numbers do not match, so fix and rebuild).
### report_sheet_plan | Build the contents to write a report to a spreadsheet
Builds values, formulas, formats and charts for writing the report to Google Sheets from the bundle (ads-mcp does not write to
the sheet itself).

Claude writes it with a Google Sheets tool, into a sheet in the operator's Drive.
Tab order (from broad to narrow): summary (8 number cards with week-over-week colors, daily cost [bars] and conversions [line],
this week's summary, next actions) -> weekly trend (last weeks weeks, week-over-week rows per metric, this week's column in a red
frame) -> daily (all metrics, colors for weekends and provisional days, bar charts of CV, CVR, CPA) -> by campaign / ad group /
ad / keyword / search term (one row per target with this week | last week | change columns side by side, sortable and filterable
headers, top 30 by this week's cost) -> decision log -> settings (period input) -> daily data -> daily data_detail -> data
sources. Tab names are in Japanese.
With levels=True, daily data per level and daily campaign data for the weekly trend are read from Google Ads (read-only; rows
read once are kept in the bundle file and reused; refresh=True reads again). Only the source data is entered as values;
everything else is formulas such as SUMIFS.
To rebuild, pass replace_sheet_ids (sheetIds of tabs to delete, comma-separated) and replace_named_range_ids (ids of named
ranges to delete). tab is not used (kept for compatibility with the previous version).
Use it in the order of "How to write" (requests to send first -> values to write -> requests to send later -> get_values ->
report_sheet_check).
### report_sheet_check | Check spreadsheet totals against the bundle
After writing the sheet, checks the tables read with get_values (summary cards and source numbers, weekly trend, daily, level
tabs) cell by cell against the bundle and the saved rows. Tables are recognized by their header row, so read the range to check
starting from the header row.
### kb_overview | Knowledge base overview
Returns a list of what is in the knowledge base. Call once at the start of a conversation.

media: google (default) / meta / lineyahoo / chatgpt. Add it to look up another platform's knowledge base.

"Read first" at the top lists 90 (core understanding, if present) and 運用の型/00 (the overall map).
For each file: ref (the name to pass to kb_read), type, title, summary line, characters, checked date.
Types: 核となる理解 (core understanding) / 運用の型（体系） (the Playbook) / ルール統合表 (integrated rule table) /
知識メモ (Notes) / 運用の型 (Playbook notes 28, 35 to 37) / ロジックツリー (logic trees) / Tips / 裏取りの記録
(verification records) / 理解度テスト (quiz).
Filter by type with kind (pass the Japanese name). The folder is re-read on every call, so added notes show up immediately.
In English mode, a file with an English version (媒体仕様メモ_en/) is read in English; otherwise it is returned in Japanese and
marked "Japanese, not translated yet".
### kb_search | Search the knowledge base by words
Searches the whole knowledge base by words and returns the hits (file, section, line, checked date, mark, evidence type).

media: google (default) / meta / lineyahoo / chatgpt. Add it to look up another platform's knowledge base.

query: words separated by spaces; finds entries containing all of them (substring match, ignoring full/half width, case and
spaces). Most notes are in Japanese, so Japanese terms find more.
Order: heading matches first, then core understanding -> the Playbook -> integrated rule table (spec rules) -> Notes ->
logic trees -> Tips -> verification records -> quiz. Each table row is returned as one hit.
kind: filter by the types above (体系 and 型 mean the Playbook).
file: top-level notes by number (e.g. 15, 12), 運用の型/ by 型NN (e.g. 型08), tips and trees by T1, L2, or part of the name.
When numbers overlap (94, etc.) it searches all matches and says so in the notes.
max_results: hits to return (default 10, max 50). max_chars: maximum characters in the response (default 6,000).
### kb_read | Read a knowledge base section
Returns the body of a file and section (heading) as Markdown.

media: google (default) / meta / lineyahoo / chatgpt. Add it to look up another platform's knowledge base.

file: top-level notes by number (e.g. 00, 15, 90), files in 運用の型/ by 型NN (e.g. 型04, 型08; appendices 型91), tips and trees
by T1, L2. A folder path like 運用の型/12 or part of the name also works.
When the number alone does not identify one file (e.g. the four 94 files), no body is returned; candidates are returned instead.
section: heading number (e.g. 5-2, §6) or heading words. Empty returns the whole file.
toc_only: true returns only the table of contents (headings, lines, characters). Long sections are cut at max_chars; read the
rest with offset.
### kb_rules | Look up can / cannot rules
Returns rules for "can / cannot", "what is the limit" and "does this combination work", one row each.

media: google (default) / meta / lineyahoo / chatgpt. Add it to look up another platform's knowledge base.

Looks up the integrated table first (the knowledge base's rules.csv = 92_ルール表_統合.md, a reorganization of 14, 15 and the
detailed rule lists in each note).
query: words contained anywhere in the row (space-separated, AND). New ids (e.g. R-入札-029) or the original note references
(e.g. 14#66, 15:4-41) also work.
target: target (e.g. P-MAX, デマンド ジェネレーション, 検索) or words in the rule text.
field: filter by field (e.g. 入札 bidding, 予算 budget, 文字数と本数 characters and counts, オーディエンスとターゲティング
audiences and targeting, ポリシーと審査 policy and review).
mark: ✅ (confirmed in official sources) / △ (official sources conflict) / ❓ (not in official sources).
Returned rows have id, field, target, rule, value, can / cannot, conditions, exceptions, mark, evidence type, source URL, checked
date and original location.
Rows with △ always carry "Conflict details" (both statements and sources); rows with a dated spec change always carry
"Scheduled change".
When file is given (or there is no integrated table), it looks up the tables in each note as before (field cannot be used).
kind: if empty, adds a few hits from the Playbook's Decision rules (型08) and core understanding (90) for the query words.
Can be narrowed to ルール統合表 / 知識メモ (tables in each note) / 運用の型（体系） (型08 rules only) / 核となる理解 (90 only).
### kb_logic_tree | Look up the cause tree for a metric that moved
From a metric and direction, returns the logic tree's factor rows (factor, why, how to check, actions, side effects, evidence).

media: google (default) / meta / lineyahoo / chatgpt. Works when that platform has notes of this kind (a folder); otherwise it
says there are none. As of 2026-11-22, logic trees exist for Google and Meta.

metric: metric name or abbreviation (e.g. クリック単価, CPC, コンバージョン率, 獲得単価, ROAS). Aliases from the glossary work.
direction: 上 (up: rose, increased) / 下 (down: fell, decreased). For search term quality, 悪 (worse) / 良 (better). Empty for both.
id: row ID (e.g. CPC-上-07) to get one row. With metric empty, returns the list of available metrics.
The "Order to isolate first" section is returned too. Rows whose evidence includes rules of thumb or guesses are hypotheses.
### kb_glossary | Look up terms
Looks up terms in the glossary (33). Old names, abbreviations and English also work (e.g. 部分一致, ROAS, 目標アクション単価).

media: google (default) / meta / lineyahoo / chatgpt. Works when that platform has notes of this kind; otherwise it says there
are none. For platforms without a glossary, search with kb_search and media.

Returns the meaning, common mistakes and the notes with details. Also checks the table of renamed terms.
### kb_tips | Look up Tips
Looks up practitioners' Tips (tips/T1 and on) by words or scene. All returned rows are hypotheses.

media: google (default) / meta / lineyahoo / chatgpt. Works when that platform has notes of this kind; otherwise it says there
are none.

query: words contained anywhere in the row (space-separated, AND). scene: words in the 場面 (scene) column. file: filter by T1 etc.
Returns evidence type, whose claim, when, conditions and opposing views together.
### kb_check_claim | Check a claim against the knowledge base
Given a sentence (a claim you are about to make), lines up possibly related rules, statements, tree rows and Tips.

media: google (default) / meta / lineyahoo / chatgpt. Add it to look up another platform's knowledge base.

It does not judge. The caller compares the listed statements with the claim and decides whether it is right or unverified.
Rows containing the same numbers as the claim are marked.
When the claim is close to a "common wrong answer" in the quiz, the top entry "Close to a common wrong answer" gives the correct
answer and evidence.
### kb_kata | Look up the Playbook (rules, thresholds, formulas, states)
Looks up "what to do next" from the Playbook (運用の型/). It does not judge (it lines up questions and rules).

media: google (default) / meta / lineyahoo / chatgpt. Works when that platform has notes of this kind; otherwise it says there
are none. For platforms without a 運用の型/ folder, read kb_read(file='28', media=...) and the application note 36.

If kind is omitted it is decided from the number in query. With nothing passed, returns how to look up and the list of
categories. kind takes Japanese values:
- 規則 (rules, 型08): query is 規換-15 (number) / 規換 (category) / words (substring of condition or action; spaces mean AND).
  state='状4' filters by the "states used" column. Returns full rule rows (condition, action, reason, exceptions, evidence type,
  references, states used) and the referenced 閾NN thresholds and formula N.
- しきい値 (thresholds, 型91): query is 閾08 or words. Always returns evidence type and the corresponding rules.csv id (91 §7).
  〔推論〕 (inferred) values carry a caution.
- 式 (formulas, 型90): query is 式 4 or words.
- 状態 (states, 型06 and 型08): kind='状態'. Decision tree questions and branches; per state, "main categories to look up" and
  "what not to touch". With state, returns the questions that lead to that state and the actions.
- 裁定 (rulings, 型92) / 未確認 (unverified, 型93): kind='裁定' or '未確認'. 裁定 3, D2 or words.
### kb_quiz | Look up the quiz
Looks up the understanding quiz (quiz.jsonl).

media: google (default) / meta / lineyahoo / chatgpt. Add it to look up another platform's knowledge base.

mode='問い' (questions, default): filter by field (substring, e.g. 入札, 計測, LP), difficulty (基本 basic / 実務 practical / 難
hard), type (落とし穴 pitfall, 未確認 unverified, 計算 calculation, etc.), mark (✅△❓) and words (in the question); returns count
questions. Answers are not returned (only question, id, field, type, difficulty). shuffle randomizes.
Pass id (mode='答え', answers): correct answer, common wrong answer, why people get it wrong, evidence, mark, grading points.
Several ids comma-separated.
mode='誤答' (wrong answers): finds "common wrong answers" close to the claim in query and returns the correct answer and evidence.
### ad_text_check | Check ad text length and style
Counts ad text characters the way Google does (half-width 1, full-width 2) and checks them against the limits and counts for
each type. Also returns editorial policy signals.

ad_type (Japanese or short names): レスポンシブ検索広告 (rsa) / サイトリンク (sitelinks) / コールアウト (callouts) /
構造化スニペット (structured snippets) / P-MAX / デマンド ジェネレーション (dg) / レスポンシブ ディスプレイ広告 (rda) /
video: 動画リーチ (video reach, in-stream: long headline [required, 90], description, call to action [10], headline [attached to
CTA, 30], display URL) / ショート（動画リーチ） (Shorts) / インフィード動画広告 (in-feed video ads; pass headline and description one
line each) / マストヘッド (masthead) / デマンド ジェネレーション（動画広告） (dg動画, Demand Gen video) / 数えるだけ (count only).
fields: {field: list of text}, with Japanese field names. e.g. {"見出し" (headlines): [...], "説明文" (descriptions): [...],
"パス1": "...", "パス2": "..."}.
Sitelinks are {"リンク文" (link text): [...], "説明文1": [...], "説明文2": [...]} (one each, in the same order).
Signals: repeated symbols, repeated punctuation, decorative symbols, emoji, half-width katakana, unnatural spaces, duplicate text.
Limits on which official sources conflict are checked both ways. Returns the evidence notes and rows.
### url_builder | Build or parse URLs
Builds final URLs, UTM, final URL suffixes and ValueTrack, and flags problems. URLs are not opened.

utm: {"source": "google", "medium": "cpc", "campaign": "..."} (with or without utm_).
suffix: the suffix to add (do not start with ? or &). extra_params: dict of other parameters.
campaign_type: campaign type (e.g. デマンド ジェネレーション). If given, flags ValueTrack parameters that cannot be used.
Flags: duplicate parameters, unencoded Japanese, position of #, manually added gclid, short URLs, ValueTrack not in the knowledge
base list. With parse_url, splits that URL into parts and runs the same checks.
### unit_economics | Derive the CPA ceiling from unit economics
From gross profit, LTV, incremental rate and close rate, derives the break-even CPA, acceptable CPA, minimum target ROAS and
payback period.

All rates are 0 to 1 (0.4 for 40%). Pass gross_profit_yen, or sale_price_yen and gross_margin_rate.
purchases_per_customer: average purchases within the LTV period. ltv_months: months in that period (used for payback).
spend_share: share of gross profit allowed for acquisition (the advertiser decides; default 1 = break-even).
incremental_rate: share that would not have happened without ads (default 1; a placeholder without experiments).
close_rate: rate from the main conversion (inquiry, etc.) to a closed deal.
From cpc_yen and cpa_yen (or the acceptable cost), it also back-calculates the required conversion rate. Formulas: 37 §1-3.
Amounts are in JPY.
### cpa_roas_simulate | Simulate CPA and ROAS
Simulates how conversions, CPA, ROAS and profit change when you move the numbers (local calculation; the account is not read).

Forward: from monthly budget, CPC, conversion rate (0 to 1), revenue per conversion and gross margin: clicks, conversions, CPA,
revenue, ROAS, gross profit, profit after ad spend, break-even CPA and ROAS (uses unit_economics).
Reverse: with target_cpa_yen or target_roas (times), "required conversion rate" and "max CPC affordable"; with
target_conversions, the budget needed.
Sensitivity table: CPA and ROAS when CPC and conversion rate are scaled by multipliers (default 0.8 to 1.2).
Saturation (optional): max_monthly_clicks (cap on searches), saturation_spend_yen ("saturation start" of the diminishing-returns
form). With these, average CPA and marginal CPA are returned separately, with options at budget x1, x1.5, x2
(budget_multipliers).
Saturation values are what you pass; without data they are placeholders. Approach: knowledge base 非公開のメモ and §2-3.
industry (e.g. 不動産 real estate, アパレル apparel) and benchmark_media (google or facebook) fill in industry averages for any of
cpc_yen, cvr, ctr you did not pass (US medians from WordStream / LocaliQ, converted at usd_jpy JPY per dollar [default 150,
placeholder]; not Japanese averages).
With ctr, impressions and CPM are returned too. Amounts are in JPY.
### media_plan_simulate | Simulate budget allocation
Simulates conversions when the budget is spread over months x media (a media plan; local calculation).

search_layers: list of search layers (highest intent first). Each {id, name, vol [monthly searches], share [impression share],
ctr, cpc, cvr, brand [true for brand]} or {id, cap_yen [monthly cap], cpc, cvr}. channels: non-search media {id, name, cpc, cvr,
sat_yen [saturation start], cap_yen [monthly cap], seasonal}.
demand: search volume per month (turned into seasonal multipliers). month_weight: month weights (weight high-value months more).
Builds a path adding step_yen (default 50,000 JPY) at a time to wherever the next conversion is cheapest, and cuts it at the
total to produce options.
With current_total_yen: options A reallocate / B 1.5x conversions / C 2x (override with scenarios). targets: media spend needed
for a required number of conversions.
reach: {population, channels: {media: {cpm, on_target}}, budgets_yen} gives reach rate and frequency. save_chart saves the curve
chart (SVG) to out/.
Originally code written by a collaborator; adopted on 2026-11-18 by the operator's decision (knowledge base 非公開のメモ).
### fit_response_curve | Fit a curve to performance points
Fits three forms to points of monthly cost and results (clicks, impressions, conversions): linear, capped (c·x / (x + b)) and
saturating (c·(1 − e^(−x / S))), and chooses by R-squared (the capped form only when it is at least 0.02 higher than linear). With
fewer than 4 points it does not fit.
Pass costs and values by hand, or customer_id, start and end to read monthly performance from Google Ads (whole account,
read-only).
value_name defaults to クリック数 (clicks); pass a Japanese name such as 表示回数 (impressions) or コンバージョン (conversions).
The S of the saturating form can go straight into saturation_spend_yen of cpa_roas_simulate and sat_yen of media_plan_simulate.
save_chart saves the points and curve (SVG) to out/. Originally code written by a collaborator (knowledge base 非公開のメモ).
### budget_pace | Check budget pace
From the monthly budget, spend to date and remaining days, returns pace (%), the month-end projection and daily budget options.

remaining_days: days not yet included in spend (include today if today's spend is not in it).
If days_in_month is omitted, the number of days of month (YYYY-MM; default this month) is used.
With current_daily_budget_yen, also checks whether the 2x per day and 30.4x per month caps could exceed the monthly budget.
Amounts are in JPY.
### image_spec_check | Check image size against requirements
Returns which formats and slots an image's width, height, file size and format fit.

Targets: responsive display ads, Demand Gen, P-MAX, image assets (search), uploaded image ads. With path, measures a local image
file (PNG, JPEG, GIF and WebP are read even without Pillow).
Narrow formats with formats. For slots whose ratio matches, returns pass/fail of size, file size and format with evidence.
### significance | Calculate significance
Calculates the variation of rates and counts and also returns a plain one-line explanation. Use instead of mental math.

mode (pass the Japanese value):
- 率の幅 (rate interval): from success / total, the confidence interval of a conversion rate or CTR (Wilson)
- 2案の差 (difference of two variants): from a_success / a_total / b_success / b_total, whether there is a difference (z-test;
  Fisher when counts are small)
- 必要な件数 (required count): from baseline_rate / target_rate, the required count per variant
- 0件の上限 (upper bound when zero): the upper bound of the true rate after 0 in total (rule of three)
- 件数の振れ幅 (count variation range): from count (this time) and expected (usual average), the range expected by chance (Poisson)
confidence: confidence level (default 0.95). power: power (default 0.8).
### list_compare | Compare two lists
Returns items in both lists, in only one, and duplicates within each, for two lists (keywords, search terms, negative keywords,
etc.).

Normalizes variations (full/half width, spaces, case) before comparing (each can be switched off).
ignore_match_marks: true ignores the match type marks [ ] " -.
mode: 差分 (difference, default) / 除外の点検 (negative check): pass registered keywords in list_a and negative keywords in list_b
to see whether negatives block keywords ([term] exact, "term" phrase, anything else broad).
### feed_check | Check a product feed
Pass one product feed row ({attribute: value} dict) or a CSV / TSV path to get missing required attributes, length issues, and
price or availability format problems.

Only the rules written in knowledge base 21 are checked (rules not written there are not checked).
Attribute names are Merchant Center's English column names (id, title, price, etc.). Each finding comes with its evidence row.
### kb_video_guide | Look up video production guidelines (ABCD)
Looks up video ad production know-how from the knowledge base. Notes are re-read on every call.
Content (what to include): Google and YouTube's official ABCD 11 items, by objective, Shorts, bumpers, by format, the 4
auto-detected attributes, and safe areas (38). Production (how to make it): what to do and check questions for each phase:
planning, script and storyboard, shooting and assets, editing, sound, Google creation tools, upload and submission, testing and
improvement, checklist (40).

phase (Japanese values): 企画 (planning) / 台本・絵コンテ (script and storyboard) / 撮影・素材 (shooting and assets) / 編集
(editing) / 音 (sound) / Google の作成ツール (Google creation tools) / アップロードと入稿 (upload and submission) / 検証と改善
(testing and improvement) / 点検表 (checklist). If given, only that phase's rows; otherwise filters all of 38 and 40.

objective: 認知 (awareness) / 比較検討 (consideration) / 行動 (action) (all if omitted). format: ショート (Shorts) / バンパー
(bumper) / インフィード (in-feed) / スキップ可能 (skippable) / スキップ不可 (non-skippable) / デマンド ジェネレーション (Demand Gen) /
P-MAX / 動画リーチ (video reach) / 動画再生回数 (video views) / テレビ画面 (TV screens). length_sec: length (seconds) to filter
matching rows.
letter: A, B, C, D to filter principles. query: words (AND). Each row has "Check questions" and evidence rows (file, line number,
checked date).
include_numbers: also returns official figures (with who measured, when and how much). Treat figures as hypotheses.
### video_storyboard_check | Review a script or storyboard from the ABCD view
Given a script or storyboard, returns, for the ABCD 11 items and the 4 attributes Google Ads detects automatically, the signals
the machine could pick up from the script (found / not found), "Check questions" and evidence rows. It does not judge.

scenes: [{"開始": 0, "終了": 2, "画": "…", "文字": "…", "音声": "…", "音": "…", "行動": "…"}, …] (English keys
start/end/visual/text/audio/cta also work).
Or script: lines like 「0-2秒 画: … 文字: … 音声: … 行動: …」. brand_name: brand name (checks whether it appears in the first
5 seconds, etc.). The text signals are tuned for Japanese scripts.
With objective and format, adds questions for that objective and format. has_audio=false treats it as silent.
### video_spec_check | Check a video file's specs
Checks a video's duration, aspect ratio, resolution, file size, format and audio against each format's requirements (skippable /
non-skippable / bumper / in-feed / Shorts / Demand Gen / P-MAX / masthead) and the campaigns' recommended combinations (video
reach, video views). Evidence comes from knowledge base 39 rows, looked up every time.

path: a local video file (measured with ffprobe -> ffmpeg -> reading the MP4 / MOV boxes itself, in that order; nothing is sent
out).
Or pass duration_sec, width, height, size_mb, file_format as numbers. Narrow formats with formats.
Rules not in the knowledge base return "unverified". Limits on which official sources conflict are checked both ways.

### next_actions_all | Decide what to do now across all connected platforms
From every connected platform (Google Ads, Meta ads, GA4, Search Console), returns what to do now across all of them (at most 3).
Read-only; it does not change anything. Platforms without both a key file and an allowlist are not read and are reported as
"not connected (not read)".

Inputs: Google uses run_checks and get_anomalies; Meta uses meta_run_checks (the last 14 days) and meta_get_anomalies; GA4 uses
GA01 and GA02 on ad landing pages; Search Console uses SC01 and SC02 on the pages with the most traffic (last 7 days vs. the 7 days
before). Each platform is ranked the same way as next_actions, then everything is re-ordered: anomalies (high/medium) first, then
the Playbook's stage order. Thresholds are rules of thumb, not official numbers. Everything returned is "the tool's suggestion
(not approved)". start / end: YYYY-MM-DD.

### report_monthly | Inputs and outline for the monthly report
Builds the number bundle and the outline for a finished month (default: last month), compared with the previous month and the same
month a year ago. Page 1 is the summary (number cards, comparisons with the previous period and the target, the conclusion, what to
do next). The total, year-ago, weekly and per-campaign tables carry all eight metrics (impressions, clicks, CTR, CPC, cost, conversions,
CVR, CPA). Works from the Google Ads API (customer_id) or from an exported CSV (csv_path). Write the text from the bundle's numbers only,
then check it with report_number_check.
For a CSV, media names the ad platform and columns maps column names when they differ from the defaults.

### report_external | Inputs and outline for a report to send outside
Builds the number bundle and the outline for a report for clients or managers, for a week (default: last Monday to Sunday) or a month
(default: last month). Tool words (bundle IDs, check numbers, "AI suggestion", labels) are kept out of the body; sources, definitions
and the reference number go to the appendix. "What to do next" uses only decisions the operator approved (not AI suggestions).
Arguments: customer_id (Google Ads API) or csv_path (exported CSV); period (week or month); start / end (YYYY-MM-DD, optional);
compare (which earlier period to compare with); display_name (the name shown to the reader).
Run report_external_check before sending.

### report_external_check | Check a report before sending it outside
Checks the text of a report to send outside: every number must match the bundle (bundle_id), and no tool words (bundle IDs, check
numbers, "AI suggestion" and similar) may remain in the body. Returns what to fix; send only when nothing is left to fix.
'''


def _parse_tools(raw: str) -> Dict[str, Tuple[str, str]]:
    out: Dict[str, Tuple[str, str]] = {}
    for chunk in raw.strip().split("### ")[1:]:
        head, _, body = chunk.partition("\n")
        name, _, title = head.partition(" | ")
        out[name.strip()] = (title.strip(), body.strip())
    return out


TOOLS_EN: Dict[str, Tuple[str, str]] = _parse_tools(_TOOLS_RAW)
