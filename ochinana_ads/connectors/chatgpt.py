"""ChatGPT の広告（OpenAI の Advertiser API の Insights）を読むだけの部品（2026-11-30）。

守り（Google・Meta と同じ考え。部品は connectors/base.py の Secret・Allowlist・GetClient・Connector）:
- 呼ぶのは GET だけ。呼んでよい道は GET /v1/ad_account・GET /v1/ad_accounts・GET /v1/ad_account/insights の 3 つに絞る
  （PATH_PATTERN。ほかの道は組み立てる前に断る）。POST・PATCH・DELETE を送る関数は無い（テストで確かめる）。
  成果の内訳（クリックスルー・ビュースルー）は POST /v1/conversions/insights にしか無いが、作っていない（判断待ち）。
- 鍵（Ads Manager の「設定」で作る Advertiser API キー）は、環境変数 ADS_CHATGPT_KEY_FILE が指すファイルに本人が置く。
  呼ぶ直前にだけ読み、Authorization: Bearer ヘッダーで送る。返り値・例外の文・CSV・URL には出さない。
  公式に読むだけのキーは無い（キーを作る API の入力は key_name だけ）。だから読むだけはこの部品のコードで守る。
- 読んでよい広告アカウントは環境変数 ADS_ALLOWED_CHATGPT_ACCOUNT_IDS（adacct_… のカンマ区切り）。
  リストに無い ID は API を呼ぶ前に断る。ID はコードに書かない。
- キー 1 本は広告アカウント 1 つに効く。読む前に GET /v1/ad_account で、キーの広告アカウントが指定の ID と同じかを確かめ、
  違えば Insights を呼ばずに断る（キーの入れ違いを防ぐ）。

公式で確かめたこと（2026-11-30。本文を curl で取得して読んだ）:
- ベースの URL は https://api.ads.openai.com/v1。認証は Authorization: Bearer（API キー）。キー 1 本 ＝ 広告アカウント 1 つ。
  https://learn.chatgpt.com/ads/api-overview ・ https://developers.openai.com/ads/llms-full.txt（Authentication）
- 上限: 広告アカウント単位と IP 単位の両方で、端点ごと 600 回/分・全体 1,200 回/分。（同上、Rate limits）
- OpenAPI 仕様 版 2.3.0（https://developers.openai.com/ads/openapi.json）: servers は https://api.ads.openai.com/v1。
  GET /ad_account（キーの広告アカウント。id・name・account_name・status・timezone・currency_code・review）、
  GET /ad_accounts（キーで触れる広告アカウントの一覧。limit 1〜500、after・before、has_more・last_id）、
  GET /ad_account/insights（aggregation_level・time_granularity・time_ranges[]・fields[]・limit 1〜2,000・after・before、
  attribution_window_days 7/14/30・view_through_attribution_window_days 0/1・attribution_time_basis）。
  応答は data[]・count・first_id・last_id・has_more。
- Insights の決まり（https://learn.chatgpt.com/ads/reporting と llms-full.txt の Insights）:
  limit の既定は 20、最大 2,000。次のページは last_id を after に付ける。fields[] を省くと表示回数と名前しか返らない。
  date_range の until は含む。時間帯を書かなければ広告アカウントの時間帯。期間は 5 年以内・未来は不可。
  成果・売上の列を取るときは、広告アカウントの時間帯の丸 1 日で 365 日まで。当日の成果は暫定。
  費用・CPC・CPM は通貨の単位そのまま（マイクロではない）。CTR と post_click_cvr は比（0.04 ＝ 4%）。null は 0 ではない。
  conversions は既定でクリック 30 日＋ビュー 1 日の目標の成果の合計（ラストタッチ。クリックが優先）。
  窓と基準は成果・売上・CPA・ROAS・クリック後 CVR だけを変え、表示・クリック・費用は変えない。
  2026-09-30 から、省いたときの既定も 30 日・1 日・ad_event_time（旧来のモードは無い）。
- 遅れ（llms-full.txt の Data Freshness & Retention）: 表示・クリック・CTR は数分で出て後で変わりうる。
  費用・CPC・CPM は確定した活動で、表示・クリックより後に更新される。成果は 1 日の処理で、少なくとも 1 日おく。
  日別・月別・合計は直近 365 日、時間別は約 30 日。
- エラー: 401 はキーが無いか無効、403 は権限・機能が無い、400 は引数の誤り、413 は量が多すぎる、429 は上限
  （llms-full.txt の API Errors・Handle common errors）。

未確認（公式に記載が無い。本物のアカウントで確かめる）:
- エラーの本文の JSON の形（error.message など）。この部品は error・message・detail のどれでも読み、無ければ HTTP の番号だけ出す。
- 上限の残りを知らせるヘッダーの名前（x-ratelimit-* や retry-after）。見えたら記録するだけで、待つ判断には使わない。
- fields[] の名前: 利用ガイドの例は平らな名前（campaign_id・impressions・conversions）、リファレンスは正式名
  （campaign.id・campaign.impressions）。成果の列は平らな名前の例しか無いので、平らな名前にそろえた。
  ad_group_name・ad_name・{level}_status を平らな名前で受け付けるか、下の階層で親の名前が返るかは未確認。
- status の値は active と paused だけが文書にある。ほかの値は「不明（値）」で返す。
- /ad_accounts が、広告主のキーで 1 件だけ返すのか。
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
from datetime import date
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from .base import (FORBIDDEN_PARAMS, Allowlist, Connector, ConnectorError, Fetch, GetClient, Secret, http_get,
                   not_ready, register, scrub)

ENV_KEY_FILE = "ADS_CHATGPT_KEY_FILE"
ENV_ALLOWED = "ADS_ALLOWED_CHATGPT_ACCOUNT_IDS"
BASE = "https://api.ads.openai.com/v1"
# 呼んでよい道はこの 3 つだけ（GET）。ほかの道は URL を組み立てる前に断る
PATH_PATTERN = r"/ad_account|/ad_accounts|/ad_account/insights"

LEVELS = ("campaign", "ad_group", "ad")
LEVEL_JA = {"campaign": "キャンペーン", "ad_group": "広告グループ", "ad": "広告"}
CLICK_WINDOWS = (7, 14, 30)
VIEW_WINDOWS = (0, 1)
TIME_BASES = ("ad_event_time", "conversion_time")
TIME_BASIS_JA = {"ad_event_time": "広告に触れた日", "conversion_time": "成果が起きた日"}
ACCOUNT_STATUS_JA = {"active": "有効", "paused": "停止"}
REVIEW_JA = {"in_review": "審査中", "rejected": "不承認", "approved": "承認"}
PAGE_LIMIT = 2000   # Insights の 1 ページの最大
MAX_PAGES = 50
MAX_DAYS = 365      # 成果・売上の列を取るときの上限

LIMITS_OFFICIAL = "端点ごと 600 回/分・全体 1,200 回/分（広告アカウント単位と IP 単位の両方）"

NOTES = {
    "成果": "「成果」は API の conversions。キャンペーンに付けた目標のイベントの成果で、クリックの窓とビューの窓の中の合計"
            "（ラストタッチ。クリックとビューの両方に当たる成果はクリックが取る）。目標は付けた時点から先だけ数える",
    "Google との違い": "既定ではビュースルー（表示から 1 日）が入る。Google の「コンバージョン」はビュースルーを含まないので、"
                     "並べるときは view_through_days=0 で取り直す",
    "成果の単価": "成果の単価は API の cpa（費用 ÷ 成果）。成果にビューが入るぶん安く見える。null は 0 ではない",
    "クリック後 CVR": "クリック後 CVR は API の post_click_cvr。クリックスルーの成果だけ ÷ クリック。成果の単価から逆算すると合わない",
    "売上": "売上（購入）と ROAS（購入）は order_created の値だけ。リードやサブスクの値は入らない",
    "合計の成果": "成果はキャンペーンごとに目標のイベントが違うことがある。違う目標のキャンペーンを足した合計は、種類の違うものの合計になる",
    "CTR": "CTR はクリック ÷ 表示。API は比（0.04）で返すので % に直した",
    "金額": "費用・CPC・CPM・売上は広告アカウントの通貨の単位そのまま（マイクロではない）",
    "CPC と CPM": "API の CPC・CPM は確定した費用で計算する。直近の日は「費用 ÷ クリック」と合わないことがある。合計の行の CPC・CPM は足した費用からこの道具が計算した",
    "遅れ": "表示・クリックは数分で出るが後で変わりうる。費用は確定まで遅れ、成果は少なくとも 1 日おく。当日（広告アカウントの時間帯）の成果は暫定",
    "窓": "窓と基準はレポートの設定で、配信の最適化・入札・課金は変えない。表示・クリック・費用は窓で変わらない",
    "無いもの": "リーチ・フリークエンシーは管理画面にはあるが API の項目に無い。成果のクリックスルー・ビュースルーの内訳は "
              "POST の成果専用の端点にしか無く、この道具は読まない",
}


class ChatGPTError(ConnectorError):
    """利用者に見せてよい文だけを持つ（鍵・鍵の入った URL は入れない）。"""


# ---------------- 設定（鍵のファイル・許可リスト） ----------------

def normalize_account_id(v: str) -> str:
    s = str(v or "").strip()
    if not re.fullmatch(r"adacct_[A-Za-z0-9_-]{1,64}", s):
        raise ValueError(f"ChatGPT の広告アカウント ID は adacct_ で始まる形（Ads Manager の設定か GET /v1/ad_account の id）。受け取った値: {v!r}")
    return s


SECRET = Secret(ENV_KEY_FILE, "ChatGPT の広告の",
                "Ads Manager の「設定 > 一般 > API キー」で作った Advertiser API キーを 1 行だけ書いたファイルを、"
                "この道具のフォルダの外に作り、chmod 600 にする（コンバージョン API キーとは別物）")
ALLOW = Allowlist(ENV_ALLOWED, "ChatGPT の広告の", normalize_account_id, "ochinana-ads-connect check --media chatgpt")

SETUP = ("①Ads Manager で、その広告アカウントの管理者の役割があるかを確かめる ②「設定 > 一般 > API キー」で Advertiser API キーを作る"
         "（キーは広告アカウント 1 つに効く。読むだけのキーは無いので、道具の側で読むだけにしている） "
         f"③キーを 1 行だけ書いたファイルをこの道具のフォルダの外に置き、chmod 600 にする ④その場所を {ENV_KEY_FILE} に入れる "
         f"⑤許可リスト（{ENV_ALLOWED}）。手順は README の「ChatGPT の広告を読む」")


# ---------------- GET だけの呼び出し ----------------

def _normalize_body(status: int, body: bytes) -> bytes:
    """エラーの本文の形は公式に記載が無い（未確認）ので、共通の口が読める {"error": {...}} の形にそろえる。
    成功の応答に "error": null があっても、エラーと取り違えないよう外す。"""
    try:
        data = json.loads(body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return body
    if not isinstance(data, dict):
        return body
    if status >= 400 and not isinstance(data.get("error"), dict):
        inner = data.get("error")
        data = {"error": {**({"message": inner} if isinstance(inner, str) else {}),
                          **{k: v for k, v in data.items() if k != "error"}}}
    elif status < 400 and "error" in data and data["error"] in (None, "", {}):
        data = {k: v for k, v in data.items() if k != "error"}
    return json.dumps(data).encode("utf-8")


def throttle(headers: Dict[str, str]) -> Tuple[float, Dict[str, float]]:
    """上限のヘッダーの名前は公式に記載が無い（未確認）。x-ratelimit-* と retry-after が数で見えたら記録するだけで、待たない。
    上限は毎分 600 回で、この道具が 1 回に呼ぶのは多くても 50 ページほどなので届かない。"""
    seen: Dict[str, float] = {}
    for k, v in headers.items():
        k = k.lower()
        if k.startswith("x-ratelimit") or k == "retry-after":
            try:
                seen[k] = float(v)
            except (TypeError, ValueError):
                continue
    return 0.0, seen


STATUS_HINTS = {
    400: "引数が違う。期間（YYYY-MM-DD、5 年以内、未来でない、成果の列は 365 日まで）と単位を確かめる",
    401: "API キーが無いか無効。Ads Manager の「設定 > 一般 > API キー」で作った Advertiser API キーか（コンバージョン API キーではないか）を確かめ、"
         "作り直したら鍵のファイルを書き換える",
    403: "この広告アカウントを読む権限か機能が無い。キーを作った広告アカウントと、自分の役割を確かめる",
    404: "対象が見つからない。キーの広告アカウントと ID を確かめる",
    413: "1 回で読む量が多すぎる。期間を短くするか、単位を上げる",
    422: "引数の値が受け付けられない。期間と単位を確かめる",
    429: f"呼び出しの上限（{LIMITS_OFFICIAL}）に達した。1 分ほどあけてから呼ぶ",
}


def _blocked_by_gateway(err: dict) -> bool:
    """API ではなく、手前の門番（Cloudflare）が返したエラーか。type が Cloudflare の説明の URL になる。"""
    kind = str(err.get("type") or "").lower()
    return "cloudflare" in kind or err.get("error_code") in (1010, "1010")


def explain_error(err: dict, status: int, token: str = "") -> str:
    msg = err.get("message") or err.get("detail") or err.get("error_description") or ""
    if not isinstance(msg, str):
        msg = json.dumps(msg, ensure_ascii=False)
    msg = scrub(msg, token)[:300]
    code = err.get("code") or err.get("type")
    code = scrub(str(code), token)[:80] if code else ""
    hint = STATUS_HINTS.get(status) or ("OpenAI 側の一時的な失敗。時間をおいて呼ぶ" if status >= 500 else "")
    if status == 400 and "Sales performance fields support" in msg:
        hint = ("売上の列（購入の売上・ROAS）は、エラーの文にある日付の範囲しか読めない（公式の「5 年以内」より狭い。"
                "2026-12-01 に本物で確かめた下限は 2026-04-15）。開始日をその範囲に入れる")
    if _blocked_by_gateway(err):
        hint = ("API の手前の門番（Cloudflare）が、この道具からの呼び出しを止めた。キーや権限の問題ではない。"
                "道具を新しい版にする（古い版は名乗りを付けずに送っていた）。新しい版でも出るなら、ネットワーク（VPN・プロキシ）を確かめる")
    head = f"ChatGPT の広告の API のエラー（HTTP {status}" + (f"、{code}" if code else "") + "）"
    return head + (f": {msg}" if msg else "") + (f" 直し方: {hint}" if hint else "")


class ChatGPTClient(GetClient):
    """共通の GetClient に、①配列の引数（fields[] など）を同じ名前で並べて送る ②呼んだ回数を数える、を足したもの。
    fetch と sleep はテストで差し替える。"""

    def __init__(self, fetch: Optional[Fetch] = None, sleep: Callable[[float], None] = time.sleep):
        raw = fetch or http_get
        self.calls = 0
        self.account: Optional[dict] = None

        def _fetch(url: str, headers: Dict[str, str]):
            self.calls += 1
            status, h, body = raw(url, headers)
            return status, h, _normalize_body(status, body)

        super().__init__(BASE, SECRET, ChatGPTError, explain=explain_error, throttle=throttle, fetch=_fetch, sleep=sleep,
                         path_pattern=PATH_PATTERN)

    def url(self, path: str, params: Optional[Dict[str, object]] = None) -> str:
        params = dict(params or {})
        bad = [k for k in params if k.lower().rstrip("[]") in FORBIDDEN_PARAMS]
        if bad:
            raise ValueError("鍵は URL に付けない（ヘッダーで送る）")
        if not re.fullmatch(self.path_pattern, path):
            raise ValueError(f"呼ぶ先の形が違う: {path!r}")
        pairs: List[Tuple[str, str]] = []
        for k, v in params.items():
            for x in (v if isinstance(v, (list, tuple)) else [v]):
                pairs.append((k, str(x)))
        return f"{self.base_url}{path}" + ("?" + urllib.parse.urlencode(pairs) if pairs else "")

    def get_all(self, path: str, params: Dict[str, object]) -> List[dict]:
        """has_more が true のあいだ、前のページの last_id を after に付けて呼び直す。"""
        rows: List[dict] = []
        p = dict(params)
        for _ in range(MAX_PAGES):
            data = self.get(path, p)
            rows += [x for x in (data.get("data") or []) if isinstance(x, dict)]
            if not data.get("has_more") or not data.get("last_id"):
                return rows
            p["after"] = data["last_id"]
        raise ChatGPTError(f"行が多すぎる（{MAX_PAGES} ページで止めた）。期間を短くするか、単位を上げる")


def make_client(fetch: Optional[Fetch] = None, sleep: Callable[[float], None] = time.sleep) -> ChatGPTClient:
    return ChatGPTClient(fetch, sleep)


def _client(client: Optional[ChatGPTClient]) -> ChatGPTClient:
    return client or make_client()


def _limits(c: ChatGPTClient) -> dict:
    return {"公式の上限": LIMITS_OFFICIAL, "呼んだ回数": c.calls,
            "見えた上限のヘッダー": c.usage or "無かった（ヘッダーの名前は公式に記載が無い）"}


# ---------------- 広告アカウント ----------------

def _key_account(c: ChatGPTClient) -> dict:
    """キーの広告アカウント（GET /v1/ad_account）。同じ client では 1 回だけ呼ぶ。"""
    if c.account is None:
        c.account = c.get("/ad_account")
    return c.account


def _account_row(a: dict) -> dict:
    review = (a.get("review") or {}).get("status")
    integrity = (((a.get("account_integrity_review") or {}).get("review")) or {}).get("status")
    status = a.get("status")
    row = {"ID": a.get("id"), "名前": a.get("account_name") or a.get("name") or "",
           "通貨": a.get("currency_code") or "", "タイムゾーン": a.get("timezone") or "",
           "状態": ACCOUNT_STATUS_JA.get(status, f"不明（{status}）"),
           "ブランドの審査": REVIEW_JA.get(review, f"不明（{review}）") if review else "返らなかった"}
    if integrity:
        row["アカウントの審査"] = REVIEW_JA.get(integrity, f"不明（{integrity}）")
    note = _currency_note(row["通貨"])
    if note:
        row["注意"] = note
    return row


def _mismatch(aid: str, key_id: str) -> str:
    where = (f"キーの広告アカウント {key_id} は許可リストにある" if key_id in ALLOW.ids()
             else "キーの広告アカウントは許可リストに無いので、ID は出さない")
    return (f"鍵のファイルのキーは、{aid} とは別の広告アカウントのもの。読まない（Insights は呼んでいない）。{where}。"
            f"ChatGPT の広告はキー 1 本が広告アカウント 1 つに効くので、{aid} を読むには、そのアカウントで作ったキーに替える")


def _require_key_account(c: ChatGPTClient, aid: str) -> dict:
    a = _key_account(c)
    try:
        key_id = normalize_account_id(a.get("id", ""))
    except ValueError:
        raise ChatGPTError("キーの広告アカウントの ID が読めなかった（GET /v1/ad_account の id が adacct_ の形でない）") from None
    if key_id != aid:
        raise ChatGPTError(_mismatch(aid, key_id))
    return a


def list_accounts(client: Optional[ChatGPTClient] = None) -> dict:
    ids = ALLOW.ids()
    if not ids:
        raise ValueError(ALLOW.empty_message())
    c = _client(client)
    try:
        a = _key_account(c)
        key_id = normalize_account_id(a.get("id", ""))
    except (ChatGPTError, ValueError) as ex:
        rows = [{"ID": aid, "読めない理由": str(ex)} for aid in ids]
        a, key_id = {}, ""
    else:
        rows = []
        for aid in ids:
            if aid == key_id:
                rows.append(_account_row(a))
            else:
                rows.append({"ID": aid, "読めない理由": "いまの鍵のファイルのキーは別の広告アカウントのもの。ChatGPT の広告はキー 1 本が"
                                                    "広告アカウント 1 つに効くので、このアカウントを読むには、そのアカウントで作ったキーに替える"})
    out = {"対象アカウント": f"ChatGPT の広告の許可リストの {len(ids)} 件", "期間": "指定なし（いまの設定）", "単位": "広告アカウント",
           "アカウント": rows}
    if key_id and key_id not in ids:
        out["注意"] = "鍵のファイルのキーの広告アカウントは許可リストに無い（ID は出さない）。キーか許可リストを確かめる"
    out["呼び出しの上限"] = _limits(c)
    return out


# ---------------- 値の読み方 ----------------

def num(v) -> Optional[float]:
    if v is None or v == "" or isinstance(v, bool):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _money(v, currency: str) -> Optional[float]:
    n = num(v)
    if n is None:
        return None
    return round(n) if currency == "JPY" else round(n, 2)


def _pct(v) -> Optional[float]:
    n = num(v)
    return None if n is None else round(n * 100, 2)


def _pick(r: dict, *keys):
    for k in keys:
        if r.get(k) is not None:
            return r.get(k)
    return None


def _currency_note(currency: str) -> Optional[str]:
    if currency and currency != "JPY":
        return f"この広告アカウントの通貨は {currency}。金額は円ではなく {currency} のまま（換算していない）"
    return None


def _fields(level: str, daily: bool) -> List[str]:
    """利用ガイドの例にそろえた平らな名前（未確認の点はモジュールの冒頭）。"""
    f = ["readable_time"] if daily else []
    f += ["campaign_id", "campaign_name"]
    if level in ("ad_group", "ad"):
        f += ["ad_group_id", "ad_group_name"]
    if level == "ad":
        f += ["ad_id", "ad_name"]
    f += [f"{level}_status", "impressions", "clicks", "spend", "ctr", "cpc", "cpm", "conversions", "cpa", "post_click_cvr",
          "order_created_attributed_sales", "order_created_attributed_sales_currency", "order_created_roas"]
    return f


def _row(r: dict, level: str, currency: str, daily: bool = False) -> dict:
    d: dict = {}
    if daily:
        d["日付"] = r.get("readable_time")
    d["キャンペーン"] = r.get("campaign_name")
    d["キャンペーン ID"] = r.get("campaign_id")
    if level in ("ad_group", "ad"):
        d["広告グループ"] = r.get("ad_group_name")
    if level == "ad":
        d["広告"] = r.get("ad_name")
    st = r.get(f"{level}_status")
    d["状態"] = ACCOUNT_STATUS_JA.get(st, st) if st else None
    imp = num(_pick(r, "impressions", f"{level}_impressions"))
    clk = num(_pick(r, "clicks", f"{level}_clicks"))
    conv = num(r.get("conversions"))
    d.update({
        "表示": int(imp or 0), "クリック": int(clk or 0),
        "CTR（%）": _pct(_pick(r, "ctr", f"{level}_ctr")),
        "CPC": _money(_pick(r, "cpc", f"{level}_cpc"), currency), "CPM": _money(_pick(r, "cpm", f"{level}_cpm"), currency),
        "費用": _money(_pick(r, "spend", f"{level}_spend"), currency),
        "成果": None if conv is None else int(conv),
        "成果の単価": _money(r.get("cpa"), currency),
        "クリック後 CVR（%）": _pct(r.get("post_click_cvr")),
        "売上（購入）": _money(r.get("order_created_attributed_sales"), currency),
        "ROAS（購入）": None if num(r.get("order_created_roas")) is None else round(num(r.get("order_created_roas")), 2),
        "通貨": r.get("order_created_attributed_sales_currency") or currency or None,
    })
    return d


def _totals(rows: List[dict], currency: str) -> dict:
    imp = sum(r["表示"] for r in rows)
    clicks = sum(r["クリック"] for r in rows)
    spend = sum(r["費用"] or 0 for r in rows)
    out = {"表示": imp, "クリック": clicks, "CTR（%）": round(clicks / imp * 100, 2) if imp else None,
           "CPC": _money(spend / clicks, currency) if clicks else None,
           "CPM": _money(spend / imp * 1000, currency) if imp else None, "費用": _money(spend, currency)}
    convs = [r["成果"] for r in rows if r["成果"] is not None]
    if convs:
        conv = sum(convs)
        out.update({"成果": conv, "成果の単価": _money(spend / conv, currency) if conv else None})
    sales = [r["売上（購入）"] for r in rows]
    if rows and all(s is not None for s in sales):
        total_sales = sum(sales)
        out.update({"売上（購入）": _money(total_sales, currency),
                    "ROAS（購入）": round(total_sales / spend, 2) if spend else None})
    elif any(s is not None for s in sales):
        out["売上（購入）"] = "足さない（売上が返らない行が混じる。null は 0 ではない）"
    return out


# ---------------- 道具の中身 ----------------

def _check_level(level: str) -> str:
    key = str(level or "").strip().lower()
    key = {"adgroup": "ad_group", "ad-group": "ad_group", "キャンペーン": "campaign", "広告グループ": "ad_group", "広告": "ad"}.get(key, key)
    if key not in LEVELS:
        raise ValueError(f"level は {' / '.join(LEVELS)} のどれか（受け取った値: {level!r}）")
    return key


def _check_period(start: str, end: str) -> None:
    from .. import gaql

    gaql.validate_period(start, end)
    days = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
    if days > MAX_DAYS:
        raise ValueError(f"期間は {MAX_DAYS} 日まで（成果の列を取るときの API の決まり）。受け取った期間は {days} 日")


def _check_windows(click_window_days: int, view_through_days: int, time_basis: str) -> Tuple[int, int, str]:
    try:
        cw, vw = int(click_window_days), int(view_through_days)
    except (TypeError, ValueError):
        raise ValueError("窓の日数は数で指定する") from None
    if cw not in CLICK_WINDOWS:
        raise ValueError(f"click_window_days は {' / '.join(map(str, CLICK_WINDOWS))} のどれか（受け取った値: {click_window_days!r}）")
    if vw not in VIEW_WINDOWS:
        raise ValueError(f"view_through_days は 0 か 1（受け取った値: {view_through_days!r}）")
    if time_basis not in TIME_BASES:
        raise ValueError(f"time_basis は {' / '.join(TIME_BASES)} のどれか（受け取った値: {time_basis!r}）")
    return cw, vw, time_basis


def _insights(c: ChatGPTClient, start: str, end: str, level: str, daily: bool, cw: int, vw: int, basis: str) -> List[dict]:
    params = {
        "aggregation_level": level, "time_granularity": "daily" if daily else "none",
        "time_ranges[]": [json.dumps({"type": "date_range", "since": start, "until": end})],
        "fields[]": _fields(level, daily), "limit": str(PAGE_LIMIT),
        "attribution_window_days": str(cw), "view_through_attribution_window_days": str(vw), "attribution_time_basis": basis,
    }
    return c.get_all("/ad_account/insights", params)


def _head(aid: str, a: dict, start: str, end: str, unit: str) -> dict:
    tz = a.get("timezone") or "広告アカウントの時間帯"
    return {"対象アカウント": f"ChatGPT の広告 {aid}", "期間": f"{start}〜{end}（{tz} の日付。両端を含む）", "単位": unit}


def _window_text(cw: int, vw: int, basis: str) -> str:
    return (f"クリック {cw} 日" + (f"＋ビュー {vw} 日" if vw else "（ビューは入れない）") + f"、計上日は{TIME_BASIS_JA[basis]}")


def _prepare(account_id: str, start: str, end: str, level: str, click_window_days: int, view_through_days: int,
             time_basis: str, client: Optional[ChatGPTClient]):
    aid = ALLOW.require(account_id)  # 許可リストの外は、ここで API を呼ぶ前に断る
    _check_period(start, end)
    level = _check_level(level)
    cw, vw, basis = _check_windows(click_window_days, view_through_days, time_basis)
    c = _client(client)
    a = _require_key_account(c, aid)
    return aid, level, cw, vw, basis, c, a


def _notes(currency: str, cw: int, vw: int, basis: str) -> dict:
    out = {"窓と基準": _window_text(cw, vw, basis) + "。この呼び出しで毎回明示して送った", **NOTES}
    note = _currency_note(currency)
    if note:
        out["通貨"] = note
    return out


def performance(account_id: str, start: str, end: str, level: str = "campaign", top_n: int = 20,
                click_window_days: int = 30, view_through_days: int = 1, time_basis: str = "ad_event_time",
                client: Optional[ChatGPTClient] = None, out_dir: Optional[Path] = None) -> dict:
    from .. import convert
    from ..config import out_dir as _out

    aid, level, cw, vw, basis, c, a = _prepare(account_id, start, end, level, click_window_days, view_through_days, time_basis, client)
    top_n = convert.clamp_top_n(top_n, 20, 100)
    currency = a.get("currency_code") or ""
    raw = _insights(c, start, end, level, False, cw, vw, basis)
    rows = sorted((_row(r, level, currency) for r in raw), key=lambda r: -(r["費用"] or 0))
    out = {**_head(aid, a, start, end, f"{LEVEL_JA[level]} 1 つごとの期間合計。金額は {currency or '通貨不明'}。成果は{_window_text(cw, vw, basis)}"),
           "件数": {"行": len(rows), "表示した行": min(top_n, len(rows))},
           "合計": _totals(rows, currency) if rows else "この期間に配信が無い"}
    out["行"] = rows[:top_n] if rows else "まだ無い（この期間に配信が無い）"
    if len(rows) > top_n:
        path = (out_dir or _out()) / f"chatgpt_performance_{aid}_{level}_{start}_{end}.csv"
        out["全件の CSV"] = convert.write_csv(path, rows)
    out["注記"] = _notes(currency, cw, vw, basis)
    out["呼び出しの上限"] = _limits(c)
    return out


def daily(account_id: str, start: str, end: str, level: str = "campaign",
          click_window_days: int = 30, view_through_days: int = 1, time_basis: str = "ad_event_time",
          client: Optional[ChatGPTClient] = None, out_dir: Optional[Path] = None) -> dict:
    from .. import convert
    from ..config import out_dir as _out

    aid, level, cw, vw, basis, c, a = _prepare(account_id, start, end, level, click_window_days, view_through_days, time_basis, client)
    currency = a.get("currency_code") or ""
    raw = _insights(c, start, end, level, True, cw, vw, basis)
    rows = sorted((_row(r, level, currency, daily=True) for r in raw), key=lambda r: (r["日付"] or "", -(r["費用"] or 0)))
    by_day: Dict[str, List[dict]] = {}
    for r in rows:
        by_day.setdefault(r["日付"] or "", []).append(r)
    days = [{"日付": d, **_totals(rs, currency)} for d, rs in sorted(by_day.items())]
    out = {**_head(aid, a, start, end, f"1 日 × {LEVEL_JA[level]} 1 つごと。下の表は 1 日ごとの合計。金額は {currency or '通貨不明'}。"
                                       f"成果は{_window_text(cw, vw, basis)}"),
           "件数": {"行": len(rows), "日": len(days)}}
    out["日別の合計"] = days or "まだ無い（この期間に配信が無い）"
    if rows:
        path = (out_dir or _out()) / f"chatgpt_daily_{aid}_{level}_{start}_{end}.csv"
        out["全件の CSV"] = convert.write_csv(path, rows)
    out["注記"] = _notes(currency, cw, vw, basis)
    out["呼び出しの上限"] = _limits(c)
    return out


# ---------------- 接続の確かめ ----------------

def check(client: Optional[ChatGPTClient] = None) -> dict:
    """check_connection の ChatGPT の広告の部分。鍵のファイル → 許可リスト → キーの広告アカウント、の順に見る。"""
    steps: List[dict] = []
    stop = not_ready(SECRET, ALLOW, steps, SETUP, "ChatGPT の広告")
    if stop:
        return stop
    c = _client(client)
    try:
        a = _key_account(c)
        key_id = normalize_account_id(a.get("id", ""))
    except (ChatGPTError, ValueError) as ex:
        steps.append({"段": "3. キーの広告アカウント", "結果": "直す", "理由": str(ex)})
        return {"段": steps, "結論": "ChatGPT の広告の API を読めなかった。段の理由を見る。"}
    ids = ALLOW.ids()
    if key_id not in ids:
        steps.append({"段": "3. キーの広告アカウント", "結果": "直す",
                      "理由": "キーの広告アカウントが許可リストに無い（ID は出さない）。本人が端末で "
                              "`ochinana-ads-connect check --media chatgpt` を動かして確かめる"})
        return {"段": steps, "結論": "鍵と許可リストが合っていない。段の理由を見る。"}
    steps.append({"段": "3. キーの広告アカウント", "結果": "よい", "アカウント": _account_row(a)})
    others = [x for x in ids if x != key_id]
    if others:
        steps.append({"段": "4. 許可リストのほかのアカウント", "結果": "注意（止めない）",
                      "件数": f"{len(others)} 件",
                      "注記": "キー 1 本は広告アカウント 1 つに効く。いまの鍵では許可リストのほかのアカウントは読めない"})
    return {"段": steps, "結論": "ChatGPT の広告もつながった。キーの広告アカウントを読める。", "呼び出しの上限": _limits(c)}


def discover(client: Optional[ChatGPTClient] = None) -> List[dict]:
    """このキーで読める広告アカウントの一覧（端末の connect check だけで使う。AI の道具からは呼ばない）。"""
    c = _client(client)
    rows = c.get_all("/ad_accounts", {"limit": "500"})
    out = []
    for r in rows:
        try:
            aid = normalize_account_id(r.get("id", ""))
        except ValueError:
            continue
        out.append({"ID": aid, "表示 ID": aid, "名前": r.get("account_name") or r.get("name") or "",
                    "通貨": r.get("currency_code") or "", "状態": ACCOUNT_STATUS_JA.get(r.get("status"), str(r.get("status") or ""))})
    return out


CONNECTOR = register(Connector(
    name="chatgpt", label="ChatGPT の広告", secret=SECRET, allowlist=ALLOW, setup=SETUP,
    check=check, discover=discover,
    verified="本物の広告アカウントで、読むだけの呼び出しが通ることを確かめた（2026-12-01）",
    tools=("chatgpt_list_accounts", "chatgpt_get_performance", "chatgpt_get_daily"),
))
