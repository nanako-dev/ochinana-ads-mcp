"""TikTok 広告（TikTok API for Business の Marketing API v1.3）を読むだけの部品（2026-11-30）。

守り（Google・Meta・ChatGPT と同じ考え。部品は connectors/base.py の Secret・Allowlist・GetClient・Connector）:
- 呼ぶのは GET だけ。呼んでよい道は GET /advertiser/info/ と GET /report/integrated/get/ の 2 つに絞る
  （PATH_PATTERN。末尾の / まで決まった形。ほかの道は組み立てる前に断る）。書き込みを送る関数は無い（テストで確かめる）。
  読み取りに POST が要る端点は使わない（同期レポートは公式に GET）。
- 鍵（広告主が開発者アプリを承認したあとに /oauth2/access_token/ で受け取る長期アクセストークン）は、
  環境変数 ADS_TIKTOK_TOKEN_FILE が指すファイルに本人が置く。呼ぶ直前にだけ読み、Access-Token ヘッダーで送る。
  返り値・例外の文・CSV・URL には出さない。アプリの secret・app_id・auth_code も URL に付けない（組み立てる前に断る）。
- 読んでよい広告アカウント（advertiser_id）は環境変数 ADS_ALLOWED_TIKTOK_ADVERTISER_IDS（数字のカンマ区切り）。
  リストに無い ID は API を呼ぶ前に断る。ID はコードに書かない。
- 広告アカウントの詳細（/advertiser/info/）で取る項目は、ID・名前・通貨・タイムゾーン・状態だけに絞る
  （メール・電話・住所・許認可の番号などの項目は頼まない）。

公式で確かめたこと（2026-11-30。business-api.tiktok.com/portal/docs の本文を、アプリ内のブラウザで開いて読んだ）:
- 誰が使えるか（register-as-a-developer/v1.3）: 開発者の登録は会社のドメインのメールと会社のサイトが要る。
  「個人のアカウントや個人の開発者はいまは受け付けられない」と明記。種別は Technology Company・Direct Advertiser・Agency。
  登録の審査の結果は 3 営業日で知らせる。
- アプリの審査（create-a-developer-app/v1.3）: 登録が承認されてからアプリを作る。使う権限（Scope of permission）を選ぶ。
  審査は 2〜3 営業日。1 人の開発者でアプリは 5 つまで。リダイレクト URL は 10 個まで（localhost も可）。
  権限を足すとき（app-permissions/v1.3）も審査で 2〜3 営業日。
- 認証（marketing-api-authorization/v1.3・marketing-api-authentication/v1.3・generic-authentication/v1.3）:
  広告主が「広告主の承認 URL」を開き、権限を見て規約に同意し、メールの確認コードで本人確認 → リダイレクト URL に auth_code。
  auth_code は 1 時間・1 回だけ有効。auth_code と app_id・secret で /oauth2/access_token/ を呼ぶと長期アクセストークン。
  応答に access_token・advertiser_ids（このトークンで触れる広告アカウント）・scope（権限の番号）が入る。
  長期アクセストークンは期限なし。広告主が承認を取り消すか /oauth2/revoke_token/ で無効になる。
  使える端点は、アプリで申し込んだ権限ではなく、広告主が認めた権限で決まる。
- 読むだけの権限を選べるか（permission-scope/v1.3）: 権限は 3 段。「Read Ad Account Information」（100。/advertiser/info/ と
  /oauth2/advertiser/get/）と「Reporting > Consolidated Report」（44。/report/integrated/get/ を含む）だけを選べば、
  キャンペーンなどを作る・変える権限（201・211・221 など）は付かない。ただし 44 には非同期レポートの作成・レポートの配信の
  登録（/report/subscription/subscribe/ など）も入る。広告そのものは変えないが、純粋な読み取りだけの権限ではない。
- 広告主の一覧（get-authorized-ad-accounts/v1.3）: GET /oauth2/advertiser/get/ は app_id と secret を URL の引数で送る仕様。
  鍵を URL に付けないこの道具の守りに合わないので使わない（判断待ち）。代わりに、トークンを受け取ったときの advertiser_ids を
  鍵のファイルの JSON に一緒に置いてもらい、端末の一覧（discover）はそれを /advertiser/info/ に渡して名前と通貨を読む。
- 広告アカウントの詳細（get-ad-account-details/v1.3）: GET /open_api/v1.3/advertiser/info/。advertiser_ids（string[]）と
  fields（string[]）。応答は data.list[] に advertiser_id・name・currency（ISO 4217）・timezone・display_timezone・status など。
- 同期レポート（run-a-synchronous-report/v1.3）: GET /open_api/v1.3/report/integrated/get/。引数は advertiser_id・
  report_type（BASIC）・data_level（AUCTION_ADVERTISER / AUCTION_CAMPAIGN / AUCTION_ADGROUP / AUCTION_AD）・dimensions（string[]）・
  metrics（string[]。省くと spend と impressions だけ）・start_date・end_date（YYYY-MM-DD、両端を含む、広告アカウントの時間帯）・
  page（既定 1）・page_size（1〜1,000、既定 10）。stat_time_day を含むと期間は 30 日まで、含まないと 365 日まで。
  応答は data.list[] の dimensions・metrics（値はどれも文字列）と data.page_info（page・page_size・total_number・total_page）。
  広告 2 万件を超えると上位 2 万件だけ返り、X-Tt-Ads-Throttle ヘッダーで知らせる。削除したものは既定の絞り込み
  （STATUS_NOT_DELETE）で入らない。管理画面から落とした表は非同期レポートと同じ数え方で、同期レポートとは合わないことがある。
- 指標の名前（basic-reports-supported-metrics/v1.3）: spend（費用）・impressions・clicks（遷移先へのクリック）・ctr・cpc・cpm・
  reach・frequency・conversion（選んだ最適化のイベントの数）・cost_per_conversion。属性の campaign_name・adgroup_name・ad_name・
  advertiser_name・currency は ID の次元のときだけ有効。意味の無い値は - で返る。
- 上限（rate-limits/v1.3）: アプリごと・端点ごとに Basic 10 回/秒・600 回/分・864,000 回/日（Advanced 20・Premium 30・Ultimate 50 回/秒）。
  既定は Basic。超えると code 40100。毎分の上限なら 5 分待つ、毎日の上限なら翌日（UTC 0 時に戻る）。
  広告主ごとの上限に当たると 40133。
- エラーの形（return-codes-appendix/v1.3）: HTTP 200 でも、本文の code が 0 以外なら失敗（code・message・request_id）。
  0 は成功、20001 は一部成功。40001・40125 は権限、40002 は引数、40100・40016・40133 は上限、40102・40104・40105 は
  トークン、40106・40119 はトークンと広告主が合わない、40300・40301 は広告主が無い、5xxxx は TikTok 側、60001 は保守中。
- 遅れ（data-latency-for-reports/v1.3）: 基本レポートの費用・表示・クリック・成果はふつう 30 分（まれに 2 時間以上）。
  reach・frequency などの人数の指標は 16 時間。実時間のデータは翌日に直り、毎日 12:00（UTC）に直しが走るので、その後に取るのがよい。
- 通貨の精度（currency-specific-precision/v1.3）: JPY は 1、USD は 0.01。
- 版（timelines/v1.3・changelog/v2.0）: v1.3 は「終わりは未定」。2026-10-23 にレポートの v2.0 が出た
  （基本・オーディエンス・DSA が 1 つの Ad Report にまとまる、名前が単数形にそろう）。v2.0 にはまだ /advertiser/info/ が無いので、
  この部品は v1.3 で作った（移るかは判断待ち）。

未確認（本文に記載が無いか、読み切れなかった。本物のアカウントで確かめる）:
- 費用（API の利用料）。公式の本文に料金の記載は見つからなかった（第三者の記事は無料と書くが、公式ではない）。
- ctr・cpc・cpm の値の形（ctr が 1.23 ＝ 1.23% か 0.0123 か）。本文は「Percentage」とだけ書く。
  だからこの部品は API の ctr・cpc・cpm・cost_per_conversion を使わず、表示・クリック・費用・コンバージョンから計算する。
- /advertiser/info/ の advertiser_ids に一度に渡せる数の上限。
- 広告アカウントの status の値の一覧（STATUS_ENABLE は例にある。ほかは値のまま返す）。
- 短期のアクセストークン（/oauth/token/ で更新する型）の期限と使い分け。目次にはあるが本文は読んでいない。
- 上限の残りを知らせるヘッダー（X-Tt-Ads-Throttle のほかにあるか）。
- 本物の応答の文字列の数（"1079"）や "-" の混じり方。模擬の応答は公式の例の形にそろえた。
"""
from __future__ import annotations

import json
import os
import re
import time
from datetime import date
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from .base import (FORBIDDEN_PARAMS, Allowlist, Connector, ConnectorError, Fetch, GetClient, Secret, http_get,
                   not_ready, register, scrub)

ENV_TOKEN_FILE = "ADS_TIKTOK_TOKEN_FILE"
ENV_ALLOWED = "ADS_ALLOWED_TIKTOK_ADVERTISER_IDS"
BASE = "https://business-api.tiktok.com/open_api/v1.3"
# 呼んでよい道はこの 2 つだけ（GET）。末尾の / まで決まった形。ほかの道は URL を組み立てる前に断る
PATH_PATTERN = r"/advertiser/info/|/report/integrated/get/"
# 鍵・アプリの秘密を URL に付けない（共通の守りに、TikTok のアプリの secret などを足す）
EXTRA_FORBIDDEN = ("secret", "app_id", "auth_code", "access-token")

LEVELS = ("advertiser", "campaign", "adgroup", "ad")
LEVEL_JA = {"advertiser": "広告アカウント", "campaign": "キャンペーン", "adgroup": "広告グループ", "ad": "広告"}
DATA_LEVEL = {"advertiser": "AUCTION_ADVERTISER", "campaign": "AUCTION_CAMPAIGN", "adgroup": "AUCTION_ADGROUP", "ad": "AUCTION_AD"}
ID_DIM = {"advertiser": "advertiser_id", "campaign": "campaign_id", "adgroup": "adgroup_id", "ad": "ad_id"}
NAME_METRICS = {"advertiser": ["advertiser_name"], "campaign": ["campaign_name"],
                "adgroup": ["campaign_name", "adgroup_name"], "ad": ["campaign_name", "adgroup_name", "ad_name"]}
# 数の指標。率・単価は API の値を使わず、この道具が数から計算する（値の形が未確認のため）
COUNT_METRICS = ["spend", "impressions", "clicks", "conversion", "reach"]
ACCOUNT_FIELDS = ["advertiser_id", "name", "currency", "timezone", "display_timezone", "status"]
ACCOUNT_STATUS_JA = {"STATUS_ENABLE": "有効"}
PAGE_SIZE = 1000    # 同期レポートの 1 ページの最大
MAX_PAGES = 50
MAX_DAYS = 365      # 日の次元を含まないとき
MAX_DAYS_DAILY = 30  # stat_time_day を含むとき

LIMITS_OFFICIAL = "アプリごと・端点ごとに Basic 10 回/秒・600 回/分・864,000 回/日（既定は Basic）"

NOTES = {
    "コンバージョン": "「コンバージョン」は API の conversion。広告グループで選んだ最適化のイベントの数で、"
                    "広告グループごとにイベントが違うことがある。違うイベントを足した合計は、種類の違うものの合計になる",
    "計算": "CTR・CPC・CPM・CPA は、表示・クリック・費用・コンバージョンからこの道具が計算した（API の ctr などの値の形が公式で読み切れないため）",
    "クリック": "クリックは API の clicks（遷移先へのクリック）。いいね・シェアなどを含むクリック（すべて）は入れていない",
    "リーチ": "リーチは人数なので足さない（合計の行に入れない）。人数の指標は 16 時間ほど遅れる",
    "遅れ": "費用・表示・クリック・コンバージョンはふつう 30 分（まれに 2 時間以上）遅れ、翌日に直る。毎日 12:00（UTC）の直しの後に取るのがよい",
    "金額": "金額は広告アカウントの通貨のまま（換算していない）。JPY は 1 円単位",
    "削除したもの": "削除したキャンペーン・広告グループ・広告は、API の既定の絞り込みで入らない",
    "管理画面との違い": "管理画面から落とした表は非同期レポートと同じ数え方で、この同期レポートとは合わないことがある",
}


class TikTokError(ConnectorError):
    """利用者に見せてよい文だけを持つ（鍵・鍵の入った URL は入れない）。"""


# ---------------- 設定（鍵のファイル・許可リスト） ----------------

def normalize_advertiser_id(v: str) -> str:
    s = str(v or "").strip()
    if not re.fullmatch(r"\d{6,25}", s):
        raise ValueError(f"TikTok の広告アカウント ID（advertiser_id）は数字だけの形（管理画面の広告アカウント ID）。受け取った値: {v!r}")
    return s


SECRET = Secret(ENV_TOKEN_FILE, "TikTok 広告の",
                "TikTok API for Business で、広告主の承認のあと /oauth2/access_token/ で受け取った長期アクセストークンを、"
                "JSON（{\"access_token\": \"…\", \"advertiser_ids\": [\"…\"]}）か 1 行だけで書いたファイルを、"
                "この道具のフォルダの外に作り、chmod 600 にする（アプリの secret は入れない）")
ALLOW = Allowlist(ENV_ALLOWED, "TikTok 広告の", normalize_advertiser_id, "ochinana-ads-connect check --media tiktok")

SETUP = ("①会社として TikTok for Business の開発者に登録する（会社のメールとサイトが要る。個人は不可。審査 3 営業日） "
         "②開発者アプリを作り、権限は「Read Ad Account Information」と「Reporting > Consolidated Report」だけにする（審査 2〜3 営業日） "
         "③広告主として承認 URL を開いて承認し、auth_code で長期アクセストークンを受け取る（期限なし） "
         f"④トークン（と advertiser_ids）を書いたファイルをこの道具のフォルダの外に置き、chmod 600 にして、その場所を {ENV_TOKEN_FILE} に入れる "
         f"⑤許可リスト（{ENV_ALLOWED}）。手順は README の「TikTok 広告を読む」")


def token_file_advertiser_ids() -> List[str]:
    """鍵のファイルが JSON で advertiser_ids を持つときだけ、その ID を返す（端末の一覧だけで使う。トークンの値は返さない）。"""
    path = os.environ.get(ENV_TOKEN_FILE)
    if not path or not Path(path).expanduser().is_file():
        return []
    text = Path(path).expanduser().read_text(encoding="utf-8").strip()
    if not text.startswith("{"):
        return []
    try:
        data = json.loads(text)
    except ValueError:
        raise TikTokError("鍵のファイルの JSON が読めない（中身は表示しない）") from None
    out = []
    for x in data.get("advertiser_ids") or []:
        try:
            out.append(normalize_advertiser_id(x))
        except ValueError:
            continue
    return list(dict.fromkeys(out))


# ---------------- GET だけの呼び出し ----------------

def _normalize_body(status: int, body: bytes) -> bytes:
    """TikTok は HTTP 200 でも本文の code が 0 以外なら失敗。共通の口が読める {"error": {...}} の形にそろえる。
    20001（一部成功）は成功として通し、印（_partial）を付ける。"""
    try:
        data = json.loads(body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        if status >= 400:
            return json.dumps({"error": {"message": ""}}).encode("utf-8")
        return body
    if not isinstance(data, dict):
        return body
    code = data.get("code")
    if code in (0, "0", None) and status < 400:
        return json.dumps({k: v for k, v in data.items() if k != "error"}).encode("utf-8")
    if code in (20001, "20001") and status < 400:
        return json.dumps({**{k: v for k, v in data.items() if k != "error"}, "_partial": True}).encode("utf-8")
    return json.dumps({"error": {"code": code, "message": data.get("message") or "",
                                 "request_id": data.get("request_id") or ""}}).encode("utf-8")


CODE_HINTS = {
    40000: "引数が違う", 40002: "引数が違う。期間（YYYY-MM-DD、日別は 30 日まで、それ以外は 365 日まで）と単位を確かめる",
    40001: "この操作の権限が無い。広告主が認めた権限に「Reporting」と「Read Ad Account Information」があるかを確かめる",
    40125: "開発者アプリにこの権限が無い。アプリの権限（Scope of permission）を確かめる",
    40100: f"呼び出しの上限（{LIMITS_OFFICIAL}）に達した。毎分の上限なら 5 分、毎日の上限なら翌日（UTC 0 時）まで待つ",
    40016: f"呼び出しの上限（{LIMITS_OFFICIAL}）に達した。時間をおいて呼ぶ",
    40133: "広告アカウントごとの上限に達した。1 秒あたりの呼び出しを減らす",
    40102: "アクセストークンの期限が切れている。広告主にもう一度承認してもらい、鍵のファイルを書き換える",
    40104: "アクセストークンが空。鍵のファイルを確かめる",
    40105: "アクセストークンが無効。広告主が承認を取り消したか、トークンが違う。鍵のファイルを確かめる",
    40106: "トークンとこの広告アカウントが合わない。このトークンで承認された広告アカウントかを確かめる",
    40119: "開発者と広告主が同じ会社に属していない。このトークンで承認された広告アカウントかを確かめる",
    40124: "開発者の登録がまだ承認されていない",
    40300: "広告アカウントが無いか削除されている。ID を確かめる", 40301: "広告アカウントが見つからない。ID を確かめる",
    60001: "TikTok 側が保守中。時間をおいて呼ぶ",
}


def explain_error(err: dict, status: int, token: str = "") -> str:
    msg = err.get("message") or ""
    if not isinstance(msg, str):
        msg = json.dumps(msg, ensure_ascii=False)
    msg = scrub(msg, token)[:300]
    code = err.get("code")
    try:
        icode = int(code) if code is not None else None
    except (TypeError, ValueError):
        icode = None
    hint = CODE_HINTS.get(icode) if icode is not None else None
    if not hint and icode is not None and 50000 <= icode < 60000:
        hint = "TikTok 側の失敗。時間をおいて呼ぶ"
    if not hint and status >= 500:
        hint = "TikTok 側の一時的な失敗。時間をおいて呼ぶ"
    if not hint and status == 404:
        hint = "呼ぶ先が見つからない（道の末尾の / やメソッドの違い）"
    rid = scrub(str(err.get("request_id") or ""), token)[:80]
    head = f"TikTok 広告の API のエラー（HTTP {status}" + (f"、code {scrub(str(code), token)[:20]}" if code is not None else "") + "）"
    return (head + (f": {msg}" if msg else "") + (f" 直し方: {hint}" if hint else "")
            + (f"（request_id {rid}。問い合わせのときに伝える）" if rid else ""))


class TikTokClient(GetClient):
    """共通の GetClient に、①本文の code を見てエラーにそろえる ②配列の引数を JSON の文字列で送る
    ③呼んだ回数と X-Tt-Ads-Throttle の知らせを記録する、を足したもの。fetch と sleep はテストで差し替える。"""

    def __init__(self, fetch: Optional[Fetch] = None, sleep: Callable[[float], None] = time.sleep):
        raw = fetch or http_get
        self.calls = 0
        self.throttle_notes: List[str] = []
        self.partial = False

        def _fetch(url: str, headers: Dict[str, str]):
            self.calls += 1
            status, h, body = raw(url, headers)
            note = {k.lower(): v for k, v in (h or {}).items()}.get("x-tt-ads-throttle")
            if note:
                self.throttle_notes.append(str(note)[:300])
            return status, h, _normalize_body(status, body)

        super().__init__(BASE, SECRET, TikTokError, explain=explain_error, fetch=_fetch, sleep=sleep,
                         auth_header=lambda t: {"Access-Token": t}, path_pattern=PATH_PATTERN)

    def url(self, path: str, params: Optional[Dict[str, object]] = None) -> str:
        params = dict(params or {})
        bad = [k for k in params if k.lower() in FORBIDDEN_PARAMS + EXTRA_FORBIDDEN]
        if bad:
            raise ValueError("鍵は URL に付けない（ヘッダーで送る）")
        flat = {k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (list, tuple, dict)) else str(v)) for k, v in params.items()}
        return super().url(path, flat)

    def get(self, path: str, params: Optional[Dict[str, object]] = None) -> dict:
        data = super().get(path, params)  # type: ignore[arg-type]
        if data.pop("_partial", False):
            self.partial = True
        return data

    def report_all(self, params: Dict[str, object]) -> List[dict]:
        """page_info の total_page まで、page を 1 つずつ上げて呼ぶ。"""
        rows: List[dict] = []
        for page in range(1, MAX_PAGES + 1):
            data = (self.get("/report/integrated/get/", {**params, "page": page, "page_size": PAGE_SIZE}).get("data") or {})
            rows += [x for x in (data.get("list") or []) if isinstance(x, dict)]
            info = data.get("page_info") or {}
            try:
                total = int(info.get("total_page") or 1)
            except (TypeError, ValueError):
                total = 1
            if page >= total:
                return rows
        raise TikTokError(f"行が多すぎる（{MAX_PAGES} ページで止めた）。期間を短くするか、単位を上げる")


def make_client(fetch: Optional[Fetch] = None, sleep: Callable[[float], None] = time.sleep) -> TikTokClient:
    return TikTokClient(fetch, sleep)


def _client(client: Optional[TikTokClient]) -> TikTokClient:
    return client or make_client()


def _limits(c: TikTokClient) -> dict:
    out = {"公式の上限": LIMITS_OFFICIAL, "呼んだ回数": c.calls}
    if c.throttle_notes:
        out["TikTok からの知らせ"] = c.throttle_notes[:3]
    if c.partial:
        out["注意"] = "一部成功（code 20001）の応答があった。足りない行があるかもしれない"
    return out


# ---------------- 広告アカウント ----------------

def _accounts(c: TikTokClient, ids: List[str]) -> Dict[str, dict]:
    data = c.get("/advertiser/info/", {"advertiser_ids": list(ids), "fields": ACCOUNT_FIELDS}).get("data") or {}
    out: Dict[str, dict] = {}
    for a in data.get("list") or []:
        if isinstance(a, dict) and a.get("advertiser_id") is not None:
            out[str(a["advertiser_id"])] = a
    return out


def _currency_note(currency: str) -> Optional[str]:
    if currency and currency != "JPY":
        return f"この広告アカウントの通貨は {currency}。金額は円ではなく {currency} のまま（換算していない）"
    return None


def _tz(a: dict) -> str:
    return a.get("display_timezone") or a.get("timezone") or ""


def _account_row(aid: str, a: dict) -> dict:
    st = a.get("status")
    row = {"ID": aid, "名前": a.get("name") or "", "通貨": a.get("currency") or "", "タイムゾーン": _tz(a),
           "状態": ACCOUNT_STATUS_JA.get(st, f"そのまま（{st}）" if st else "返らなかった")}
    note = _currency_note(row["通貨"])
    if note:
        row["注意"] = note
    return row


def _require_account(c: TikTokClient, aid: str) -> dict:
    a = _accounts(c, [aid]).get(aid)
    if a is None:
        raise TikTokError(f"{aid} の広告アカウントの情報が返らなかった（レポートは呼んでいない）。"
                          "このトークンで承認された広告アカウントかを確かめる")
    return a


def list_accounts(client: Optional[TikTokClient] = None) -> dict:
    ids = list(ALLOW.ids())
    if not ids:
        raise ValueError(ALLOW.empty_message())
    c = _client(client)
    got = _accounts(c, ids)
    rows = []
    for aid in ids:
        if aid in got:
            rows.append(_account_row(aid, got[aid]))
        else:
            rows.append({"ID": aid, "読めない理由": "このトークンでは情報が返らなかった。この広告アカウントがトークンの承認に入っているかを確かめる"})
    return {"対象アカウント": f"TikTok 広告の許可リストの {len(ids)} 件", "期間": "指定なし（いまの設定）", "単位": "広告アカウント",
            "アカウント": rows, "呼び出しの上限": _limits(c)}


# ---------------- 値の読み方 ----------------

def num(v) -> Optional[float]:
    """API の値は文字列。意味の無い値は "-"。どちらも数にならなければ None（0 ではない）。"""
    if v is None or v == "" or v == "-" or isinstance(v, bool):
        return None
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def _money(v, currency: str) -> Optional[float]:
    n = num(v) if not isinstance(v, (int, float)) else float(v)
    if n is None:
        return None
    return round(n) if currency == "JPY" else round(n, 2)


def _rates(imp: float, clicks: float, spend: Optional[float], conv: Optional[float], currency: str) -> dict:
    return {"CTR（%）": round(clicks / imp * 100, 2) if imp else None,
            "CPC": _money(spend / clicks, currency) if clicks and spend is not None else None,
            "CPM": _money(spend / imp * 1000, currency) if imp and spend is not None else None,
            "CVR（%）": round(conv / clicks * 100, 2) if clicks and conv is not None else None,
            "CPA": _money(spend / conv, currency) if conv and spend is not None else None}


def _row(r: dict, level: str, currency: str, daily: bool = False) -> dict:
    dims = r.get("dimensions") or {}
    m = r.get("metrics") or {}
    d: dict = {}
    if daily:
        d["日付"] = str(dims.get("stat_time_day") or "")[:10] or None
    if level == "advertiser":
        d["広告アカウント"] = m.get("advertiser_name")
    else:
        d["キャンペーン"] = m.get("campaign_name")
        if level in ("adgroup", "ad"):
            d["広告グループ"] = m.get("adgroup_name")
        if level == "ad":
            d["広告"] = m.get("ad_name")
    d[f"{LEVEL_JA[level]} ID"] = dims.get(ID_DIM[level])
    cur = m.get("currency") if m.get("currency") not in (None, "", "-", 0, "0") else currency
    imp = num(m.get("impressions")) or 0
    clk = num(m.get("clicks")) or 0
    spend = num(m.get("spend"))
    conv = num(m.get("conversion"))
    reach = num(m.get("reach"))
    d.update({"表示": int(imp), "クリック": int(clk), "費用": _money(spend, cur),
              "コンバージョン": None if conv is None else int(conv), **_rates(imp, clk, spend, conv, cur),
              "リーチ": None if reach is None else int(reach), "通貨": cur or None})
    return d


def _totals(rows: List[dict], currency: str) -> dict:
    imp = sum(r["表示"] for r in rows)
    clicks = sum(r["クリック"] for r in rows)
    spend = sum(r["費用"] or 0 for r in rows)
    convs = [r["コンバージョン"] for r in rows if r["コンバージョン"] is not None]
    conv = sum(convs) if convs else None
    out = {"表示": imp, "クリック": clicks, "費用": _money(spend, currency), "コンバージョン": conv,
           **_rates(imp, clicks, spend, conv, currency)}
    if convs and len(convs) < len(rows):
        out["コンバージョンの注意"] = "コンバージョンが返らない行（-）は足していない"
    return out


# ---------------- 道具の中身 ----------------

def _check_level(level: str) -> str:
    key = str(level or "").strip().lower()
    key = {"ad_group": "adgroup", "ad-group": "adgroup", "account": "advertiser", "キャンペーン": "campaign",
           "広告グループ": "adgroup", "広告": "ad", "広告アカウント": "advertiser"}.get(key, key)
    if key not in LEVELS:
        raise ValueError(f"level は {' / '.join(LEVELS)} のどれか（受け取った値: {level!r}）")
    return key


def _check_period(start: str, end: str, daily: bool) -> None:
    from .. import gaql

    gaql.validate_period(start, end)
    days = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
    limit = MAX_DAYS_DAILY if daily else MAX_DAYS
    if days > limit:
        what = "日別" if daily else "期間の合計"
        raise ValueError(f"{what}の期間は {limit} 日まで（API の決まり）。受け取った期間は {days} 日")


def _params(aid: str, start: str, end: str, level: str, daily: bool) -> Dict[str, object]:
    dims = [ID_DIM[level]] + (["stat_time_day"] if daily else [])
    return {"advertiser_id": aid, "service_type": "AUCTION", "report_type": "BASIC", "data_level": DATA_LEVEL[level],
            "dimensions": dims, "metrics": NAME_METRICS[level] + COUNT_METRICS + ["currency"],
            "start_date": start, "end_date": end}


def _prepare(advertiser_id: str, start: str, end: str, level: str, daily: bool, client: Optional[TikTokClient]):
    aid = ALLOW.require(advertiser_id)  # 許可リストの外は、ここで API を呼ぶ前に断る
    _check_period(start, end, daily)
    level = _check_level(level)
    c = _client(client)
    a = _require_account(c, aid)
    return aid, level, c, a


def _head(aid: str, a: dict, start: str, end: str, unit: str) -> dict:
    name = a.get("name")
    tz = _tz(a) or "広告アカウントの時間帯"
    return {"対象アカウント": f"TikTok 広告 {aid}" + (f"（{name}）" if name else ""),
            "期間": f"{start}〜{end}（{tz} の日付。両端を含む）", "単位": unit}


def _notes(currency: str, c: TikTokClient) -> dict:
    out = dict(NOTES)
    note = _currency_note(currency)
    if note:
        out["通貨"] = note
    if c.throttle_notes:
        out["2 万件の打ち切り"] = "広告が 2 万件を超え、上位 2 万件だけが返った。キャンペーンを絞って分けて取る"
    return out


def performance(advertiser_id: str, start: str, end: str, level: str = "campaign", top_n: int = 20,
                client: Optional[TikTokClient] = None, out_dir: Optional[Path] = None) -> dict:
    from .. import convert
    from ..config import out_dir as _out

    aid, level, c, a = _prepare(advertiser_id, start, end, level, False, client)
    top_n = convert.clamp_top_n(top_n, 20, 100)
    currency = a.get("currency") or ""
    raw = c.report_all(_params(aid, start, end, level, False))
    rows = sorted((_row(r, level, currency) for r in raw), key=lambda r: -(r["費用"] or 0))
    out = {**_head(aid, a, start, end, f"{LEVEL_JA[level]} 1 つごとの期間合計。金額は {currency or '通貨不明'}"),
           "件数": {"行": len(rows), "表示した行": min(top_n, len(rows))},
           "合計": _totals(rows, currency) if rows else "この期間に配信が無い"}
    out["行"] = rows[:top_n] if rows else "まだ無い（この期間に配信が無い）"
    if len(rows) > top_n:
        path = (out_dir or _out()) / f"tiktok_performance_{aid}_{level}_{start}_{end}.csv"
        out["全件の CSV"] = convert.write_csv(path, rows)
    out["注記"] = _notes(currency, c)
    out["呼び出しの上限"] = _limits(c)
    return out


def daily(advertiser_id: str, start: str, end: str, level: str = "campaign",
          client: Optional[TikTokClient] = None, out_dir: Optional[Path] = None) -> dict:
    from .. import convert
    from ..config import out_dir as _out

    aid, level, c, a = _prepare(advertiser_id, start, end, level, True, client)
    currency = a.get("currency") or ""
    raw = c.report_all(_params(aid, start, end, level, True))
    rows = sorted((_row(r, level, currency, daily=True) for r in raw), key=lambda r: (r["日付"] or "", -(r["費用"] or 0)))
    by_day: Dict[str, List[dict]] = {}
    for r in rows:
        by_day.setdefault(r["日付"] or "", []).append(r)
    days = [{"日付": d, **_totals(rs, currency)} for d, rs in sorted(by_day.items())]
    out = {**_head(aid, a, start, end, f"1 日 × {LEVEL_JA[level]} 1 つごと。下の表は 1 日ごとの合計。金額は {currency or '通貨不明'}"),
           "件数": {"行": len(rows), "日": len(days)}}
    out["日別の合計"] = days or "まだ無い（この期間に配信が無い）"
    if rows:
        path = (out_dir or _out()) / f"tiktok_daily_{aid}_{level}_{start}_{end}.csv"
        out["全件の CSV"] = convert.write_csv(path, rows)
    out["注記"] = _notes(currency, c)
    out["呼び出しの上限"] = _limits(c)
    return out


# ---------------- 接続の確かめ ----------------

def check(client: Optional[TikTokClient] = None) -> dict:
    """check_connection の TikTok 広告の部分。鍵のファイル → 許可リスト → 広告アカウントの詳細、の順に見る。"""
    steps: List[dict] = []
    stop = not_ready(SECRET, ALLOW, steps, SETUP, "TikTok 広告")
    if stop:
        return stop
    c = _client(client)
    ids = list(ALLOW.ids())
    try:
        got = _accounts(c, ids)
    except (TikTokError, ValueError) as ex:
        steps.append({"段": "3. 広告アカウントの詳細", "結果": "直す", "理由": str(ex)})
        return {"段": steps, "結論": "TikTok 広告の API を読めなかった。段の理由を見る。"}
    missing = [x for x in ids if x not in got]
    if not got:
        steps.append({"段": "3. 広告アカウントの詳細", "結果": "直す",
                      "理由": "許可リストの広告アカウントの情報が 1 件も返らなかった。トークンの承認に入っているかを確かめる"})
        return {"段": steps, "結論": "鍵と許可リストが合っていない。段の理由を見る。"}
    steps.append({"段": "3. 広告アカウントの詳細", "結果": "よい" if not missing else "注意（止めない）",
                  "アカウント": [_account_row(x, got[x]) for x in ids if x in got],
                  **({"返らなかった ID": missing} if missing else {})})
    return {"段": steps, "結論": "TikTok 広告もつながった。許可リストの広告アカウントを読める。", "呼び出しの上限": _limits(c)}


def discover(client: Optional[TikTokClient] = None) -> List[dict]:
    """このトークンで読める広告アカウントの一覧（端末の connect check だけで使う。AI の道具からは呼ばない）。
    公式の一覧の端点（/oauth2/advertiser/get/）はアプリの secret を URL に付ける仕様なので使わず、
    鍵のファイルの JSON の advertiser_ids（トークンを受け取ったときの応答にある）を /advertiser/info/ に渡す。"""
    ids = token_file_advertiser_ids()
    if not ids:
        raise TikTokError("鍵のファイルに advertiser_ids が無い。トークンを受け取ったときの応答の advertiser_ids を、"
                          "同じ JSON（{\"access_token\": \"…\", \"advertiser_ids\": [\"…\"]}）に書き足す。"
                          "または TikTok の管理画面で広告アカウント ID を見て、許可リストに直接書く")
    c = _client(client)
    got = _accounts(c, ids)
    out = []
    for aid in ids:
        a = got.get(aid)
        if a is None:
            out.append({"ID": aid, "表示 ID": aid, "名前": "（情報が返らなかった）", "通貨": "-", "状態": "不明"})
            continue
        st = a.get("status")
        out.append({"ID": aid, "表示 ID": aid, "名前": a.get("name") or "", "通貨": a.get("currency") or "",
                    "状態": ACCOUNT_STATUS_JA.get(st, str(st or ""))})
    return out


CONNECTOR = register(Connector(
    name="tiktok", label="TikTok 広告", secret=SECRET, allowlist=ALLOW, setup=SETUP,
    check=check, discover=discover,
    verified="本物のアカウントでは未確認（公式の仕様と模擬の応答のテストで作った）",
    tools=("tiktok_list_accounts", "tiktok_get_performance", "tiktok_get_daily"),
))
