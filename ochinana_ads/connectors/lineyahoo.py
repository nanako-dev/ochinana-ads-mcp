"""LINEヤフー広告（検索広告 API・ディスプレイ広告 API）を読むだけの部品（2026-11-30）。

本物のアカウントでは未確認。公式の仕様と、模擬の応答のテストで作った。

守り:
- LINEヤフー広告 API は、一覧（get）もレポートも、すべて POST で呼ぶ仕様（下の出どころ）。base.py の GetClient
  （GET だけ）では読めないので、このファイルの Client が「決まった URL にだけ POST する」形で送る。
  送ってよいのは POST_ROUTES の 6 つの操作（BaseAccountService/get・AccountService/get・
  ReportDefinitionService/add・get・download・remove）と、トークンの発行（TOKEN_URL）だけ。ほかの URL・メソッドは送らずに断る。
  ReportDefinitionService/add は「レポートの作成の依頼（ジョブ）」を作る操作で、広告の設定は変えない。読み終えたら（失敗しても）、
  この呼び出しで作ったジョブだけを remove で消す（アカウントにたまらないように。2026-12-01）。
  作ったジョブを消す remove は呼ばない（書き込みの口を増やさないため）。
- 鍵は環境変数 ADS_LINEYAHOO_TOKEN_FILE が指す JSON（client_id・client_secret・refresh_token）。中身は呼ぶ直前に
  だけ読む。アクセストークン（1 時間）は、更新トークンから毎回作り、メモリにだけ置く（ファイルに書かない）。
  返り値・エラーの文・CSV・URL には出さない。トークンの発行は POST の本文（application/x-www-form-urlencoded）で送り、
  URL に何も付けない（2027-03-31 から GET と URL の引数は断られる）。
- 読んでよい広告アカウントは環境変数 ADS_ALLOWED_LINEYAHOO_ACCOUNT_IDS（search:数字 か display:数字 のカンマ区切り）。
  リストに無い ID は、API を呼ぶ前に断る。ID はコードに書かない。
- 読むだけにする二重の守り: 認可に使うビジネス ID を、広告アカウントの「参照権限」だけにする（README の手順）。

出どころ（2026-11-30 に確認）:
- 端点・ヘッダー・トークンの取り方（curl の例は POST。Authorization: Bearer、x-z-base-account-id）:
  https://ads-developers.yahoo.co.jp/ja/ads-api/startup-guide/api-call.html
- トークンの発行は 2027-03-31 から POST だけ（GET は 405、POST の URL に引数があると 400）:
  https://ads-developers.yahoo.co.jp/ja/ads-api/announcement/261126.html
- 上限: レポート系・アカウント系は検索・ディスプレイとも最大 5 件/秒。超えると HTTP 403・エラー 0003、30 秒以上あける:
  https://ads-developers.yahoo.co.jp/ja/ads-api/developers-guide/qps.html
- 各操作の HTTP メソッドが POST であること、本文の項目名（accountId・operand・reportJobIds・reportJobId など）、
  ジョブの状態（WAIT・IN_PROGRESS・COMPLETED・FAILED ほか）: 公式 MCP（yahoojp-marketing/ly-ads-mcp-server v0.0.1）の、
  公式の OpenAPI 定義から作られたクライアント（generated/ads_search_client・ads_display_client）。
  https://github.com/yahoojp-marketing/ly-ads-mcp-server
- レポートの流れ（getReportFields → add → get で COMPLETED を待つ → download で CSV）:
  https://yahoojp-marketing.github.io/ads-search-api-documents/bestpractice/en/search_ads_report.html
- 項目名（CAMPAIGN_ID・IMPS・CLICKS・COST・CONVERSIONS・ALL_CONV・CONV_VALUE・DAY、ディスプレイの
  CONVERSIONS_VIA_AD_CLICK）と型（検索の COST は LONG、ディスプレイの COST は DOUBLE）:
  https://github.com/yahoojp-marketing/ads-search-api-documents/tree/master/reports/v20/jp
  https://github.com/yahoojp-marketing/ads-display-api-documents/tree/master/reports/v20/jp
- API の版（2026-11-30 に確認）: v21 のリリースは 2026-12-09（予定、11/18 に「実施延期に伴い更新」と追記されたが日付は同じ）。
  v19 はサポート終了 2027-01-14・システム終了 2027-03 頃、v18 はシステム終了 2027-01-14（いずれも予定）。v20 の終わりは
  リリースノートの表で「未定」（同じ表は v19 も「未定」のままで、告知と食い違う）。v21 の変更点の告知に、ここで使う
  6 つの操作の話は無い（ディスプレイは「I/F の変更を予定、詳細はリリース時」）。公式 GitHub の design/ は v20 まで
  （v21 の定義はまだ無い）。v19→v20 では、検索の 3 サービスの定義は同じ、ディスプレイは ReportType から SEARCH_TARGET
  が消えただけ（ここでは使わない）。なので既定は v20 のまま。v21 は ADS_LINEYAHOO_API_VERSION=v21 で切り替えられ、
  URL の版だけが変わる（本文・項目名は同じものを送る。v21 で本当に通るかは、定義が出てから確かめる）:
  https://ads-developers.yahoo.co.jp/ja/ads-api/announcement/261021.html
  https://ads-developers.yahoo.co.jp/ja/ads-api/developers-guide/release-note.html
- ディスプレイの一部レポート（コンバージョン経路・アトリビューションモデル比較・横断リーチ）は 2027-01-13 に終了。
  ここでは使わない（種類を指定しないので既定のレポート）:
  https://ads-developers.yahoo.co.jp/ja/ads-api/announcement/261117.html
- 列の意味・推定コンバージョン・計上日: 媒体仕様メモ/LINEヤフー広告の基礎/65_APIとレポートの取り出し.md（11/19 確認）

未確認:
- エラーの応答の形（errors の配列に code・message と読んだ。本物の応答では未確認）。トークンの発行の失敗の形も未確認
  （OAuth の一般の error・error_description と読む）。
- download の応答が CSV の本文そのものか（公式の手引きの例は CSV の本文。ここではそう読み、JSON ならエラーとして読む）。
- DAY の値の形（公式の一覧に例が無い）。8 桁の数字と、区切りのある形の両方を YYYY-MM-DD にそろえる。
- 「参照権限」だけのビジネス ID で ReportDefinitionService/add が通るか（管理画面では参照権限でもレポートを作れる）。
- 税込みか税抜きか。v21（12/9 の予定）で 6 つの操作の URL・本文・項目名が変わらないか（定義が未公開）。
  既定は v20 のまま（ADS_LINEYAHOO_API_VERSION=v21 で変えられる）。
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from .base import Allowlist, Connector, ConnectorError, Secret, not_ready, register, scrub
from . import base as _base

ENV_TOKEN_FILE = "ADS_LINEYAHOO_TOKEN_FILE"
ENV_ALLOWED = "ADS_ALLOWED_LINEYAHOO_ACCOUNT_IDS"
ENV_API_VERSION = "ADS_LINEYAHOO_API_VERSION"
ENV_BASE = {"search": "ADS_LINEYAHOO_SEARCH_BASE_ACCOUNT_ID", "display": "ADS_LINEYAHOO_DISPLAY_BASE_ACCOUNT_ID"}
DEFAULT_API_VERSION = "v20"  # 公式 MCP の版も v20（api_version.py）。v21 は 12/9 の予定（65 §0）

TOKEN_URL = "https://biz-oauth.yahoo.co.jp/oauth/v1/token"
HOSTS = {"search": "https://ads-search.yahooapis.jp/api", "display": "https://ads-display.yahooapis.jp/api"}
OPERATIONS = ("BaseAccountService/get", "AccountService/get",
              "ReportDefinitionService/add", "ReportDefinitionService/get", "ReportDefinitionService/download",
              "ReportDefinitionService/remove")  # remove は、この道具が add で作ったレポートのジョブを消すだけ（広告の設定は変えない）
# POST を送ってよい URL の形。これ以外の URL には送らない（トークンの発行は TOKEN_URL と完全に一致するときだけ）
POST_ROUTES = (
    r"https://ads-(search|display)\.yahooapis\.jp/api/v\d{2}/"
    r"(BaseAccountService/get|AccountService/get|ReportDefinitionService/(add|get|download|remove))",
)

MEDIA = ("search", "display")
MEDIA_JA = {"search": "検索広告", "display": "ディスプレイ広告"}
LEVELS = ("campaign", "adgroup", "ad")
LEVEL_JA = {"campaign": "キャンペーン", "adgroup": "広告グループ", "ad": "広告"}
SEARCH_REPORT_TYPE = {"campaign": "CAMPAIGN", "adgroup": "ADGROUP", "ad": "AD"}
LEVEL_FIELDS = {"campaign": ("CAMPAIGN_ID", "CAMPAIGN_NAME"),
                "adgroup": ("CAMPAIGN_ID", "CAMPAIGN_NAME", "ADGROUP_ID", "ADGROUP_NAME"),
                "ad": ("CAMPAIGN_ID", "CAMPAIGN_NAME", "ADGROUP_ID", "ADGROUP_NAME", "AD_ID", "AD_NAME")}
METRIC_FIELDS = {"search": ("IMPS", "CLICKS", "COST", "CONVERSIONS", "ALL_CONV", "CONV_VALUE"),
                 "display": ("IMPS", "CLICKS", "COST", "CONVERSIONS", "CONVERSIONS_VIA_AD_CLICK", "ALL_CONV", "CONV_VALUE")}
ACCOUNT_STATUS_JA = {"SERVING": "配信可能", "ENDED": "終了", "SUSPENDED": "停止"}  # ほかの値は原文のまま出す

POLL_INTERVAL = 2.0   # 公式 MCP と同じ（2 秒おき）
POLL_TIMEOUT = 60.0   # 公式 MCP と同じ（60 秒で終わらなければ止める）
RATE_WAIT = 30.0      # 0003 のとき（公式: 30 秒以上あける）
PAGE_SIZE = 500       # numberResults の最大（公式の定義で 1〜500）
MAX_PAGES = 20
MAX_REPORT_BYTES = 50 * 1024 * 1024
TOKEN_MARGIN = 60.0   # アクセストークンの期限の 60 秒前に作り直す

NOTES = {
    "推定": "コンバージョン数には、媒体が推定したコンバージョンが合算され、抜き出しも除外もできない（検索はウェブページのコンバージョンの "
            "2025-10-22 以降、ディスプレイはクリック経由の 2023-02-27 以降）。自社のデータと比べると多く出ることがある",
    "計上日": "コンバージョンは、きっかけのクリックの日（複数なら最後のクリックの日）に付く。直近の日の件数は後から増える",
    "まだ動く": "当日分は暫定。ディスプレイは翌朝 5 時（日本時間）前後に確定する。日次の表は、直近の日を取り直して上書きする",
    "ディスプレイのコンバージョン": "ディスプレイの「コンバージョン」は、クリック後と、動画を 10 秒以上見た後の両方を含む。"
                                  "クリック後だけは「コンバージョン（クリック経由）」。媒体をまたいで並べるならクリック経由を使う",
    "費用": "検索のコストは整数、ディスプレイのコストは小数で返る。ここでは円に丸める。税込みか税抜きかは公式に記載なし（未確認）",
    "率": "CTR・CPC・CVR・CPA は、API の率の列ではなく、件数から計算した",
    "確かめの度合い": "本物のアカウントでは未確認（公式の仕様と模擬の応答のテストで作った）",
}


class LineYahooError(ConnectorError):
    """利用者に見せてよい文だけを持つ（鍵・トークンは入れない）。"""


# (method, url, headers, 本文) -> (HTTP の状態, 応答のヘッダー, 応答の本文)。テストで差し替える。
Send = Callable[[str, str, Dict[str, str], bytes], Tuple[int, Dict[str, str], bytes]]


# ---------------- 設定（許可リスト・鍵のファイル） ----------------

def normalize_account_id(v: str) -> str:
    """search:数字 か display:数字 にそろえる（媒体を付けないと、検索とディスプレイの区別がつかないので断る）。"""
    s = str(v or "").strip().lower().replace("：", ":")
    m = re.fullmatch(r"(search|display)\s*:\s*(\d{4,20})", s)
    if not m:
        raise ValueError("LINEヤフー広告の ID は「search:数字」か「display:数字」で書く（検索とディスプレイで ID が別のため）。"
                         f"受け取った値: {v!r}")
    return f"{m.group(1)}:{m.group(2)}"


def split_id(account_id: str) -> Tuple[str, str]:
    media, num = normalize_account_id(account_id).split(":")
    return media, num


SECRET = Secret(ENV_TOKEN_FILE, "LINEヤフー広告の",
                "LINEヤフー広告 API のクライアント ID・クライアントシークレット・更新トークンを JSON で書いたファイルを作り、"
                "chmod 600 にして、この道具のフォルダの外に置く（README の「LINEヤフー広告を読む」）",
                json_keys=("refresh_token",))
ALLOW = Allowlist(ENV_ALLOWED, "LINEヤフー広告の", normalize_account_id, "ochinana-ads-connect check --media lineyahoo")

SETUP = ("①LINEヤフー広告 API の申し込み（ルート MCC の管理権限のビジネス ID で、管理画面の「ツール」から。無料） "
         "②API 管理ツールでアプリを登録（クライアント ID・シークレット） ③広告アカウントの「参照権限」だけを持つビジネス ID で認可し、"
         "更新トークンを得る（読むだけの二重の守り） "
         f"④その 3 つを書いた JSON の場所を {ENV_TOKEN_FILE} に入れる ⑤許可リスト（{ENV_ALLOWED}）。手順は README の「LINEヤフー広告を読む」")

REQUIRED_KEYS = ("client_id", "client_secret", "refresh_token")


def load_credentials(error: type = LineYahooError) -> Dict[str, str]:
    """鍵の JSON を読む（呼ぶ直前だけ）。中身は返り値として使うだけで、文には入れない。"""
    st = SECRET.status()
    if st.get("ファイル") != "ある":
        raise error(f"{SECRET.label}鍵のファイルが無い。" + st.get("直し方", ""))
    try:
        info = json.loads(Path(os.environ[ENV_TOKEN_FILE]).expanduser().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise error("鍵のファイルの JSON が読めない（中身は表示しない）") from None
    if not isinstance(info, dict):
        raise error("鍵のファイルの形が違う。{\"client_id\": …, \"client_secret\": …, \"refresh_token\": …} の JSON にする（中身は表示しない）")
    missing = [k for k in REQUIRED_KEYS if not str(info.get(k) or "").strip()]
    if missing:
        raise error(f"鍵のファイルに {'・'.join(missing)} が無い（中身は表示しない）")
    return {k: str(info[k]).strip() for k in REQUIRED_KEYS}


def base_account_id(media: str, account: str) -> str:
    """x-z-base-account-id に入れる ID。環境変数が無ければ、広告アカウントの ID そのもの（ビジネス ID が直接の権限を持つとき）。"""
    v = os.environ.get(ENV_BASE[media], "").strip()
    if not v:
        return account
    if not re.fullmatch(r"\d{4,20}", v):
        raise ValueError(f"{ENV_BASE[media]} は数字だけで書く")
    return v


def api_version() -> str:
    v = os.environ.get(ENV_API_VERSION, DEFAULT_API_VERSION).strip()
    if not re.fullmatch(r"v\d{2}", v):
        raise ValueError(f"{ENV_API_VERSION} は v20 のように書く")
    return v


# ---------------- 決まった URL にだけ POST する呼び出し ----------------

def _http_send(method: str, url: str, headers: Dict[str, str], body: bytes) -> Tuple[int, Dict[str, str], bytes]:
    """本物の送り方。Client.guard を通ったものだけを受ける。"""
    req = urllib.request.Request(url, data=body, headers={"User-Agent": _base.USER_AGENT, **headers}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as res:  # noqa: S310  送る先は guard で決まった URL だけ
            return res.status, {k.lower(): v for k, v in res.headers.items()}, res.read(MAX_REPORT_BYTES + 1)
    except urllib.error.HTTPError as ex:
        return ex.code, {k.lower(): v for k, v in (ex.headers or {}).items()}, ex.read() or b""


ERROR_HINTS = {
    "0003": "呼び出しの上限（1 秒あたり）に達した。30 秒以上あけて呼ぶ",
    "0098": "権限が足りない。認可したビジネス ID がこの広告アカウントの権限を持つか、x-z-base-account-id"
            f"（{ENV_BASE['search']}・{ENV_BASE['display']}）が合っているかを確かめる",
}


def _errors_of(data) -> List[dict]:
    """応答の errors（上の段・rval・rval.values の各段）を集める。"""
    out: List[dict] = []
    if not isinstance(data, dict):
        return out
    boxes = [data]
    rval = data.get("rval")
    if isinstance(rval, dict):
        boxes.append(rval)
        boxes += [v for v in (rval.get("values") or []) if isinstance(v, dict)]
    for b in boxes:
        for e in b.get("errors") or []:
            if isinstance(e, dict):
                out.append(e)
    return out


def explain_errors(errors: List[dict], status: int, secrets: Tuple[str, ...]) -> str:
    parts = []
    hint = ""
    for e in errors[:3]:
        code = str(e.get("code") or "")
        msg = str(e.get("message") or "")
        for s in secrets:
            msg = scrub(msg, s)
        parts.append(f"{code} {msg[:200]}".strip())
        hint = hint or ERROR_HINTS.get(code, "")
    if not hint and status == 401:
        hint = "トークンが無効か期限切れ。更新トークンを作り直し、鍵のファイルを書き換える"
    if not hint and status == 403:
        hint = ERROR_HINTS["0098"]
    return (f"LINEヤフー広告の API のエラー（HTTP {status}）: " + ("／".join(parts) or "詳しい文が無い")
            + (f" 直し方: {hint}" if hint else ""))


class Client:
    """決まった URL にだけ POST する。send・sleep・clock はテストで差し替える。"""

    def __init__(self, send: Optional[Send] = None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic, poll_interval: float = POLL_INTERVAL,
                 poll_timeout: float = POLL_TIMEOUT):
        self.send = send or _http_send
        self.sleep = sleep
        self.clock = clock
        self.poll_interval = poll_interval
        self.poll_timeout = poll_timeout
        self.version = api_version()
        self._token: str = ""
        self._token_until = 0.0
        self._secrets: Tuple[str, ...] = ()
        self.calls = 0
        self.waited = 0.0
        self.notes: List[str] = []  # 利用者に知らせる注意（レポートのジョブを消せなかったなど）

    # --- 守り ---
    def guard(self, method: str, url: str) -> None:
        """送る前の守り。形に合わない URL・ほかのメソッドは、送らずに断る。"""
        if method != "POST":
            raise ValueError(f"{method} は送らない（LINEヤフー広告 API は決まった読み取りの操作の POST だけ）")
        if urllib.parse.urlsplit(url).query:
            raise ValueError("URL に引数を付けない（鍵・トークンは本文かヘッダーで送る）")
        if url == TOKEN_URL:
            return
        if not any(re.fullmatch(p, url) for p in POST_ROUTES):
            raise ValueError(f"POST を送ってよい URL の形ではないので送らない: {url}")

    def url(self, media: str, operation: str) -> str:
        if media not in HOSTS or operation not in OPERATIONS:
            raise ValueError(f"呼ぶ先の形が違う: {media} {operation}")
        return f"{HOSTS[media]}/{self.version}/{operation}"

    def _post(self, url: str, headers: Dict[str, str], body: bytes) -> Tuple[int, Dict[str, str], bytes]:
        self.guard("POST", url)
        try:
            status, h, raw = self.send("POST", url, headers, body)
        except Exception as ex:  # 通信の失敗。文には鍵を入れない
            raise LineYahooError(f"LINEヤフー広告の API につながらなかった（{type(ex).__name__}）") from None
        self.calls += 1
        if len(raw or b"") > MAX_REPORT_BYTES:
            raise LineYahooError("応答が大きすぎる。期間を短くするか、level を上げる")
        return status, h, raw or b""

    # --- トークン ---
    def access_token(self) -> str:
        """更新トークンから 1 時間のアクセストークンを作る（メモリにだけ置く）。"""
        if self._token and self.clock() < self._token_until:
            return self._token
        creds = load_credentials()
        self._secrets = tuple(v for v in creds.values() if v)
        body = urllib.parse.urlencode({"grant_type": "refresh_token", **creds}).encode()
        status, _, raw = self._post(TOKEN_URL, {"Content-Type": "application/x-www-form-urlencoded",
                                                "Accept": "application/json"}, body)
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
        except ValueError:
            data = {}
        tok = str(data.get("access_token") or "") if isinstance(data, dict) else ""
        if status >= 400 or not tok:
            err = str(data.get("error") or "") if isinstance(data, dict) else ""
            desc = str(data.get("error_description") or "") if isinstance(data, dict) else ""
            for s in self._secrets:
                desc = scrub(desc, s)
            raise LineYahooError(f"LINEヤフー広告のトークンを作れなかった（HTTP {status}" + (f"、{err}" if err else "") + "）"
                                 + (f": {desc[:200]}" if desc else "")
                                 + "。直し方: 更新トークンが取り消されていないか、アプリ（クライアント ID）が消えていないか"
                                   "（6 か月使わないと消えることがある）を確かめ、作り直して鍵のファイルを書き換える")
        self._token = tok
        self._secrets = self._secrets + (tok,)
        try:
            ttl = float(data.get("expires_in") or 3600)
        except (TypeError, ValueError):
            ttl = 3600.0
        self._token_until = self.clock() + max(60.0, ttl - TOKEN_MARGIN)
        return tok

    # --- 操作 ---
    def call(self, media: str, operation: str, body: dict, base_account: Optional[str] = None, raw: bool = False):
        """操作を 1 つ呼ぶ。raw=True なら本文のバイト列を返す（download）。0003 のときは 30 秒待って 1 回だけ呼び直す。"""
        url = self.url(media, operation)
        for attempt in range(2):
            token = self.access_token()
            headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                       "Accept": "text/csv, application/json" if raw else "application/json"}
            if base_account:
                headers["x-z-base-account-id"] = str(base_account)
            status, _, data_raw = self._post(url, headers, json.dumps(body).encode("utf-8"))
            if raw and status < 400 and not data_raw.lstrip().startswith(b"{"):
                return data_raw
            try:
                data = json.loads(data_raw.decode("utf-8-sig") or "{}")
            except ValueError:
                raise LineYahooError(f"LINEヤフー広告の API の応答が読めなかった（HTTP {status}）") from None
            errors = _errors_of(data)
            if errors and any(str(e.get("code")) == "0003" for e in errors) and attempt == 0:
                self.sleep(RATE_WAIT)
                self.waited += RATE_WAIT
                continue
            if status >= 400 or (isinstance(data, dict) and data.get("errors")):
                raise LineYahooError(explain_errors(errors, status, self._secrets))
            if raw:
                raise LineYahooError("レポートのファイルの代わりに JSON が返った（中身の形が想定と違う）")
            return data
        raise LineYahooError(explain_errors([{"code": "0003", "message": "Frequency limit exceeded."}], 403, self._secrets))

    def values(self, media: str, operation: str, body: dict, base_account: Optional[str] = None) -> List[dict]:
        """get の操作を、startIndex を進めて全部読む。値ごとの errors はそのまま返す（呼ぶ側で読む）。"""
        out: List[dict] = []
        start = 1
        for _ in range(MAX_PAGES):
            data = self.call(media, operation, {**body, "startIndex": start, "numberResults": PAGE_SIZE}, base_account)
            rval = data.get("rval") or {}
            page = [v for v in (rval.get("values") or []) if isinstance(v, dict)]
            out += page
            total = int(rval.get("totalNumEntries") or 0)
            start += len(page)
            if not page or start > total:
                return out
        raise LineYahooError(f"件数が多すぎる（{MAX_PAGES} ページで止めた）")

    def limits(self) -> dict:
        out: dict = {"呼んだ回数": self.calls, "上限": "レポート系・アカウント系は 1 秒に 5 件まで（公式）"}
        if self.waited:
            out["待った秒数"] = self.waited
        return out


def _client(client: Optional[Client]) -> Client:
    return client or Client()


# ---------------- 値の読み方 ----------------

def _num(v) -> Optional[float]:
    if v is None:
        return None
    s = str(v).strip().replace(",", "")
    if s in ("", "--", "-"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _money(v: Optional[float]) -> Optional[int]:
    return None if v is None else int(round(v))


def _ratio(a: Optional[float], b: Optional[float], scale: float = 1.0, nd: int = 2) -> Optional[float]:
    return round(a / b * scale, nd) if a is not None and b else None


def _day(v: str) -> str:
    s = str(v or "").strip()
    if re.fullmatch(r"\d{8}", s):
        return f"{s[:4]}-{s[4:6]}-{s[6:]}"
    m = re.fullmatch(r"(\d{4})[/.-](\d{1,2})[/.-](\d{1,2})", s)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return s


def _metrics(m: Dict[str, Optional[float]], media: str) -> dict:
    imp, clicks, cost = m.get("IMPS") or 0, m.get("CLICKS") or 0, m.get("COST") or 0
    conv = m.get("CONVERSIONS")
    out = {
        "表示": int(imp), "クリック": int(clicks), "CTR（%）": _ratio(clicks, imp, 100),
        "CPC": _money(cost / clicks) if clicks else None, "費用": _money(cost),
        "コンバージョン": round(conv, 2) if conv is not None else None,
        "CVR（%）": _ratio(conv, clicks, 100), "CPA": _money(cost / conv) if conv else None,
    }
    if media == "display":
        cc = m.get("CONVERSIONS_VIA_AD_CLICK")
        out["コンバージョン（クリック経由）"] = round(cc, 2) if cc is not None else None
    allc, val = m.get("ALL_CONV"), m.get("CONV_VALUE")
    out["コンバージョン（全て）"] = round(allc, 2) if allc is not None else None
    out["コンバージョンの価値"] = _money(val)
    return out


def parse_report_csv(raw: bytes, fields: Tuple[str, ...]) -> List[Dict[str, str]]:
    """download の CSV を、項目名（fields の順）をキーにした辞書の列にする。見出しの言葉ではなく並びで結ぶ。"""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise LineYahooError("レポートの文字コードが UTF-8 ではなかった") from None
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        raise LineYahooError("レポートが空だった（見出しの行も無い）")
    head, body = rows[0], rows[1:]
    if len(head) != len(fields):
        raise LineYahooError(f"レポートの列の数が頼んだ項目の数と違う（{len(head)} と {len(fields)}）")
    out = []
    for r in body:
        if not any(x.strip() for x in r):
            continue
        if len(r) != len(fields):
            raise LineYahooError("レポートの行の列の数がそろっていない")
        out.append(dict(zip(fields, r)))
    return out


def _single_definition(data: dict, what: str) -> dict:
    vals = ((data.get("rval") or {}).get("values") or [])
    if len(vals) != 1 or not isinstance(vals[0], dict):
        raise LineYahooError(f"レポートの{what}の応答の形が想定と違う")
    v = vals[0]
    if v.get("operationSucceeded") is not True:
        raise LineYahooError(explain_errors(_errors_of({"errors": v.get("errors") or []}), 200, ()) if v.get("errors")
                             else f"レポートの{what}に失敗した（詳しい文が無い）。項目・期間を確かめる")
    d = v.get("reportDefinition")
    if not isinstance(d, dict):
        raise LineYahooError(f"レポートの{what}の応答に reportDefinition が無い")
    return d


def report_definition(media: str, level: str, start: str, end: str, daily: bool) -> Tuple[dict, Tuple[str, ...]]:
    fields = (("DAY",) if daily else ()) + LEVEL_FIELDS[level] + METRIC_FIELDS[media]
    d = {"reportName": f"ochinana-ads-read-{level}{'-daily' if daily else ''}", "fields": list(fields),
         "reportDateRangeType": "CUSTOM_DATE",
         "dateRange": {"startDate": start.replace("-", ""), "endDate": end.replace("-", "")},
         "reportDownloadFormat": "CSV", "reportDownloadEncode": "UTF8", "reportCompressType": "NONE",
         "reportLanguage": "EN", "reportSkipColumnHeader": "FALSE", "reportSkipReportSummary": "TRUE"}
    if media == "search":
        d["reportType"] = SEARCH_REPORT_TYPE[level]  # ディスプレイは種類を指定しない（項目で階層が決まる）
    return d, fields


def fetch_report(c: Client, media: str, account: str, level: str, start: str, end: str, daily: bool) -> List[Dict[str, str]]:
    """add（ジョブを作る）→ get（COMPLETED を待つ）→ download（CSV）。"""
    base = base_account_id(media, account)
    definition, fields = report_definition(media, level, start, end, daily)
    added = _single_definition(c.call(media, "ReportDefinitionService/add",
                                      {"accountId": int(account), "operand": [definition]}, base), "作成")
    job = added.get("reportJobId")
    if not isinstance(job, int):
        raise LineYahooError("レポートのジョブの ID が返らなかった")
    try:
        return _wait_and_download(c, media, account, base, job, fields)
    finally:
        _remove_job(c, media, account, base, job)


def _remove_job(c: Client, media: str, account: str, base, job: int) -> None:
    """add で作ったレポートのジョブを消す（アカウントにたまらないように）。消せなくても読んだ結果は返す。

    本文の形 {"accountId", "operand": [{"reportJobId"}]} は公式の OpenAPI の定義（design/v20/reportdefinition、2026-12-01 確認）。
    消すのは、この呼び出しで作った reportJobId だけ。
    """
    try:
        c.call(media, "ReportDefinitionService/remove", {"accountId": int(account), "operand": [{"reportJobId": int(job)}]}, base)
    except LineYahooError:
        c.notes.append(f"レポートのジョブ {job} を消せなかった。管理画面のレポートの一覧に残っていたら、手で消す")


def _wait_and_download(c: Client, media: str, account: str, base, job: int, fields) -> List[Dict[str, str]]:
    deadline = c.clock() + c.poll_timeout
    while True:
        d = _single_definition(c.call(media, "ReportDefinitionService/get",
                                      {"accountId": int(account), "reportJobIds": [job], "startIndex": 1, "numberResults": 1},
                                      base), "状態の確かめ")
        st = d.get("reportJobStatus")
        if st == "COMPLETED":
            break
        if st not in ("WAIT", "IN_PROGRESS"):
            detail = f"（{d.get('reportJobErrorDetail')}）" if d.get("reportJobErrorDetail") else ""
            raise LineYahooError(f"レポートのジョブが {st} で終わった{detail}。期間を短くするか、level を上げる")
        if c.clock() >= deadline:
            raise LineYahooError(f"レポートが {int(c.poll_timeout)} 秒で終わらなかった。期間を短くするか、level を上げて、もう一度呼ぶ")
        c.sleep(c.poll_interval)
    raw = c.call(media, "ReportDefinitionService/download", {"accountId": int(account), "reportJobId": job}, base, raw=True)
    return parse_report_csv(raw, fields)


# ---------------- 道具の中身 ----------------

def _check_level(level: str) -> str:
    if level not in LEVELS:
        raise ValueError(f"level は {' / '.join(LEVELS)} のどれか（受け取った値: {level!r}）")
    return level


def _row(r: Dict[str, str], media: str, level: str, daily: bool) -> dict:
    d: dict = {}
    if daily:
        d["日付"] = _day(r.get("DAY", ""))
    d["キャンペーン"] = r.get("CAMPAIGN_NAME")
    d["キャンペーン ID"] = r.get("CAMPAIGN_ID")
    if level in ("adgroup", "ad"):
        d["広告グループ"] = r.get("ADGROUP_NAME")
    if level == "ad":
        d["広告"] = r.get("AD_NAME")
        d["広告 ID"] = r.get("AD_ID")
    d.update(_metrics({k: _num(r.get(k)) for k in METRIC_FIELDS[media]}, media))
    return d


def _totals(raw: List[Dict[str, str]], media: str) -> dict:
    sums: Dict[str, Optional[float]] = {}
    for k in METRIC_FIELDS[media]:
        vals = [_num(r.get(k)) for r in raw]
        vals = [v for v in vals if v is not None]
        sums[k] = sum(vals) if vals else None
    return _metrics(sums, media)


def _head(account: str, start: str, end: str, unit: str) -> dict:
    media, num = split_id(account)
    return {"対象アカウント": f"LINEヤフー {MEDIA_JA[media]} {num}", "期間": f"{start}〜{end}（日本時間の日付）", "単位": unit}


def _notes(media: str) -> dict:
    n = dict(NOTES)
    if media == "search":
        n.pop("ディスプレイのコンバージョン", None)
    return n


def list_accounts(client: Optional[Client] = None) -> dict:
    """許可リストの広告アカウントの名前・状態（AccountService/get。許可リストの ID だけを指定して読む）。"""
    ids = ALLOW.ids()
    if not ids:
        raise ValueError(ALLOW.empty_message())
    c = _client(client)
    rows = []
    for aid in ids:
        media, num = split_id(aid)
        try:
            vals = c.values(media, "AccountService/get", {"accountIds": [int(num)]}, base_account_id(media, num))
            acc = next((v.get("account") for v in vals if isinstance(v.get("account"), dict)
                        and str(v["account"].get("accountId")) == num), None)
            if acc is None:
                rows.append({"ID": aid, "読めない理由": "この広告アカウントが応答に無かった。ベースアカウント"
                                                    f"（{ENV_BASE[media]}）と権限を確かめる"})
                continue
            st = str(acc.get("accountStatus") or "")
            rows.append({"ID": aid, "媒体": MEDIA_JA[media], "名前": acc.get("accountName"),
                         "状態": ACCOUNT_STATUS_JA.get(st, st or "不明"), "配信の状況（原文）": acc.get("deliveryStatus"),
                         "テスト用": acc.get("isTestAccount") == "TRUE", "通貨": "JPY"})
        except LineYahooError as ex:
            rows.append({"ID": aid, "読めない理由": str(ex)})
    return {"対象アカウント": f"LINEヤフー広告の許可リストの {len(ids)} 件", "期間": "指定なし（いまの設定）",
            "単位": "広告アカウント", "アカウント": rows, "呼び出しの上限": c.limits()}


def performance(account_id: str, start: str, end: str, level: str = "campaign", top_n: int = 20,
                client: Optional[Client] = None, out_dir: Optional[Path] = None) -> dict:
    """期間の合計（キャンペーン／広告グループ／広告 1 つごと）。"""
    from .. import convert, gaql
    from ..config import out_dir as _out

    aid = ALLOW.require(account_id)
    gaql.validate_period(start, end)
    _check_level(level)
    top_n = convert.clamp_top_n(top_n, 20, 100)
    media, num = split_id(aid)
    c = _client(client)
    raw = fetch_report(c, media, num, level, start, end, daily=False)
    rows = sorted((_row(r, media, level, False) for r in raw), key=lambda r: -(r["費用"] or 0))
    out = {**_head(aid, start, end, f"{LEVEL_JA[level]} 1 つごとの期間合計。金額は円"),
           "件数": {"行": len(rows), "表示した行": min(top_n, len(rows))},
           "合計": _totals(raw, media) if rows else "この期間に配信が無い"}
    out["行"] = rows[:top_n] if rows else "まだ無い（この期間に配信が無い）"
    if len(rows) > top_n:
        path = (out_dir or _out()) / f"lineyahoo_performance_{media}_{num}_{level}_{start}_{end}.csv"
        out["全件の CSV"] = convert.write_csv(path, rows)
    out["注記"] = _notes(media)
    if c.notes:
        out["注意"] = c.notes
    out["呼び出しの上限"] = c.limits()
    return out


def daily(account_id: str, start: str, end: str, level: str = "campaign", client: Optional[Client] = None,
          out_dir: Optional[Path] = None) -> dict:
    """日 × キャンペーン／広告グループ／広告。下の表は 1 日ごとの合計。全件は CSV。"""
    from .. import convert, gaql
    from ..config import out_dir as _out

    aid = ALLOW.require(account_id)
    gaql.validate_period(start, end)
    _check_level(level)
    media, num = split_id(aid)
    c = _client(client)
    raw = fetch_report(c, media, num, level, start, end, daily=True)
    rows = sorted((_row(r, media, level, True) for r in raw), key=lambda r: (r["日付"] or "", -(r["費用"] or 0)))
    by_day: Dict[str, List[Dict[str, str]]] = {}
    for r in raw:
        by_day.setdefault(_day(r.get("DAY", "")), []).append(r)
    days = [{"日付": d, **_totals(rs, media)} for d, rs in sorted(by_day.items())]
    out = {**_head(aid, start, end, f"1 日 × {LEVEL_JA[level]} 1 つごと。下の表は 1 日ごとの合計。金額は円"),
           "件数": {"行": len(rows), "日": len(days)}}
    out["日別の合計"] = days or "まだ無い（この期間に配信が無い）"
    if rows:
        path = (out_dir or _out()) / f"lineyahoo_daily_{media}_{num}_{level}_{start}_{end}.csv"
        out["全件の CSV"] = convert.write_csv(path, rows)
    out["注記"] = _notes(media)
    if c.notes:
        out["注意"] = c.notes
    out["呼び出しの上限"] = c.limits()
    return out


# ---------------- つなぐ・確かめる ----------------

def discover(client: Optional[Client] = None) -> List[dict]:
    """この鍵で読める広告アカウントの一覧（端末の connect check だけで使う。AI の道具からは呼ばない）。
    BaseAccountService/get でベースアカウントを取り、その下の AccountService/get を読む。"""
    c = _client(client)
    rows: List[dict] = []
    seen = set()
    for media in MEDIA:
        bases = c.values(media, "BaseAccountService/get", {})
        for b in bases:
            ba = b.get("account") if isinstance(b.get("account"), dict) else {}
            bid = str(ba.get("accountId") or "")
            if not bid:
                continue
            for v in c.values(media, "AccountService/get", {}, bid):
                a = v.get("account") if isinstance(v.get("account"), dict) else {}
                num = str(a.get("accountId") or "")
                if not num or f"{media}:{num}" in seen or a.get("isMccAccount") == "TRUE":
                    continue
                seen.add(f"{media}:{num}")
                st = str(a.get("accountStatus") or "")
                note = "" if bid == num else f"（ベースアカウント {bid}。{ENV_BASE[media]}={bid} も設定に足す）"
                rows.append({"ID": f"{media}:{num}", "表示 ID": f"{MEDIA_JA[media]} {num}",
                             "名前": f"{a.get('accountName') or ''}{note}", "通貨": "JPY",
                             "状態": "有効" if st == "SERVING" else ACCOUNT_STATUS_JA.get(st, st)})
    return rows


def _key_step() -> dict:
    """鍵の JSON の形だけを見る（値は出さない）。"""
    try:
        load_credentials()
    except LineYahooError as ex:
        return {"段": "1-2. 鍵の形", "結果": "直す", "理由": str(ex)}
    return {"段": "1-2. 鍵の形", "結果": "よい", "持っている項目": list(REQUIRED_KEYS),
            "注記": "スコープは yahooads の 1 つだけで、読み取り専用のスコープは無い。認可したビジネス ID を広告アカウントの"
                    "「参照権限」だけにすると、道具のコード（読むだけ）と合わせて二重の守りになる"}


def check(client: Optional[Client] = None) -> dict:
    """check_connection の LINEヤフー広告の部分。鍵のファイル → 鍵の形 → 許可リスト → 各広告アカウント。"""
    steps: List[dict] = []
    stop = not_ready(SECRET, ALLOW, steps, SETUP, "LINEヤフー広告")
    if stop:
        return stop
    steps.insert(1, _key_step())
    if steps[1]["結果"] == "直す":
        return {"段": steps, "結論": "鍵のファイルを直す。理由を見る。"}
    acc = list_accounts(client)
    ok = all("読めない理由" not in r for r in acc["アカウント"])
    steps.append({"段": "3. 許可リストの広告アカウント", "結果": "よい" if ok else "直す", "アカウント": acc["アカウント"]})
    return {"段": steps, "結論": ("LINEヤフー広告もつながった（広告アカウントを読めた。数字は lineyahoo_get_performance で読む）。"
                                 if ok else "読めない広告アカウントがある。行の理由を見る。")}


CONNECTOR = register(Connector(
    name="lineyahoo", label="LINEヤフー広告", secret=SECRET, allowlist=ALLOW, setup=SETUP, check=check, discover=discover,
    tools=("lineyahoo_list_accounts", "lineyahoo_get_performance", "lineyahoo_get_daily"),
))
