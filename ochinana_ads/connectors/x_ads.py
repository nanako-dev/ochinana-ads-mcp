"""X（旧 Twitter）の広告（X Ads API）を読むだけの部品（2026-11-30）。

守り（Google・Meta・ChatGPT と同じ考え。部品は connectors/base.py の Secret・Allowlist・GetClient・Connector）:
- 呼ぶのは GET だけ。呼んでよい道は PATH_PATTERN の 9 つの形に絞る（版 12 の、広告アカウント・役割・支払い方法・
  キャンペーン・広告グループ・広告の一覧と、同期の統計・期間に動いた対象）。ほかの道は組み立てる前に断る。
  非同期の統計（POST stats/jobs/accounts/:account_id）は作っていない（判断待ち）。
- 鍵は JSON のファイル 1 つ。環境変数 ADS_X_CREDENTIALS_FILE にはファイルの場所だけを入れる。中身は呼ぶ直前にだけ読み、
  返り値・例外の文・CSV・URL には出さない。形は 2 つ（read_credentials が見分ける）:
  ① OAuth 1.0a: 4 つの値（consumer key・consumer secret・access token・access token secret）。要求ごとに署名を作って送る。
  ② OAuth 2.0: access_token（と、あれば refresh_token・client_id・client_secret・expires_at・scope）。
     `Authorization: Bearer <access_token>` で送る。consumer key・consumer secret・access token secret のどれかがあれば ① とみる。
- 共通の GetClient の auth_header は鍵 1 つだけを受ける形で、URL と引数ごとに作る OAuth 1.0a の署名を作れない。
  だから GetClient を継承し、get だけを差し替えた（Ads API への口は base.http_get のまま。GET に固定）。
- OAuth 2.0 のアクセストークンは 2 時間で切れるので、更新トークンで作り直す（XAdsClient._refresh）。そのための POST は、
  トークンの発行の決まった URL（TOKEN_URL）だけに許す形（guard_token_url。Ads API には POST を送らない）。
  送り口は _post_token の 1 つだけ（2026-11-30 に入れた。LINEヤフー・Microsoft のトークンの発行と同じ作り）。
  値は本文（x-www-form-urlencoded）に入れ、URL にクエリを付けない。鍵は返り値・エラーの文・記録に出さない。
  更新トークンは 1 回限りで、作り直すたびに新しいものが返るので、鍵のファイルの access_token・refresh_token・
  expires_at・scope だけを書き換えて保存する（ほかの項目はそのまま。権限は 600。connectors/microsoft.py と同じ作り）。
- 読んでよい広告アカウントは環境変数 ADS_ALLOWED_X_ACCOUNT_IDS（カンマ区切り）。リストに無い ID は API を呼ぶ前に断る。
  ID はコードに書かない。

公式で確かめたこと（2026-11-30。docs.x.com の各頁の .md の本文を curl で取得して読んだ）:
- 申し込み: 開発者のアカウント（console.x.com）→ アプリを作る → アプリごとに「Ads API Access Form」で申し込む。
  審査は最大 3 営業日。https://docs.x.com/x-ads-api/introduction ・ /x-ads-api/getting-started/step-by-step-guide
  申し込みの頁（https://help.x.com/en/forms/xdev/conversion-api-request。アプリ内のブラウザで項目だけ見た。入力はしていない）の
  項目は、会社・会社の X アカウント・市区・都道府県・担当者（名前・役職・メール・電話）・Developer App ID・使う目的。
- 区分: いまの申し込みは Conversion Only と Standard Access の 2 つ。Standard は Analytics・Campaign Management・Creatives・
  Custom Audiences・Conversion を read & write で使える。読むだけの区分は申し込みに無い
  （2023 年 7 月より前の申し込みには Analytics の Read-only があった。/x-ads-api/getting-started/increasing-access）。
  Ads API の規約（/developer-terms/ads-api-agreement、2025-02-23 発効）には、X が read か read/write を決めるとある。
- 承認のあとは、利用者のアクセストークンを作り直す（step-by-step-guide の注記）。
- 認証: すべての要求に OAuth 1.0a の Authorization ヘッダー（HMAC-SHA1）。基の URL は https://ads-api.x.com、版は道の頭（/12/）。
  アプリのアクセストークンは、アプリの持ち主のアカウントで使える（1 人で使うなら 3-legged は要らない）。
  トークンは期限が無い（作り直すか取り消すまで）。/x-ads-api/fundamentals/making-authenticated-requests ・
  /x-ads-api/fundamentals/accessing-ads-accounts
- OAuth 2.0（2026-11-30 に WebFetch で本文を読んだ）: /fundamentals/authentication/oauth-2-0/oauth-1-0a-token-exchange に、
  X は OAuth 1.0a の利用者の認証を終える、アプリは 2027-01-31 までに OAuth 2.0 へ移る、その後は 1.0a の署名の要求は通らない、
  ads-api.x.com を含む Ads API は OAuth 2.0 の利用者のトークンを受ける、Ads API も署名の代わりに Bearer を送る、とある。
  権限の対応は「Ads read」→ ads.read、「Ads read and write」→ ads.read と ads.write。アクセストークンは 2 時間
  （expires_in は秒）、更新トークンは約 6 か月で 1 回限り（更新のたびに新しいものが返り、送った古いものは効かなくなる）。
  トークンの発行は POST https://api.x.com/2/oauth2/token（x-www-form-urlencoded、grant_type=refresh_token）。
  confidential のアプリは Authorization: Basic、public のアプリは本文に client_id。
  /x-ads-api/mcp に、ads.read は読む道具と分析の道具、ads.write は作る・変える道具、ads.write を省けば読むだけ、
  offline.access を入れないと約 2 時間で切れて更新できない、PKCE は S256、X は（アプリ×利用者）ごとに生きた承認を 1 つだけ持ち、
  別の道具でサインインすると前の道具のトークンが取り消される、とある。
  /fundamentals/authentication/oauth-2-0/authorization-code には、offline.access で更新トークンが出る、PKCE の
  code_challenge_method は S256 か plain、とある（この頁のスコープの表に ads.read・ads.write は無い）。
  食い違い: /x-ads-api/fundamentals/making-authenticated-requests はまだ OAuth 1.0a だけを書く（OAuth 2.0 に触れない）。
- 署名の作り方と例:/fundamentals/authentication/oauth-1-0a/creating-a-signature（例の署名 Ls93hJiZbQ3akF3HF3x1Bz8/zU4= を
  テストで再現した）。ヘッダーの形: /fundamentals/authentication/oauth-1-0a/authorizing-a-request
  （この頁の例の署名 tnnArxj06cWHq44gCs1OSKk/jLY= は、別の頁の基の文字列と合わない。古い URL の例の名残とみて、テストには使わない）。
- アプリの権限（OAuth 1.0a）は Read only・Read and write・Read, write, and DMs の 3 つ（/fundamentals/developer-apps）。
  Ads API が Read only のアプリで読めるかは本文に記載が無い（未確認）。エラーの一覧に READONLY_CLIENT_APPLICATION（403）はある。
- 広告アカウントの役割: Account administrator・Ad manager・Campaign analyst・Organic analyst・Creative Manager。
  CAMPAIGN_ANALYST は「キャンペーンと統計を見られ、作る・変えるはできない」。GET accounts/:account_id/authenticated_user_access で見える。
- 版: 12.0（/12/、2022-10-27〜、終わりは未定）と 11.0（/11/）。/x-ads-api/fundamentals/versioning
- 上限（/x-ads-api/fundamentals/rate-limiting）: 同期の統計は 250 回/15 分（分類ごと。analytics の頁では利用者の単位）。
  広告アカウントの ID 付きの読み取りは 10,000（主な対象）と 2,000（ほか）/15 分、ID の無い読み取り（GET accounts）は 5 回/15 分。
  残りは x-rate-limit-*（利用者）と x-account-rate-limit-*（広告アカウント）のヘッダー。広告アカウントの方があれば先に使う。
  429 のときは x-rate-limit-reset の時刻まで、503 のときは retry-after まで待ってから呼ぶ（守らないと止められることがある）。
- 同期の統計 GET /12/stats/accounts/:account_id（/x-ads-api/analytics）: entity（ACCOUNT・CAMPAIGN・FUNDING_INSTRUMENT・
  LINE_ITEM・PROMOTED_ACCOUNT・PROMOTED_TWEET）、entity_ids は 20 個まで、start_time・end_time は ISO 8601 のちょうどの時、
  期間は 7 日まで、end_time は含まない、granularity は DAY・HOUR・TOTAL（DAY は両端が広告アカウントの時間帯の 0 時）、
  metric_groups（ENGAGEMENT・BILLING・VIDEO・WEB_CONVERSION・MOBILE_CONVERSION・LIFE_TIME_VALUE_MOBILE_CONVERSION）、
  placement は 1 回に 1 つ（ALL_ON_TWITTER・SPOTLIGHT・TREND）。管理画面と合わせるには 3 つ全部を足す（FAQ）。
  成果の指標と、それ以外の指標は分けて呼ぶ（Best Practices）。応答は data[].id_data[].metrics の配列。
- 期間に動いた対象 GET /12/stats/accounts/:account_id/active_entities: 期間は 90 日まで。どの対象の統計を取るかに使う（公式の勧め）。
- 指標: impressions・engagements・clicks（いいね等のクリックも含む）・url_clicks（リンクとウェブサイトカードのクリック。
  オーガニックの分も含む）・billed_charge_local_micro（費用。マイクロ）・conversion_purchases などの WEB_CONVERSION。
  公式の式: Click Rate = clicks ÷ impressions、CPLC = 費用 ÷ clicks、CPM = 費用 ÷ 表示 × 1000（頁の式の書き方は
  billed_charge_local_micro/impressions/1000）、Total Conversions = conversion_custom + site_visits + sign_ups + downloads + purchases、
  Conversion Rate = Total Conversions ÷ impressions、CPA = 費用 ÷ Total Conversions（Metrics by Objective）。
  API の null は管理画面の 0 と同じ（FAQ）。
- 遅れ: 指標は 24 時間で確定。費用だけは 3 日ほど見込みで、14 日まで処理する（減ることがある）。
- 時間帯（/x-ads-api/fundamentals/timezones）: 日時は UTC で返る。DAY・TOTAL の start_time は広告アカウントの時間帯の 0 時で、
  オフセットは「今日の」オフセットを使う。timezone_switch_at の日は集計に穴があく。
- 通貨（/x-ads-api/fundamentals/currency）: ISO-4217。金額はマイクロ（1,000,000 で割る）。JPY・KRW・VND・CLP は小数なし、
  KWD・IQD・BHD・TND は 3 桁、ほかは 2 桁。キャンペーン・広告グループ・支払い方法に currency がある（広告アカウントには無い）。
- エラー（/x-ads-api/fundamentals/error-codes-and-responses）: errors[] に code（大文字の定数）・message・parameter・details。
  本文が JSON でないこともある（そのときは HTTP の番号を優先）。
- ページの送り方（/x-ads-api/fundamentals/pagination）: count（1〜1,000、既定 200）と cursor。次は next_cursor（無ければ null）。
  統計の端点はページ送りでなく期間で分ける。

未確認（公式に記載が無い。本物のアカウントで確かめる）:
- 費用: X API の料金の頁（/x-api/getting-started/pricing と developer.x.com の料金体系）は X API v2 の従量課金だけで、
  Ads API の項目が無い。Ads API の規約にも、X が利用料を取る条項は見当たらない。Ads API が無料か有料か、クレジットの購入が要るかは未確認。
- WEB_CONVERSION の各指標の JSON の形。この部品は metric の配列を件数として読む。読めなければ 0 にせず「形が読めなかった」と注記する。
  売上（sale_amount）の単位も記載が無いので、出していない。
- active_entities の上限の分類（同期の統計と同じ枠か）。
- Read only のアプリの権限で Ads API の GET が通るか。
- ads.read のトークンで、この部品が呼ぶ 9 つの道（accounts・stats など）がどれも読めるか。公式は「Ads API は OAuth 2.0 の
  トークンを受ける」「ads.read は読む道具と分析の道具」と書くが、REST の端点ごとの必要なスコープの一覧は見当たらない。
- X のトークンの応答の scope の形（OAuth 2.0 のふつうの形の、空白区切りの文字列とみて読む）。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import os
import re
import secrets as _secrets
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from .base import (FORBIDDEN_PARAMS, Allowlist, Connector, ConnectorError, Fetch, GetClient, Secret, http_get,
                   not_ready, register, scrub)
from . import base as _base

ENV_CRED_FILE = "ADS_X_CREDENTIALS_FILE"
ENV_ALLOWED = "ADS_ALLOWED_X_ACCOUNT_IDS"
BASE = "https://ads-api.x.com"
VERSION = "12"
TOKEN_URL = "https://api.x.com/2/oauth2/token"  # OAuth 2.0 のトークンの発行（更新）。POST を送ってよいのはここだけ
TOKEN_MARGIN = 300       # 切れる 5 分前には作り直す（秒）
READ_SCOPES = ("ads.read", "offline.access")  # 勧めるスコープ（読むだけ＋更新）
_ID = r"[0-9A-Za-z]{1,32}"
# 呼んでよい道はこの形だけ（GET）。ほかの道は URL を組み立てる前に断る
PATH_PATTERN = (rf"/{VERSION}/accounts"
                rf"|/{VERSION}/accounts/{_ID}(?:/(?:authenticated_user_access|funding_instruments|campaigns|line_items|promoted_tweets))?"
                rf"|/{VERSION}/stats/accounts/{_ID}(?:/active_entities)?")

LEVELS = ("campaign", "line_item", "promoted_tweet")
LEVEL_JA = {"campaign": "キャンペーン", "line_item": "広告グループ", "promoted_tweet": "広告"}
ENTITY = {"campaign": "CAMPAIGN", "line_item": "LINE_ITEM", "promoted_tweet": "PROMOTED_TWEET"}
PLACEMENTS = ("ALL_ON_TWITTER", "SPOTLIGHT", "TREND")
METRIC_GROUPS = (("ENGAGEMENT", "BILLING"), ("WEB_CONVERSION",))  # 成果とそれ以外は分けて呼ぶ（公式の Best Practices）
CONVERSION_METRICS = ("conversion_custom", "conversion_site_visits", "conversion_sign_ups", "conversion_downloads",
                      "conversion_purchases")  # 公式の Total Conversions の式
COUNT_METRICS = ("impressions", "engagements", "clicks", "url_clicks", "billed_charge_local_micro")
ENTITY_IDS_MAX = 20      # 同期の統計の entity_ids の上限
WINDOW_DAYS = 7          # 同期の統計の期間の上限
ACTIVE_MAX_DAYS = 90     # active_entities の期間の上限
MAX_DAYS = 31            # この道具の上限（公式の目安「30 日の窓」に近い暦の 1 か月）。長い期間は非同期の統計が要る（POST、作っていない）
MAX_STATS_CALLS = 120    # 1 回の道具で呼ぶ同期の統計の上限（公式の 250 回/15 分の半分ほど）
MAX_PAGES = 20
LIST_IDS_MAX = 200       # 一覧の端点の *_ids の上限
NO_DECIMAL = {"JPY", "KRW", "VND", "CLP"}
THREE_DECIMALS = {"KWD", "IQD", "BHD", "TND"}

LIMITS_OFFICIAL = ("同期の統計 250 回/15 分、広告アカウントの ID 付きの読み取り 10,000 または 2,000 回/15 分、"
                   "ID の無い読み取り（GET accounts）5 回/15 分")
STATUS_JA = {"ACTIVE": "有効", "PAUSED": "停止", "DRAFT": "下書き"}
APPROVAL_JA = {"ACCEPTED": "承認", "UNDER_REVIEW": "審査中", "REJECTED": "不承認"}
ROLE_JA = {"ACCOUNT_ADMIN": "Account administrator", "AD_MANAGER": "Ad manager", "CREATIVE_MANAGER": "Creative Manager",
           "CAMPAIGN_ANALYST": "Campaign analyst", "ANALYST": "Organic analyst",
           "PARTNER_AUDIENCE_MANAGER": "Partner audience manager", "TWEET_COMPOSER": "ポストの作成"}
WRITE_ROLES = {"ACCOUNT_ADMIN", "AD_MANAGER", "CREATIVE_MANAGER", "PARTNER_AUDIENCE_MANAGER"}

NOTES = {
    "クリック": "「クリック（全部）」は API の clicks。いいねなどのエンゲージメントのクリックも入る（公式の定義）。"
              "「リンクのクリック」は url_clicks（リンクとウェブサイトカードのクリック。オーガニックで生じた分も入る）。"
              "Google のクリックと並べるなら、リンクのクリックを使う",
    "CTR と CPC": "CTR はクリック（全部）÷ 表示（公式の Click Rate）、CPC は費用 ÷ クリック（全部）（公式の CPLC の式）。"
                 "リンクの CTR・リンクの CPC は url_clicks で計算した",
    "コンバージョン": "公式の Total Conversions の式（conversion_custom・site_visits・sign_ups・downloads・purchases の合計）。"
                 "カート追加などほかのイベントは入れていない。各イベントの JSON から metric の配列を件数として読んだ（形は公式に記載が無い）",
    "CVR": "公式の Conversion Rate は表示あたり（コンバージョン ÷ 表示）。Google と並べる用に、リンクのクリックあたりの CVR も出した",
    "CPA": "CPA は費用 ÷ コンバージョン（公式の式）",
    "金額": "費用は billed_charge_local_micro（マイクロ）を 1,000,000 で割った。通貨はキャンペーン・広告グループの currency",
    "遅れ": "指標は 24 時間で確定する。費用だけは 3 日ほど見込みで、14 日まで処理され減ることがある",
    "null": "API の null は管理画面の 0 と同じ（公式の FAQ）なので、0 として足した",
    "対象": "active_entities で、期間に動きのあった対象だけを読んだ（公式の勧め）",
    "無いもの": "リーチ・フリークエンシー、動画、アプリの成果、年齢などの内訳は読んでいない（内訳は非同期の統計の POST が要り、作っていない）",
}


class XAdsError(ConnectorError):
    """利用者に見せてよい文だけを持つ（鍵・署名・鍵の入った URL は入れない）。"""


# ---------------- 設定（鍵のファイル・許可リスト） ----------------

def normalize_account_id(v: str) -> str:
    s = str(v or "").strip()
    if not re.fullmatch(_ID, s):
        raise ValueError(f"X の広告アカウント ID は英数字の文字列（例の形: 18ce54d4x5t。ads.x.com の URL か GET accounts の id）。受け取った値: {v!r}")
    return s


SECRET = Secret(ENV_CRED_FILE, "X の広告の",
                "鍵の JSON のファイルを、この道具のフォルダの外に作り、chmod 600 にする。勧めるのは OAuth 2.0（スコープ ads.read と "
                "offline.access だけ）の access_token・refresh_token・client_id（confidential のアプリなら client_secret も）。"
                "OAuth 1.0a なら、開発者コンソール（console.x.com）のアプリの「Keys and tokens」の 4 つの値（API Key・API Key Secret・"
                "Access Token・Access Token Secret）。OAuth 1.0a は 2027-01-31 で使えなくなる")
ALLOW = Allowlist(ENV_ALLOWED, "X の広告の", normalize_account_id, "ochinana-ads-connect check --media x")

SETUP = ("①X の開発者のアカウント（console.x.com）を作り、アプリを作る ②アプリごとに「Ads API Access Form」で Ads API を申し込む"
         "（審査は最大 3 営業日。区分は Standard Access。申し込みに読むだけの区分は無いので、道具の側で GET だけにしている） "
         "③承認のあと、トークンを作る（勧めるのは OAuth 2.0。スコープを ads.read と offline.access だけにすると、鍵の側でも"
         "読むだけになる。OAuth 1.0a は 2027-01-31 で使えなくなる。1.0a なら Access Token と Secret を作り直し、その広告アカウントで "
         "Campaign analyst の役割のユーザーのトークンにする） ④鍵を JSON で書いたファイルをこの道具のフォルダの外に置き、chmod 600 にする "
         f"⑤その場所を {ENV_CRED_FILE} に入れる ⑥許可リスト（{ENV_ALLOWED}）。手順は README の「X の広告を読む」")


@dataclass(frozen=True)
class Credentials:
    """4 つの値。repr には出さない。"""

    consumer_key: str = field(repr=False)
    consumer_secret: str = field(repr=False)
    access_token: str = field(repr=False)
    access_token_secret: str = field(repr=False)

    def values(self) -> Tuple[str, ...]:
        return (self.consumer_key, self.consumer_secret, self.access_token, self.access_token_secret)


CRED_KEYS = {
    "consumer_key": ("consumer_key", "api_key"),
    "consumer_secret": ("consumer_secret", "api_key_secret", "api_secret"),
    "access_token": ("access_token",),
    "access_token_secret": ("access_token_secret",),
}


@dataclass(frozen=True)
class OAuth2Credentials:
    """OAuth 2.0 の値。repr には出さない。expires_at は切れる時刻（UNIX 秒。分からなければ None）。"""

    access_token: str = field(repr=False)
    refresh_token: str = field(default="", repr=False)
    client_id: str = field(default="", repr=False)
    client_secret: str = field(default="", repr=False)
    expires_at: Optional[float] = None
    scope: Tuple[str, ...] = ()

    def values(self) -> Tuple[str, ...]:
        return tuple(v for v in (self.access_token, self.refresh_token, self.client_id, self.client_secret) if v)

    def can_refresh(self) -> bool:
        return bool(self.refresh_token and self.client_id)


OAUTH1_ONLY = ("consumer_key", "api_key", "consumer_secret", "api_key_secret", "api_secret", "access_token_secret")
OAUTH2_STR_KEYS = ("access_token", "refresh_token", "client_id", "client_secret")


def _load_json() -> dict:
    st = SECRET.status()
    if st.get("ファイル") != "ある":
        raise XAdsError("X の広告の鍵のファイルが無い。" + st.get("直し方", ""))
    text = Path(os.environ[ENV_CRED_FILE]).expanduser().read_text(encoding="utf-8").strip()
    try:
        data = json.loads(text)
    except ValueError:
        raise XAdsError("鍵のファイルの JSON が読めない（中身は表示しない）。形は README の「X の広告を読む」") from None
    if not isinstance(data, dict):
        raise XAdsError("鍵のファイルの JSON の形が違う（中身は表示しない）。値を 1 つの {…} に書く")
    return data


def parse_scope(v) -> Tuple[str, ...]:
    """スコープを空白区切りの文字列か配列から読む（並びは保つ。重なりは除く）。"""
    items = v.split() if isinstance(v, str) else [str(x) for x in v] if isinstance(v, list) else []
    return tuple(dict.fromkeys(x.strip() for x in items if str(x).strip()))


def _read_oauth2(data: dict) -> OAuth2Credentials:
    got: Dict[str, str] = {}
    for k in OAUTH2_STR_KEYS:
        v = data.get(k)
        if v is None or (isinstance(v, str) and not v.strip()):
            continue
        if not isinstance(v, str):
            raise XAdsError(f"鍵のファイルの {k} は文字列にする（中身は表示しない）")
        v = v.strip()
        if any(c.isspace() for c in v):
            raise XAdsError(f"鍵のファイルの {k} に空白が入っている（中身は表示しない）")
        got[k] = v
    if "access_token" not in got and not ("refresh_token" in got and "client_id" in got):
        raise XAdsError("鍵のファイルに access_token が無い（OAuth 2.0 なら access_token、更新するなら refresh_token と "
                        "client_id も。中身は表示しない）")
    exp = data.get("expires_at")
    try:
        expires_at = float(exp) if exp not in (None, "") else None
    except (TypeError, ValueError):
        raise XAdsError("鍵のファイルの expires_at は数（UNIX 秒）にする") from None
    return OAuth2Credentials(access_token=got.get("access_token", ""), refresh_token=got.get("refresh_token", ""),
                             client_id=got.get("client_id", ""), client_secret=got.get("client_secret", ""),
                             expires_at=expires_at, scope=parse_scope(data.get("scope")))


def read_credentials():
    """呼ぶ直前にだけ読む。値はどこにも書かない。足りないときは、足りない項目の名前だけを返す。
    consumer key・consumer secret・access token secret のどれかがあれば OAuth 1.0a（Credentials）、
    無くて access_token（か refresh_token と client_id）があれば OAuth 2.0（OAuth2Credentials）。"""
    data = _load_json()
    if not any(isinstance(data.get(k), str) and data[k].strip() for k in OAUTH1_ONLY):
        return _read_oauth2(data)
    got: Dict[str, str] = {}
    missing = []
    for name, keys in CRED_KEYS.items():
        v = next((data[k] for k in keys if isinstance(data.get(k), str) and data[k].strip()), None)
        if v is None:
            missing.append(name)
            continue
        v = v.strip()
        if any(c.isspace() for c in v):
            raise XAdsError(f"鍵のファイルの {name} に空白が入っている（中身は表示しない）")
        got[name] = v
    if missing:
        raise XAdsError("鍵のファイルに足りない項目がある: " + "・".join(missing) + "（中身は表示しない）")
    return Credentials(**got)


def save_tokens(updates: Dict[str, object]) -> None:
    """新しいトークンを、同じファイルの決まった項目（access_token・refresh_token・expires_at・scope）だけ書き換えて保存する。
    ほかの項目はそのまま。一時ファイルに書いてから置き換える（権限は 600）。"""
    allowed = {"access_token", "refresh_token", "expires_at", "scope"}
    bad = set(updates) - allowed
    if bad:
        raise ValueError("書き換えてよい項目ではない: " + "・".join(sorted(bad)))
    path = Path(os.environ[ENV_CRED_FILE]).expanduser()
    info = json.loads(path.read_text(encoding="utf-8"))
    info.update(updates)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".ochinana-ads-", suffix=".tmp")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _scrub_all(text: str, creds) -> str:
    if creds:
        for v in creds.values():
            text = scrub(text, v)
    return text


# ---------------- OAuth 1.0a の署名（標準ライブラリだけ） ----------------

def pct(s: object) -> str:
    """RFC 3986 の percent encoding（英数字と - . _ ~ 以外を %XX に）。"""
    return urllib.parse.quote(str(s), safe="-._~")


def base_string(method: str, url: str, params: Iterable[Tuple[str, str]]) -> str:
    """署名の基の文字列。method・URL（引数なし）・並べた引数の 3 つを & でつなぐ。"""
    pairs = sorted((pct(k), pct(v)) for k, v in params)
    joined = "&".join(f"{k}={v}" for k, v in pairs)
    return "&".join((method.upper(), pct(url), pct(joined)))


def signature(base: str, consumer_secret: str, token_secret: str) -> str:
    key = f"{pct(consumer_secret)}&{pct(token_secret)}"
    digest = hmac.new(key.encode("utf-8"), base.encode("utf-8"), hashlib.sha1).digest()
    return base64.b64encode(digest).decode("ascii")


def oauth_header(method: str, url: str, params: Iterable[Tuple[str, str]], creds: Credentials,
                 nonce: str, timestamp: int) -> str:
    """Authorization ヘッダーの値（OAuth で始まる 7 つの組）。url は引数なしの URL。"""
    oauth = {"oauth_consumer_key": creds.consumer_key, "oauth_nonce": nonce, "oauth_signature_method": "HMAC-SHA1",
             "oauth_timestamp": str(int(timestamp)), "oauth_token": creds.access_token, "oauth_version": "1.0"}
    base = base_string(method, url, list(params) + list(oauth.items()))
    oauth["oauth_signature"] = signature(base, creds.consumer_secret, creds.access_token_secret)
    return "OAuth " + ", ".join(f'{pct(k)}="{pct(v)}"' for k, v in sorted(oauth.items()))


def make_nonce() -> str:
    return _secrets.token_hex(16)


# ---------------- エラーの読み方 ----------------

CODE_HINTS = {
    "UNAUTHORIZED_ACCESS": "4 つの値の組み合わせが違うか、パソコンの時計がずれている。Ads API の承認のあとに Access Token を作り直したかも確かめる",
    "UNAUTHORIZED_CLIENT_APPLICATION": "このアプリは Ads API の承認を受けていない。Ads API Access Form の結果を確かめる",
    "READONLY_CLIENT_APPLICATION": "アプリの権限が Read only なので、この呼び方は断られた。道具は GET だけを呼ぶので、どの端点かを確かめる",
    "ACCOUNT_NOT_FOUND": "この広告アカウントに、トークンの利用者が足されていない。ads.x.com の「ユーザーの管理」で役割を確かめる",
    "USER_NOT_FOUND": "トークンの利用者が見つからない。トークンを作り直す",
    "CURRENT_USER_SUSPENDED": "トークンの利用者のアカウントが凍結されている",
    "ACCOUNT_LOCKED_OUT": "広告アカウントがロックされている。ads.x.com で確かめる",
    "INVALID_PARAMETER": "引数が違う。期間（YYYY-MM-DD）と単位を確かめる",
    "MISSING_PARAMETER": "引数が足りない",
    "INVALID_TIME_WINDOW": "期間が API の決まりに合わない（同期の統計は 7 日まで、DAY は広告アカウントの時間帯の 0 時から 0 時まで）",
    "REQUEST_TOO_COMPLEX": "1 回の量が多すぎる。期間を短くするか、単位を上げる",
    "ROUTE_NOT_FOUND": "呼ぶ先が見つからない。版（/12/）が終わっていないかを確かめる",
}
STATUS_HINTS = {
    400: "引数が違う。期間と単位を確かめる",
    401: CODE_HINTS["UNAUTHORIZED_ACCESS"],
    403: "この広告アカウントを読む権限が無いか、アプリが Ads API の承認を受けていない",
    404: "対象が見つからない。広告アカウントの ID を確かめる",
    408: "時間切れ。時間をおいて呼ぶ",
}
OAUTH2_HINTS = {
    401: ("OAuth 2.0 のアクセストークンが切れたか、取り消された。アクセストークンは 2 時間で切れる。鍵のファイルに refresh_token と "
          "client_id があれば道具が作り直す。別の道具（公式の X Ads MCP など）で同じアプリにサインインすると、前のトークンは取り消される"),
    403: "この広告アカウントを読む権限が無いか、トークンのスコープに ads.read が無い。ads.read と offline.access で取り直す",
}


def _reset_text(headers: Dict[str, str]) -> str:
    for k in ("x-account-rate-limit-reset", "x-rate-limit-reset"):
        v = headers.get(k)
        if v and str(v).isdigit():
            t = datetime.fromtimestamp(int(v), timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
            return f"{t} より後に呼ぶ（公式の決まり。守らないと止められることがある）"
    return "15 分ほどあけてから呼ぶ"


def explain_error(data: object, status: int, headers: Dict[str, str], creds: Optional[Credentials] = None) -> str:
    errs = data.get("errors") if isinstance(data, dict) else None
    first = errs[0] if isinstance(errs, list) and errs and isinstance(errs[0], dict) else {}
    code = _scrub_all(str(first.get("code") or ""), creds)[:60]
    msg = first.get("message") or first.get("details") or ""
    msg = _scrub_all(msg if isinstance(msg, str) else json.dumps(msg, ensure_ascii=False), creds)[:300]
    param = first.get("parameter")
    if status == 429:
        hint = f"呼び出しの上限（{LIMITS_OFFICIAL}）に達した。{_reset_text(headers)}"
    elif status == 503:
        ra = headers.get("retry-after")
        hint = f"X 側が混んでいる。{ra} 秒より後に呼ぶ（公式の決まり）" if ra else "X 側が混んでいる。時間をおいて呼ぶ"
    elif isinstance(creds, OAuth2Credentials) and (status == 401 or code == "UNAUTHORIZED_ACCESS"):
        hint = OAUTH2_HINTS[401]
    elif isinstance(creds, OAuth2Credentials) and status == 403 and code not in CODE_HINTS:
        hint = OAUTH2_HINTS[403]
    else:
        hint = CODE_HINTS.get(code) or STATUS_HINTS.get(status) or ("X 側の一時的な失敗。時間をおいて呼ぶ" if status >= 500 else "")
    head =f"X の広告の API のエラー（HTTP {status}" + (f"、{code}" if code else "") + "）"
    return (head + (f": {msg}" if msg else "") + (f"（引数 {_scrub_all(str(param), creds)[:40]}）" if param else "")
            + (f" 直し方: {hint}" if hint else ""))


# ---------------- GET だけの呼び出し ----------------

TokenSend = Callable[[str, Dict[str, str], bytes], Tuple[int, Dict[str, str], bytes]]


def guard_token_url(url: str) -> None:
    """トークンの発行の POST の守り。決まった URL（TOKEN_URL）と完全に一致しなければ、送らずに断る。"""
    if url != TOKEN_URL or urllib.parse.urlsplit(url).query:
        raise ValueError(f"POST を送ってよい URL ではないので送らない: {url}")


def _post_token(url: str, headers: Dict[str, str], body: bytes) -> Tuple[int, Dict[str, str], bytes]:
    """既定の送り口。この部品で POST を送るのはここだけで、送る先は TOKEN_URL だけ（Ads API には送らない）。
    値は本文に入れて送り、URL にクエリを付けない。応答は _refresh に返し、利用者には鍵を消した文だけを見せる。
    テストでは token_send を差し替えて、作り直しの流れを確かめる。"""
    guard_token_url(url)
    req = urllib.request.Request(url, data=body, headers={"User-Agent": _base.USER_AGENT, **headers}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as res:  # noqa: S310  送る先は guard_token_url で決まった URL だけ
            return res.status, {k.lower(): v for k, v in res.headers.items()}, res.read()
    except urllib.error.HTTPError as ex:
        return ex.code, {k.lower(): v for k, v in (ex.headers or {}).items()}, ex.read() or b""


class XAdsClient(GetClient):
    """共通の GetClient の守り（GET だけ・道の形・鍵を URL に付けない）に、要求ごとの認証を足したもの。
    OAuth 1.0a なら要求ごとの署名、OAuth 2.0 なら Bearer。get だけを差し替えた（auth_header は鍵 1 つしか受けず、
    URL ごとの署名を作れないため）。OAuth 2.0 の作り直しだけ、TOKEN_URL に送る（_refresh → guard_token_url → token_send）。
    fetch・sleep・now・nonce・token_send はテストで差し替える。"""

    def __init__(self, fetch: Optional[Fetch] = None, sleep: Callable[[float], None] = time.sleep,
                 now: Callable[[], float] = time.time, nonce: Callable[[], str] = make_nonce,
                 token_send: Optional[TokenSend] = None):
        super().__init__(BASE, SECRET, XAdsError, fetch=fetch or http_get, sleep=sleep, path_pattern=PATH_PATTERN)
        self.now = now
        self.nonce = nonce
        self.token_send = token_send or _post_token
        self.calls = 0
        self.stats_calls = 0
        self.refreshed = 0
        self.mode = ""
        self.rate: Dict[str, float] = {}
        self.accounts: Dict[str, dict] = {}

    def url(self, path: str, params: Optional[Dict[str, object]] = None) -> str:
        params = dict(params or {})
        bad = [k for k in params if k.lower() in FORBIDDEN_PARAMS or k.lower().startswith("oauth_")]
        if bad:
            raise ValueError("鍵は URL に付けない（署名はヘッダーで送る）")
        if not re.fullmatch(self.path_pattern, path):
            raise ValueError(f"呼ぶ先の形が違う: {path!r}")
        query = "&".join(f"{pct(k)}={pct(v)}" for k, v in params.items())
        return f"{self.base_url}{path}" + ("?" + query if query else "")

    def _record(self, headers: Dict[str, str]) -> None:
        for k, v in headers.items():
            k = k.lower()
            if k.startswith(("x-rate-limit-", "x-account-rate-limit-")):
                try:
                    self.rate[k] = float(v)
                except (TypeError, ValueError):
                    continue

    def _wait(self, headers: Dict[str, str]) -> float:
        """残りが 0 で、戻るまで 60 秒以内なら待つ。それより長いときは待たず、次の 429 で時刻を返す。広告アカウントの枠を先に見る。"""
        for prefix in ("x-account-rate-limit-", "x-rate-limit-"):
            rem, reset = headers.get(prefix + "remaining"), headers.get(prefix + "reset")
            if rem is None:
                continue
            try:
                if int(float(rem)) > 0 or reset is None:
                    return 0.0
                left = float(reset) - self.now()
            except (TypeError, ValueError):
                return 0.0
            return left + 1 if 0 < left <= 60 else 0.0
        return 0.0

    def _refresh(self, creds: OAuth2Credentials) -> OAuth2Credentials:
        """更新トークンで、アクセストークンを作り直す。新しい値は鍵のファイルの決まった項目にだけ書く（save_tokens）。"""
        if not creds.can_refresh():
            raise XAdsError("OAuth 2.0 のアクセストークンが切れているか無いが、鍵のファイルに refresh_token と client_id が無いので"
                            "作り直せない。スコープに offline.access を入れてトークンを取り直し、refresh_token と client_id も書く")
        if self.refreshed >= 2:
            raise XAdsError("トークンを作り直しても通らなかった（2 回で止めた）。スコープに ads.read があるか、広告アカウントの役割を確かめる")
        guard_token_url(TOKEN_URL)
        headers = {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}
        if creds.client_secret:  # confidential のアプリは Basic、public のアプリは本文の client_id だけ（公式）
            pair = f"{creds.client_id}:{creds.client_secret}".encode("utf-8")
            headers["Authorization"] = "Basic " + base64.b64encode(pair).decode("ascii")
        form = {"grant_type": "refresh_token", "refresh_token": creds.refresh_token, "client_id": creds.client_id}
        try:
            status, _, raw = self.token_send(TOKEN_URL, headers, urllib.parse.urlencode(form).encode("utf-8"))
        except (ValueError, XAdsError):
            raise
        except Exception as ex:  # 通信の失敗。文には鍵を入れない
            raise XAdsError(f"X のトークンの発行の口につながらなかった（{type(ex).__name__}）") from None
        self.refreshed += 1
        self.calls += 1
        try:
            data = json.loads((raw or b"").decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            data = {}
        data = data if isinstance(data, dict) else {}
        tok = data.get("access_token") if isinstance(data.get("access_token"), str) else ""
        if status >= 400 or not tok:
            err = _scrub_all(str(data.get("error") or ""), creds)[:60]
            desc = _scrub_all(str(data.get("error_description") or ""), creds)
            hint = ("更新トークンが使えない。更新トークンは 1 回限りで、使った古いものは効かない。約 6 か月で切れる。別の道具で同じアプリに"
                    "サインインすると取り消される。ads.read と offline.access でトークンを取り直し、鍵のファイルを書き換える"
                    if err in ("invalid_grant", "invalid_request") else "鍵のファイルの client_id・client_secret を確かめる")
            raise XAdsError(f"X のトークンを作り直せなかった（HTTP {status}" + (f"、{err}" if err else "") + "）"
                            + (f": {desc.splitlines()[0][:200]}" if desc else "") + f"。直し方: {hint}")
        new_rt = data.get("refresh_token") if isinstance(data.get("refresh_token"), str) else ""
        try:
            ttl = float(data.get("expires_in") or 7200)
        except (TypeError, ValueError):
            ttl = 7200.0
        scope = parse_scope(data.get("scope")) or creds.scope
        updates: Dict[str, object] = {"access_token": tok, "expires_at": int(self.now() + ttl)}
        if new_rt:
            updates["refresh_token"] = new_rt
        if scope:
            updates["scope"] = " ".join(scope)
        try:
            save_tokens(updates)
        except Exception as ex:  # 文には鍵を入れない
            raise XAdsError(f"新しいトークンを鍵のファイルに保存できなかった（{type(ex).__name__}）。古い更新トークンはもう効かないので、"
                            "OAuth 2.0 の手順でトークンを取り直す") from None
        return OAuth2Credentials(access_token=tok, refresh_token=new_rt or creds.refresh_token, client_id=creds.client_id,
                                 client_secret=creds.client_secret, expires_at=float(updates["expires_at"]), scope=scope)

    def _oauth2(self, creds: OAuth2Credentials) -> OAuth2Credentials:
        """切れている（か、切れる 5 分前）なら作り直す。切れる時刻が分からなければ、そのまま使い、401 のときに作り直す。"""
        if not creds.access_token or (creds.expires_at is not None and self.now() >= creds.expires_at - TOKEN_MARGIN):
            return self._refresh(creds)
        return creds

    def get(self, path: str, params: Optional[Dict[str, object]] = None) -> dict:
        params = {k: str(v) for k, v in (params or {}).items()}
        url = self.url(path, params)
        creds = read_credentials()
        if isinstance(creds, OAuth2Credentials):
            self.mode = "OAuth 2.0"
            creds = self._oauth2(creds)
        else:
            self.mode = "OAuth 1.0a"
        if path.startswith(f"/{VERSION}/stats/accounts/") and not path.endswith("/active_entities"):
            self.stats_calls += 1
        for attempt in range(2):
            if isinstance(creds, OAuth2Credentials):
                header = "Bearer " + creds.access_token
            else:
                header = oauth_header("GET", self.base_url + path, params.items(), creds, self.nonce(), int(self.now()))
            self.calls += 1
            try:
                status, headers, body = self.fetch(url, {"Authorization": header, "Accept": "application/json"})
            except Exception as ex:  # 通信の失敗。文には鍵を入れない
                raise XAdsError(f"API につながらなかった（{type(ex).__name__}）") from None
            if (status == 401 and attempt == 0 and isinstance(creds, OAuth2Credentials) and creds.can_refresh()
                    and self.refreshed == 0):
                creds = self._refresh(creds)  # 取り消し・期限切れのときに 1 回だけ作り直して呼び直す
                continue
            break
        headers = {k.lower(): v for k, v in (headers or {}).items()}
        self._record(headers)
        try:
            data = json.loads(body.decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            if status >= 400:  # 本文が JSON でないエラーは、HTTP の番号を優先する（公式）
                raise XAdsError(explain_error({}, status, headers, creds)) from None
            raise XAdsError(f"API の応答が読めなかった（HTTP {status}）") from None
        if status >= 400 or (isinstance(data, dict) and data.get("errors")):
            raise XAdsError(explain_error(data, status, headers, creds))
        wait = self._wait(headers)
        if wait > 0:
            self.sleep(wait)
            self.waited += wait
        return data if isinstance(data, dict) else {"data": data}

    def get_all(self, path: str, params: Dict[str, object]) -> List[dict]:
        """next_cursor があるあいだ、cursor に付けて呼び直す。"""
        rows: List[dict] = []
        p = dict(params)
        for _ in range(MAX_PAGES):
            data = self.get(path, p)
            got = data.get("data")
            rows += [x for x in (got if isinstance(got, list) else [got] if isinstance(got, dict) else []) if isinstance(x, dict)]
            cur = data.get("next_cursor")
            if not cur:
                return rows
            p["cursor"] = cur
        raise XAdsError(f"行が多すぎる（{MAX_PAGES} ページで止めた）")


def make_client(fetch: Optional[Fetch] = None, sleep: Callable[[float], None] = time.sleep,
                now: Callable[[], float] = time.time, nonce: Callable[[], str] = make_nonce,
                token_send: Optional[TokenSend] = None) -> XAdsClient:
    return XAdsClient(fetch, sleep, now, nonce, token_send)


def _client(client: Optional[XAdsClient]) -> XAdsClient:
    return client or make_client()


def _limits(c: XAdsClient) -> dict:
    out = {"公式の上限": LIMITS_OFFICIAL, "呼んだ回数": c.calls, "同期の統計を呼んだ回数": c.stats_calls,
           "見えた上限のヘッダー": c.rate or "無かった"}
    if c.waited:
        out["待った秒数"] = c.waited
    return out


# ---------------- 広告アカウント ----------------

def _account(c: XAdsClient, aid: str) -> dict:
    """GET /12/accounts/:account_id（ID 付きの読み取り。ID の無い GET accounts は 5 回/15 分なので、ここでは使わない）。"""
    if aid not in c.accounts:
        data = c.get(f"/{VERSION}/accounts/{aid}").get("data")
        if not isinstance(data, dict):
            raise XAdsError("広告アカウントの応答の形が違う（data が無い）")
        c.accounts[aid] = data
    return c.accounts[aid]


def _roles(c: XAdsClient, aid: str) -> List[str]:
    data = c.get(f"/{VERSION}/accounts/{aid}/authenticated_user_access").get("data") or {}
    perms = data.get("permissions") if isinstance(data, dict) else None
    return [str(p) for p in perms] if isinstance(perms, list) else []


def _currencies(c: XAdsClient, aid: str) -> List[str]:
    rows = c.get_all(f"/{VERSION}/accounts/{aid}/funding_instruments", {"count": "1000"})
    return sorted({str(r.get("currency")) for r in rows if r.get("currency")})


def _account_row(a: dict) -> dict:
    status = a.get("approval_status")
    return {"ID": a.get("id"), "名前": a.get("name") or "", "時間帯": a.get("timezone") or "",
            "時間帯の切り替え（UTC）": a.get("timezone_switch_at") or "",
            "承認の状態": APPROVAL_JA.get(status, f"不明（{status}）") if status else "返らなかった",
            "削除": "削除済み" if a.get("deleted") else "いいえ"}


def _role_note(roles: List[str]) -> Optional[str]:
    if set(roles) & WRITE_ROLES:
        return ("このトークンの利用者は書き込める役割を持つ。道具は GET だけを呼ぶが、X の側でも読むだけにするなら、"
                "その広告アカウントで Campaign analyst の役割のユーザーのトークンに替える")
    return None


def list_accounts(client: Optional[XAdsClient] = None) -> dict:
    ids = ALLOW.ids()
    if not ids:
        raise ValueError(ALLOW.empty_message())
    c = _client(client)
    rows = []
    for aid in ids:
        try:
            a = _account(c, aid)
            row = _account_row(a)
            cur = _currencies(c, aid)
            row["通貨"] = "・".join(cur) if cur else "支払い方法が返らなかった"
            roles = _roles(c, aid)
            row["役割"] = [ROLE_JA.get(r, r) for r in roles] or "返らなかった"
            note = _role_note(roles)
            notes = [note] if note else []
            notes += [f"通貨は {x}。金額は円ではなく {x} のまま（換算していない）" for x in cur if x != "JPY"]
            if notes:
                row["注意"] = notes
        except XAdsError as ex:
            row = {"ID": aid, "読めない理由": str(ex)}
        rows.append(row)
    return {"対象アカウント": f"X の広告の許可リストの {len(ids)} 件", "期間": "指定なし（いまの設定）", "単位": "広告アカウント",
            "アカウント": rows, "呼び出しの上限": _limits(c)}


# ---------------- 期間と時間帯 ----------------

def _check_period(start: str, end: str) -> int:
    from .. import gaql

    gaql.validate_period(start, end)
    days = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
    if days > MAX_DAYS:
        raise ValueError(f"期間は {MAX_DAYS} 日まで（同期の統計で読むこの道具の上限。長い期間は非同期の統計が要り、作っていない）。"
                         f"受け取った期間は {days} 日")
    return days


def _offset(tz_name: str, now: float) -> timedelta:
    """広告アカウントの時間帯の「今日の」オフセット（公式の決まり）。"""
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    try:
        tz = ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError):
        raise XAdsError(f"広告アカウントの時間帯が読めない（{tz_name!r}）") from None
    return datetime.fromtimestamp(now, tz).utcoffset() or timedelta(0)


def _midnight(d: date, off: timedelta) -> str:
    """その日の 0 時（広告アカウントの時間帯）。オフセットがちょうどの時なら UTC（Z）で、半端なら +HHMM で書く。"""
    secs = int(off.total_seconds())
    if secs % 3600 == 0:
        return (datetime(d.year, d.month, d.day) - off).strftime("%Y-%m-%dT%H:%M:%SZ")
    sign = "+" if secs >= 0 else "-"
    h, m = divmod(abs(secs) // 60, 60)
    return f"{d.isoformat()}T00:00:00{sign}{h:02d}{m:02d}"


def _windows(start: str, end: str, off: timedelta) -> List[Tuple[date, int, str, str]]:
    """7 日ずつに分ける。返り値は（窓の初日・日数・start_time・end_time）。end_time は含まないので、終わりの翌日の 0 時。"""
    s, e = date.fromisoformat(start), date.fromisoformat(end)
    out = []
    while s <= e:
        last = min(e, s + timedelta(days=WINDOW_DAYS - 1))
        n = (last - s).days + 1
        out.append((s, n, _midnight(s, off), _midnight(last + timedelta(days=1), off)))
        s = last + timedelta(days=1)
    return out


# ---------------- 対象と名前 ----------------

def _check_level(level: str) -> str:
    key = str(level or "").strip().lower()
    key = {"キャンペーン": "campaign", "広告グループ": "line_item", "lineitem": "line_item", "line-item": "line_item",
           "ad_group": "line_item", "adgroup": "line_item", "広告": "promoted_tweet", "ad": "promoted_tweet",
           "promotedtweet": "promoted_tweet"}.get(key, key)
    if key not in LEVELS:
        raise ValueError(f"level は {' / '.join(LEVELS)} のどれか（受け取った値: {level!r}）")
    return key


def _check_placements(placements) -> Tuple[str, ...]:
    if placements in (None, ""):
        return ("ALL_ON_TWITTER",)
    if isinstance(placements, str):
        if placements.strip().lower() == "all":
            return PLACEMENTS
        items = [x for x in re.split(r"[,\s、]+", placements) if x]
    else:
        items = list(placements)
    out = []
    for x in items:
        v = str(x).strip().upper()
        if v not in PLACEMENTS:
            raise ValueError(f"placements は {' / '.join(PLACEMENTS)} か all（受け取った値: {x!r}）")
        out.append(v)
    return tuple(dict.fromkeys(out))


def _active_ids(c: XAdsClient, aid: str, level: str, start_iso: str, end_iso: str) -> List[str]:
    data = c.get(f"/{VERSION}/stats/accounts/{aid}/active_entities",
                 {"entity": ENTITY[level], "start_time": start_iso, "end_time": end_iso}).get("data") or []
    ids = []
    for r in data if isinstance(data, list) else []:
        try:
            ids.append(normalize_account_id(r.get("entity_id", "")))
        except ValueError:
            continue
    return list(dict.fromkeys(ids))


def _chunks(xs: Sequence[str], n: int) -> List[List[str]]:
    return [list(xs[i:i + n]) for i in range(0, len(xs), n)]


def _by_id(c: XAdsClient, aid: str, kind: str, ids_key: str, ids: Sequence[str]) -> Dict[str, dict]:
    out: Dict[str, dict] = {}
    for chunk in _chunks(list(dict.fromkeys(i for i in ids if i)), LIST_IDS_MAX):
        rows = c.get_all(f"/{VERSION}/accounts/{aid}/{kind}",
                         {ids_key: ",".join(chunk), "count": "1000", "with_deleted": "true"})
        out.update({str(r.get("id")): r for r in rows if r.get("id")})
    return out


def _status(r: dict) -> Optional[str]:
    if not r:
        return None
    if r.get("deleted"):
        return "削除"
    st = r.get("entity_status")
    return STATUS_JA.get(st, st) if st else None


def _names(c: XAdsClient, aid: str, level: str, ids: List[str]) -> Dict[str, dict]:
    """対象の ID から、キャンペーン・広告グループの名前と状態と通貨を引く（広告にはポストの ID だけがある）。"""
    tweets: Dict[str, dict] = {}
    items: Dict[str, dict] = {}
    if level == "promoted_tweet":
        tweets = _by_id(c, aid, "promoted_tweets", "promoted_tweet_ids", ids)
        items = _by_id(c, aid, "line_items", "line_item_ids", [str(t.get("line_item_id") or "") for t in tweets.values()])
    elif level == "line_item":
        items = _by_id(c, aid, "line_items", "line_item_ids", ids)
    camp_ids = ids if level == "campaign" else [str(li.get("campaign_id") or "") for li in items.values()]
    camps = _by_id(c, aid, "campaigns", "campaign_ids", camp_ids)
    out: Dict[str, dict] = {}
    for i in ids:
        t = tweets.get(i, {})
        li = items.get(i if level == "line_item" else str(t.get("line_item_id") or ""), {})
        cp = camps.get(i if level == "campaign" else str(li.get("campaign_id") or ""), {})
        own = {"campaign": cp, "line_item": li, "promoted_tweet": t}[level]
        meta = {"キャンペーン": cp.get("name"), "キャンペーン ID": cp.get("id") or (i if level == "campaign" else li.get("campaign_id"))}
        if level in ("line_item", "promoted_tweet"):
            meta.update({"広告グループ": li.get("name"), "広告グループ ID": li.get("id") or (i if level == "line_item" else t.get("line_item_id")),
                         "目的": li.get("objective")})
        if level == "promoted_tweet":
            meta.update({"広告 ID": i, "ポスト ID": t.get("tweet_id")})
        meta["状態"] = _status(own)
        meta["_currency"] = li.get("currency") or cp.get("currency") or ""
        out[i] = meta
    return out


# ---------------- 統計 ----------------

def _conv_count(v) -> Tuple[List[float], bool]:
    """WEB_CONVERSION の 1 つの指標の JSON から件数の配列を取る（形は公式に記載が無い）。読めなければ（[], False）。"""
    if v is None:
        return [], True
    if isinstance(v, dict):
        m = v.get("metric")
        if m is None and all(x is None for x in v.values()):
            return [], True
        if isinstance(m, list):
            return [float(x or 0) for x in m], True
        return [], False
    if isinstance(v, list):
        return [float(x or 0) for x in v], True
    return [], False


def _empty() -> Dict[str, float]:
    m = {k: 0.0 for k in COUNT_METRICS}
    m.update({"conversions": 0.0, "conversion_purchases_n": 0.0, "_unread": 0.0})
    return m


def _add_metrics(acc: Dict[Tuple[str, Optional[str]], Dict[str, float]], eid: str, metrics: dict,
                 first_day: date, daily: bool) -> None:
    def slot(i: int) -> Dict[str, float]:
        key = (eid, (first_day + timedelta(days=i)).isoformat() if daily else None)
        return acc.setdefault(key, _empty())

    for name in COUNT_METRICS:
        vals = metrics.get(name)
        if isinstance(vals, list):
            for i, v in enumerate(vals):
                slot(i)[name] += float(v or 0)
    for name in CONVERSION_METRICS:
        if name not in metrics:
            continue
        vals, ok = _conv_count(metrics.get(name))
        if not ok:
            slot(0)["_unread"] += 1
            continue
        for i, v in enumerate(vals):
            slot(i)["conversions"] += v
            if name == "conversion_purchases":
                slot(i)["conversion_purchases_n"] += v


def _collect(c: XAdsClient, aid: str, start: str, end: str, level: str, daily: bool,
             placements: Tuple[str, ...]):
    a = _account(c, aid)
    tz = a.get("timezone") or ""
    off = _offset(tz, c.now())
    wins = _windows(start, end, off)
    whole_start, whole_end = wins[0][2], wins[-1][3]
    ids = _active_ids(c, aid, level, whole_start, whole_end)
    if not ids:
        return a, wins, {}, {}
    planned = math.ceil(len(ids) / ENTITY_IDS_MAX) * len(wins) * len(placements) * len(METRIC_GROUPS)
    if planned > MAX_STATS_CALLS:
        raise ValueError(f"同期の統計を呼ぶ回数が多すぎる（見込み {planned} 回。この道具の上限は {MAX_STATS_CALLS} 回、"
                         f"公式の上限は 250 回/15 分）。期間を短くするか、単位を上げるか、placements を減らす（統計はまだ呼んでいない）")
    names = _names(c, aid, level, ids)
    acc: Dict[Tuple[str, Optional[str]], Dict[str, float]] = {}
    for chunk in _chunks(ids, ENTITY_IDS_MAX):
        for first_day, n_days, s_iso, e_iso in wins:
            for pl in placements:
                for groups in METRIC_GROUPS:
                    data = c.get(f"/{VERSION}/stats/accounts/{aid}", {
                        "entity": ENTITY[level], "entity_ids": ",".join(chunk), "start_time": s_iso, "end_time": e_iso,
                        "granularity": "DAY" if daily else "TOTAL", "metric_groups": ",".join(groups), "placement": pl,
                    }).get("data") or []
                    for item in data if isinstance(data, list) else []:
                        eid = str(item.get("id") or "")
                        for idd in item.get("id_data") or []:
                            if isinstance(idd, dict) and isinstance(idd.get("metrics"), dict):
                                _add_metrics(acc, eid, idd["metrics"], first_day, daily)
    return a, wins, names, acc


def _money(micro: float, currency: str) -> Optional[float]:
    v = micro / 1_000_000
    if currency in NO_DECIMAL:
        return round(v)
    return round(v, 3 if currency in THREE_DECIMALS else 2)


def _unit_money(v: float, currency: str) -> float:
    return round(v) if currency in NO_DECIMAL else round(v, 3 if currency in THREE_DECIMALS else 2)


def _derive(m: Dict[str, float], currency: str) -> dict:
    imp, clk, url = m["impressions"], m["clicks"], m["url_clicks"]
    spend = m["billed_charge_local_micro"] / 1_000_000
    conv = m["conversions"]
    pct2 = lambda a, b: round(a / b * 100, 2) if b else None  # noqa: E731
    per = lambda b: _unit_money(spend / b, currency) if b else None  # noqa: E731
    return {
        "表示": int(imp), "エンゲージメント": int(m["engagements"]), "クリック（全部）": int(clk), "リンクのクリック": int(url),
        "CTR（%）": pct2(clk, imp), "リンクの CTR（%）": pct2(url, imp),
        "CPC": per(clk), "リンクの CPC": per(url),
        "CPM": _unit_money(spend / imp * 1000, currency) if imp else None,
        "費用": _money(m["billed_charge_local_micro"], currency),
        "コンバージョン": int(conv), "CVR（%）": pct2(conv, url), "表示あたりの CVR（%）": pct2(conv, imp),
        "CPA": per(conv), "購入": int(m["conversion_purchases_n"]), "通貨": currency or None,
    }


def _sum(ms: Iterable[Dict[str, float]]) -> Dict[str, float]:
    out = _empty()
    for m in ms:
        for k in out:
            out[k] += m.get(k, 0.0)
    return out


def _rows(names: Dict[str, dict], acc, level: str, daily: bool, fallback_currency: str):
    rows, raws = [], []
    for (eid, day), m in acc.items():
        meta = dict(names.get(eid) or {"キャンペーン ID" if level == "campaign" else "広告 ID": eid})
        cur = meta.pop("_currency", "") or fallback_currency
        r = {"日付": day} if daily else {}
        r.update(meta)
        r.update(_derive(m, cur))
        rows.append(r)
        raws.append((r, m, cur))
    return rows, raws


def _totals(raws, unread: bool) -> dict:
    curs = {cur for _, _, cur in raws}
    if len(curs) > 1:
        return {"注意": f"通貨が混じる（{'・'.join(sorted(curs))}）ので、金額を足していない"}
    cur = next(iter(curs), "")
    t = _derive(_sum(m for _, m, _ in raws), cur)
    if unread:
        t["コンバージョン"] = "足さない（成果の JSON の形が読めなかった行がある）"
        for k in ("CVR（%）", "表示あたりの CVR（%）", "CPA"):
            t[k] = None
    return t


def _head(aid: str, a: dict, start: str, end: str, unit: str) -> dict:
    tz = a.get("timezone") or "広告アカウントの時間帯"
    return {"対象アカウント": f"X の広告 {aid}（{a.get('name') or '名前なし'}）",
            "期間": f"{start}〜{end}（{tz} の日付。両端を含む。API の end_time は含まないので、終わりの翌日の 0 時を渡した）",
            "単位": unit}


def _notes(a: dict, start: str, end: str, placements: Tuple[str, ...], currencies: List[str], unread: bool) -> dict:
    out = dict(NOTES)
    out["置き場所"] = (f"placement は {'・'.join(placements)} を読んで足した。"
                    + ("" if len(placements) == len(PLACEMENTS) else
                       "管理画面の数字と合わせるには、SPOTLIGHT と TREND も足す（placements='all'。呼ぶ回数は 3 倍）"))
    out["時間帯"] = ("日の区切りは広告アカウントの時間帯。API の決まりで今日のオフセットを使うので、夏時間の切り替えをまたぐ期間は 1 時間ずれうる")
    sw = str(a.get("timezone_switch_at") or "")[:10]
    if sw and start <= sw <= end:
        out["時間帯の切り替え"] = f"{sw} に広告アカウントの時間帯が切り替わっている。その日の集計には穴があく（公式の注記）"
    other = [x for x in currencies if x and x != "JPY"]
    if other:
        out["通貨"] = f"通貨は {'・'.join(other)}。金額は円ではなくその通貨のまま（換算していない）"
    if unread:
        out["成果の形"] = "成果の指標の JSON の形が読めなかった行がある（metric の配列が無い）。0 にせず、合計に足していない"
    return out


def _prepare(account_id: str, start: str, end: str, level: str, placements):
    aid = ALLOW.require(account_id)  # 許可リストの外は、ここで API を呼ぶ前に断る
    _check_period(start, end)
    return aid, _check_level(level), _check_placements(placements)


def performance(account_id: str, start: str, end: str, level: str = "campaign", top_n: int = 20,
                placements="ALL_ON_TWITTER", client: Optional[XAdsClient] = None, out_dir: Optional[Path] = None) -> dict:
    from .. import convert
    from ..config import out_dir as _out

    aid, level, pls = _prepare(account_id, start, end, level, placements)
    top_n = convert.clamp_top_n(top_n, 20, 100)
    c = _client(client)
    a, wins, names, acc = _collect(c, aid, start, end, level, False, pls)
    rows, raws = _rows(names, acc, level, False, "")
    order = sorted(range(len(rows)), key=lambda i: -(raws[i][1]["billed_charge_local_micro"]))
    rows = [rows[i] for i in order]
    unread = any(m["_unread"] for _, m, _ in raws)
    currencies = sorted({cur for _, _, cur in raws if cur})
    out = {**_head(aid, a, start, end, f"{LEVEL_JA[level]} 1 つごとの期間合計。金額は {'・'.join(currencies) or '通貨不明'}"),
           "件数": {"行": len(rows), "表示した行": min(top_n, len(rows)), "期間の分け方": f"{len(wins)} 回（同期の統計は 7 日まで）"},
           "合計": _totals(raws, unread) if rows else "この期間に配信が無い（active_entities に対象が無い）"}
    out["行"] = rows[:top_n] if rows else "まだ無い（この期間に配信が無い）"
    if len(rows) > top_n:
        path = (out_dir or _out()) / f"x_performance_{aid}_{level}_{start}_{end}.csv"
        out["全件の CSV"] = convert.write_csv(path, rows)
    out["注記"] = _notes(a, start, end, pls, currencies, unread)
    out["呼び出しの上限"] = _limits(c)
    return out


def daily(account_id: str, start: str, end: str, level: str = "campaign", placements="ALL_ON_TWITTER",
          client: Optional[XAdsClient] = None, out_dir: Optional[Path] = None) -> dict:
    from .. import convert
    from ..config import out_dir as _out

    aid, level, pls = _prepare(account_id, start, end, level, placements)
    c = _client(client)
    a, wins, names, acc = _collect(c, aid, start, end, level, True, pls)
    rows, raws = _rows(names, acc, level, True, "")
    order = sorted(range(len(rows)), key=lambda i: (rows[i]["日付"] or "", -raws[i][1]["billed_charge_local_micro"]))
    rows, raws = [rows[i] for i in order], [raws[i] for i in order]
    by_day: Dict[str, list] = {}
    for r, m, cur in raws:
        by_day.setdefault(r["日付"] or "", []).append((r, m, cur))
    unread = any(m["_unread"] for _, m, _ in raws)
    days = [{"日付": d, **_totals(rs, any(m["_unread"] for _, m, _ in rs))} for d, rs in sorted(by_day.items())]
    currencies = sorted({cur for _, _, cur in raws if cur})
    out = {**_head(aid, a, start, end, f"1 日 × {LEVEL_JA[level]} 1 つごと。下の表は 1 日ごとの合計。金額は {'・'.join(currencies) or '通貨不明'}"),
           "件数": {"行": len(rows), "日": len(days), "期間の分け方": f"{len(wins)} 回（同期の統計は 7 日まで）"}}
    out["日別の合計"] = days or "まだ無い（この期間に配信が無い）"
    if rows:
        path = (out_dir or _out()) / f"x_daily_{aid}_{level}_{start}_{end}.csv"
        out["全件の CSV"] = convert.write_csv(path, rows)
    out["注記"] = _notes(a, start, end, pls, currencies, unread)
    out["呼び出しの上限"] = _limits(c)
    return out


# ---------------- 接続の確かめ ----------------

def _key_step(creds) -> dict:
    """鍵の方式とスコープの注記（中身は出さない。スコープの名前は秘密ではないので出す）。"""
    if not isinstance(creds, OAuth2Credentials):
        return {"段": "3. 鍵のファイルの中身", "結果": "よい", "方式": "OAuth 1.0a", "項目": "4 つの値がある（中身は表示しない）",
                "注記": ["OAuth 1.0a には読むだけの区分が無い（Ads API の申し込みの区分は読み書き）。道具は GET だけを呼ぶが、"
                         "鍵の側でも読むだけにするなら、OAuth 2.0 のスコープ ads.read と offline.access だけのトークンに替える（勧める）",
                         "X は OAuth 1.0a の利用者の認証を終える。アプリは 2027-01-31 までに OAuth 2.0 へ移り、その後は 1.0a の署名は通らない"
                         "（公式の移行の頁）"]}
    have = [k for k, v in (("access_token", creds.access_token), ("refresh_token", creds.refresh_token),
                           ("client_id", creds.client_id), ("client_secret", creds.client_secret)) if v]
    step = {"段": "3. 鍵のファイルの中身", "結果": "よい", "方式": "OAuth 2.0（Bearer）",
            "項目": "・".join(have) + " がある（中身は表示しない）"}
    notes = []
    if creds.scope:
        step["スコープ"] = " ".join(creds.scope)
        if "ads.write" in creds.scope:
            step["結果"] = "注意（止めない）"
            notes.append("スコープに ads.write がある（書き込みもできるトークン）。道具は GET だけを呼ぶが、鍵の側でも読むだけにするなら、"
                         "ads.read と offline.access だけでトークンを取り直す")
        elif "ads.read" in creds.scope:
            notes.append("スコープは ads.read で、ads.write が無い。鍵の側でも読むだけ")
        else:
            step["結果"] = "直す"
            notes.append("スコープに ads.read が無い。ads.read と offline.access でトークンを取り直す")
        if "offline.access" not in creds.scope:
            notes.append("スコープに offline.access が無いので、アクセストークンは約 2 時間で切れて作り直せない")
    else:
        step["スコープ"] = "鍵のファイルに scope が無いので分からない（作り直したときに X が返した scope を書き足す）"
    if not creds.can_refresh():
        notes.append("refresh_token と client_id がそろっていないので、アクセストークン（2 時間）が切れたら作り直せない")
    if creds.expires_at is not None:
        step["アクセストークンの期限（UTC）"] = datetime.fromtimestamp(creds.expires_at, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    notes.append("更新トークンは約 6 か月で 1 回限り。別の道具（公式の X Ads MCP など）で同じアプリにサインインすると、"
                 "この道具のトークンは取り消される。この道具専用のアプリにする")
    step["注記"] = notes
    return step


def check(client: Optional[XAdsClient] = None) -> dict:
    """check_connection の X の広告の部分。鍵のファイル → 許可リスト → 鍵の中身（方式とスコープ） → 許可リストの各アカウント、の順に見る。"""
    steps: List[dict] = []
    stop = not_ready(SECRET, ALLOW, steps, SETUP, "X の広告")
    if stop:
        return stop
    try:
        creds = read_credentials()
    except XAdsError as ex:
        steps.append({"段": "3. 鍵のファイルの中身", "結果": "直す", "理由": str(ex)})
        return {"段": steps, "結論": "X の広告の鍵のファイルの形が違う。段の理由を見る。"}
    key_step = _key_step(creds)
    steps.append(key_step)
    c = _client(client)
    good, bad = [], []
    for aid in ALLOW.ids():
        try:
            row = _account_row(_account(c, aid))
            roles = _roles(c, aid)
            row["役割"] = [ROLE_JA.get(r, r) for r in roles] or "返らなかった"
            note = _role_note(roles)
            if note:
                row["注意"] = note
            good.append(row)
        except XAdsError as ex:
            bad.append({"ID": aid, "理由": str(ex)})
    if isinstance(creds, OAuth2Credentials):  # 作り直しで X が返したスコープを書き足していれば、それを見せる
        try:
            after = read_credentials()
        except XAdsError:
            after = creds
        if isinstance(after, OAuth2Credentials) and (after.scope, after.expires_at) != (creds.scope, creds.expires_at):
            key_step.update(_key_step(after))
    steps.append({"段": "4. 許可リストのアカウント", "結果": "よい" if good and not bad else ("直す" if not good else "注意（止めない）"),
                  **({"読めた": good} if good else {}), **({"読めなかった": bad} if bad else {})})
    if not good:
        return {"段": steps, "結論": "X の広告の API を読めなかった。段の理由を見る。", "呼び出しの上限": _limits(c)}
    return {"段": steps, "結論": "X の広告もつながった。許可リストのアカウントを読める。", "呼び出しの上限": _limits(c)}


def discover(client: Optional[XAdsClient] = None) -> List[dict]:
    """このトークンで読める広告アカウントの一覧（端末の connect check だけで使う。AI の道具からは呼ばない）。
    GET /12/accounts は ID の無い読み取りで 5 回/15 分なので、何度も動かさない。"""
    c = _client(client)
    rows = c.get_all(f"/{VERSION}/accounts", {"count": "1000"})
    out = []
    for r in rows:
        try:
            aid = normalize_account_id(r.get("id", ""))
        except ValueError:
            continue
        status = r.get("approval_status")
        state = "削除" if r.get("deleted") else ("有効" if status == "ACCEPTED" else f"承認の状態 {status}")
        out.append({"ID": aid, "表示 ID": aid, "名前": r.get("name") or "", "通貨": "-", "状態": state})
    return out


CONNECTOR = register(Connector(
    name="x", label="X の広告", secret=SECRET, allowlist=ALLOW, setup=SETUP,
    check=check, discover=discover,
    verified="本物のアカウントでは未確認（公式の仕様と模擬の応答のテストで作った）",
    tools=("x_list_accounts", "x_get_performance", "x_get_daily"),
))
