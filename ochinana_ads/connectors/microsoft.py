"""Microsoft 広告（Bing Ads API v13 の REST）を読むだけの部品（2026-11-30）。

本物のアカウントでは未確認。公式の仕様と、模擬の応答のテストで作った。

守り:
- 読み取りの操作も、公式の REST では POST（下の出どころ）。base.py の GetClient（GET だけ）では読めないので、
  このファイルの Client が「決まった URL にだけ POST する」形で送る。送ってよいのは POST_ROUTES の 3 つ
  （AccountsInfo/Query = GetAccountsInfo、GenerateReport/Submit、GenerateReport/Poll）と、トークンの発行（TOKEN_URL）だけ。
  SubmitGenerateReport は「レポートの作成の依頼」で、広告の設定は変えない。
- レポートのファイルは、Poll が返す ReportDownloadUrl から GET で落とす（5 分だけ使える、署名つきの URL）。
  公式は「この URL のドメインに頼らない（変わりうる）」と書くので、ドメインは固定しない代わりに、
  https だけ・IP の直書きは断る・**鍵もトークンも付けずに**送る（base.http_get）。URL は返り値・エラーの文に出さない。
- 鍵は環境変数 ADS_MICROSOFT_TOKEN_FILE が指す JSON（client_id・refresh_token・developer_token・customer_id、
  Web アプリとして登録したときは client_secret も）。中身は呼ぶ直前にだけ読む。アクセストークンはメモリにだけ置く。
  トークンの発行で新しい更新トークンが返ったときは、公式の指示（古いものを捨てて置き換える）どおり、同じファイルの
  refresh_token だけを書き換える（権限は 600、置き換えは一度に）。値は返り値・エラーの文・CSV・URL に出さない。
- 読んでよい広告アカウントは環境変数 ADS_ALLOWED_MICROSOFT_ACCOUNT_IDS（アカウント ID の数字のカンマ区切り。
  管理画面に出る英数字の「アカウント番号」ではない）。リストに無い ID は、API を呼ぶ前に断る。ID はコードに書かない。
- 読むだけにする二重の守り: 認可に使う Microsoft 広告のユーザーを「閲覧者（Viewer）」の役割にする（README の手順）。

出どころ（2026-11-30 に確認）:
- SubmitGenerateReport: POST https://reporting.api.bingads.microsoft.com/Reporting/v13/GenerateReport/Submit。
  ヘッダーは Authorization（Bearer）・CustomerAccountId・CustomerId・DeveloperToken。本文は ReportRequest（"Type" で種類）。
  https://learn.microsoft.com/en-us/advertising/reporting-service/submitgeneratereport?view=bingads-13
- PollGenerateReport: POST …/Reporting/v13/GenerateReport/Poll。応答は ReportRequestStatus（ReportDownloadUrl・Status）。
  https://learn.microsoft.com/en-us/advertising/reporting-service/pollgeneratereport?view=bingads-13
- ReportDownloadUrl は 5 分有効、ドメインに頼らない、ZIP 圧縮、Status が Success でもデータが無ければ空:
  https://learn.microsoft.com/en-us/advertising/reporting-service/reportrequeststatus?view=bingads-13
- 流れ（Pending の間は Poll、Success なら URL から落とす。Pending と Success 以外は失敗）:
  https://learn.microsoft.com/en-us/advertising/guides/request-download-report?view=bingads-13
- GetAccountsInfo: POST https://clientcenter.api.bingads.microsoft.com/CustomerManagement/v13/AccountsInfo/Query。
  ヘッダーは Authorization・DeveloperToken。応答は AccountsInfo（Id・Name・Number・AccountLifeCycleStatus・PauseReason）。
  https://learn.microsoft.com/en-us/advertising/customer-management-service/getaccountsinfo?view=bingads-13
- トークン: POST https://login.microsoftonline.com/common/oauth2/v2.0/token（本文は x-www-form-urlencoded、
  grant_type=refresh_token、scope は https://ads.microsoft.com/msads.manage と offline_access）。新しい更新トークンが
  返ることがあり、そのときは古いものを捨てる。公開クライアントの更新トークンは 90 日など:
  https://learn.microsoft.com/en-us/advertising/guides/authentication-oauth-get-tokens?view=bingads-13
- 列: Conversions と AllConversions は 2022 に廃止（0 が返る）。ConversionsQualified・AllConversionsQualified を使う。
  TimePeriod は Daily のとき yyyy-mm-dd。Summary のときは TimePeriod を入れない:
  https://learn.microsoft.com/en-us/advertising/reporting-service/adperformancereportcolumn?view=bingads-13
  https://learn.microsoft.com/en-us/advertising/reporting-service/campaignperformancereportcolumn?view=bingads-13
  https://learn.microsoft.com/en-us/advertising/guides/reports?view=bingads-13
- 上限: Reporting は SubmitGenerateReport の同時の数に内部の上限（エラー 207 ConcurrentRequestOverLimit）。
  117 CallRateExceeded は 60 秒あける:
  https://learn.microsoft.com/en-us/advertising/guides/services-protocol?view=bingads-13
- 役割: Viewer は「読み取りだけ。全サービスの読み取りの操作が使える」。開発者トークンは Super Admin が申請:
  https://learn.microsoft.com/en-us/advertising/guides/account-hierarchy-permissions?view=bingads-13
  https://learn.microsoft.com/en-us/advertising/guides/get-started?view=bingads-13

未確認:
- REST のエラーの応答の形（公式の頁に JSON の例が無い）。OperationErrors・BatchErrors・Errors の Code・ErrorCode・Message
  と TrackingId を拾う形で読む。
- Viewer の役割で SubmitGenerateReport が通るか（公式の表は「読み取りの操作は全部」。レポートの依頼が読み取りに数えられるかは未確認）。
- 日の区切りの時間帯（ReportTimeZone は「今日」を決めるのに使うと書かれ、ここでは OsakaSapporoTokyo を送る。
  行の日付がどの時間帯で区切られるかは未確認）。
- ReportRequestId の有効期間（SubmitGenerateReport の頁は 1 日、流れの頁は 2 日と書く）。ここでは 1 回の呼び出しの中で使い切る。
"""
from __future__ import annotations

import csv
import io
import ipaddress
import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from .base import Allowlist, Connector, ConnectorError, Secret, http_get, not_ready, register, scrub
from . import base as _base

ENV_TOKEN_FILE = "ADS_MICROSOFT_TOKEN_FILE"
ENV_ALLOWED = "ADS_ALLOWED_MICROSOFT_ACCOUNT_IDS"

TOKEN_URL = "https://login.microsoftonline.com/common/oauth2/v2.0/token"
SCOPE = "https://ads.microsoft.com/msads.manage offline_access"
ACCOUNTS_URL = "https://clientcenter.api.bingads.microsoft.com/CustomerManagement/v13/AccountsInfo/Query"
SUBMIT_URL = "https://reporting.api.bingads.microsoft.com/Reporting/v13/GenerateReport/Submit"
POLL_URL = "https://reporting.api.bingads.microsoft.com/Reporting/v13/GenerateReport/Poll"
# POST を送ってよい URL（完全に一致するものだけ）
POST_ROUTES = (ACCOUNTS_URL, SUBMIT_URL, POLL_URL)

LEVELS = ("campaign", "adgroup", "ad")
LEVEL_JA = {"campaign": "キャンペーン", "adgroup": "広告グループ", "ad": "広告"}
REPORT_TYPE = {"campaign": "CampaignPerformanceReportRequest", "adgroup": "AdGroupPerformanceReportRequest",
               "ad": "AdPerformanceReportRequest"}
LEVEL_COLUMNS = {"campaign": ("AccountId", "CampaignId", "CampaignName"),
                 "adgroup": ("AccountId", "CampaignId", "CampaignName", "AdGroupId", "AdGroupName"),
                 "ad": ("AccountId", "CampaignId", "CampaignName", "AdGroupId", "AdGroupName", "AdId", "AdTitle", "AdType")}
METRIC_COLUMNS = ("CurrencyCode", "Impressions", "Clicks", "Spend", "ConversionsQualified", "AllConversionsQualified",
                  "Revenue", "AllRevenue")
REPORT_TIME_ZONE = "OsakaSapporoTokyo"

POLL_INTERVAL = 5.0
POLL_TIMEOUT = 120.0   # 公式は「ふつうは数分」。道具の 1 回の呼び出しで待つのはここまで
RATE_WAIT = 60.0       # 117 CallRateExceeded（公式: 60 秒あける）
MAX_REPORT_BYTES = 50 * 1024 * 1024
TOKEN_MARGIN = 60.0

NOTES = {
    "コンバージョン": "コンバージョンは ConversionsQualified（入札に使う目標だけ）、コンバージョン（全て）は AllConversionsQualified"
                    "（入札から外した目標も含む）。古い Conversions 列は 2022 に廃止され 0 が返るので使っていない",
    "まだ動く": "クリックの処理に最大 2 時間（コンバージョンは 3 時間）かかる。無効なトラフィックの調整は 1 週間以上あとに入ることがある。"
               "直近の日の数字は確定ではない",
    "日付": f"期間は ReportTimeZone={REPORT_TIME_ZONE}（日本時間）で指定した。行の日付の区切りの時間帯は公式で未確認",
    "率": "CTR・CPC・CVR・CPA は、API の率の列ではなく、件数から計算した",
    "確かめの度合い": "本物のアカウントでは未確認（公式の仕様と模擬の応答のテストで作った）",
}


class MicrosoftError(ConnectorError):
    """利用者に見せてよい文だけを持つ（鍵・トークン・ダウンロードの URL は入れない）。"""


Send = Callable[[str, str, Dict[str, str], bytes], Tuple[int, Dict[str, str], bytes]]
Fetch = Callable[[str, Dict[str, str]], Tuple[int, Dict[str, str], bytes]]


# ---------------- 設定（許可リスト・鍵のファイル） ----------------

def normalize_account_id(v: str) -> str:
    s = str(v or "").strip()
    if not re.fullmatch(r"\d{4,20}", s):
        raise ValueError("Microsoft 広告のアカウント ID は数字（管理画面の URL の aid=…）。英数字の「アカウント番号」ではない。"
                         f"受け取った値: {v!r}")
    return s


SECRET = Secret(ENV_TOKEN_FILE, "Microsoft 広告の",
                "client_id・refresh_token・developer_token・customer_id を JSON で書いたファイルを作り、chmod 600 にして、"
                "この道具のフォルダの外に置く（README の「Microsoft 広告を読む」）",
                json_keys=("refresh_token",))
ALLOW = Allowlist(ENV_ALLOWED, "Microsoft 広告の", normalize_account_id, "ochinana-ads-connect check --media microsoft")

SETUP = ("①Microsoft 広告の Super Admin が開発者トークンを申請する ②Microsoft Entra（Azure）でアプリを登録する "
         "③「閲覧者（Viewer）」の役割のユーザーで同意し、更新トークンを得る（読むだけの二重の守り） "
         f"④client_id・refresh_token・developer_token・customer_id を書いた JSON の場所を {ENV_TOKEN_FILE} に入れる "
         f"⑤許可リスト（{ENV_ALLOWED}）。手順は README の「Microsoft 広告を読む」")

REQUIRED_KEYS = ("client_id", "refresh_token", "developer_token")
OPTIONAL_KEYS = ("client_secret", "customer_id")


def load_credentials(error: type = MicrosoftError) -> Dict[str, str]:
    """鍵の JSON を読む（呼ぶ直前だけ）。中身は返り値として使うだけで、文には入れない。"""
    st = SECRET.status()
    if st.get("ファイル") != "ある":
        raise error(f"{SECRET.label}鍵のファイルが無い。" + st.get("直し方", ""))
    try:
        info = json.loads(Path(os.environ[ENV_TOKEN_FILE]).expanduser().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise error("鍵のファイルの JSON が読めない（中身は表示しない）") from None
    if not isinstance(info, dict):
        raise error("鍵のファイルの形が違う。JSON の辞書にする（中身は表示しない）")
    missing = [k for k in REQUIRED_KEYS if not str(info.get(k) or "").strip()]
    if missing:
        raise error(f"鍵のファイルに {'・'.join(missing)} が無い（中身は表示しない）")
    out = {k: str(info[k]).strip() for k in REQUIRED_KEYS}
    for k in OPTIONAL_KEYS:
        if str(info.get(k) or "").strip():
            out[k] = str(info[k]).strip()
    if "customer_id" in out and not re.fullmatch(r"\d{4,20}", out["customer_id"]):
        raise error("鍵のファイルの customer_id は数字（管理画面の URL の cid=…）にする")
    return out


def save_refresh_token(new: str) -> None:
    """新しい更新トークンを、同じファイルの refresh_token だけ書き換えて保存する（ほかの項目はそのまま。権限は 600）。"""
    path = Path(os.environ[ENV_TOKEN_FILE]).expanduser()
    info = json.loads(path.read_text(encoding="utf-8"))
    info["refresh_token"] = new
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".ochinana-ads-", suffix=".tmp")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


# ---------------- 決まった URL にだけ POST する呼び出し ----------------

def _http_send(method: str, url: str, headers: Dict[str, str], body: bytes) -> Tuple[int, Dict[str, str], bytes]:
    """本物の送り方。Client.guard を通ったものだけを受ける。"""
    req = urllib.request.Request(url, data=body, headers={"User-Agent": _base.USER_AGENT, **headers}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as res:  # noqa: S310  送る先は guard で決まった URL だけ
            return res.status, {k.lower(): v for k, v in res.headers.items()}, res.read()
    except urllib.error.HTTPError as ex:
        return ex.code, {k.lower(): v for k, v in (ex.headers or {}).items()}, ex.read() or b""


ERROR_HINTS = {
    105: "鍵（アクセストークンか開発者トークン）が、本番の環境のものではない。作り直して鍵のファイルを書き換える",
    106: "このユーザーに、この広告アカウントの権限が無い。Microsoft 広告の管理画面でユーザーの役割と、使えるアカウントを確かめる",
    109: "アクセストークンの期限が切れた。もう一度呼ぶ（作り直す）",
    117: "1 分あたりの呼び出しの上限に達した。60 秒あけて呼ぶ",
    207: "同時に頼めるレポートの数の上限に達した。前のレポートが終わるのを待ってから呼ぶ",
    2004: "まだ処理が終わっていないデータがある",
}


def _errors_of(data) -> List[dict]:
    out: List[dict] = []
    if not isinstance(data, dict):
        return out
    for k in ("OperationErrors", "BatchErrors", "Errors"):
        for e in data.get(k) or []:
            if isinstance(e, dict):
                out.append(e)
    return out


def explain_errors(data, status: int, secrets: Tuple[str, ...]) -> str:
    errors = _errors_of(data)
    parts = []
    hint = ""
    for e in errors[:3]:
        code = e.get("Code")
        msg = str(e.get("Message") or "")
        for s in secrets:
            msg = scrub(msg, s)
        parts.append(f"{code} {e.get('ErrorCode') or ''} {msg[:200]}".strip())
        if isinstance(code, int) or str(code).isdigit():
            hint = hint or ERROR_HINTS.get(int(code), "")
    if not parts and isinstance(data, dict) and data.get("Message"):
        msg = str(data["Message"])
        for s in secrets:
            msg = scrub(msg, s)
        parts.append(msg[:200])
    if not hint and status == 401:
        hint = "トークンが無効か期限切れ。更新トークンを作り直し、鍵のファイルを書き換える"
    trace = f"（TrackingId {data['TrackingId']}）" if isinstance(data, dict) and data.get("TrackingId") else ""
    return (f"Microsoft 広告の API のエラー（HTTP {status}）: " + ("／".join(parts) or "詳しい文が無い") + trace
            + (f" 直し方: {hint}" if hint else ""))


def _codes(data) -> List[int]:
    out = []
    for e in _errors_of(data):
        try:
            out.append(int(e.get("Code")))
        except (TypeError, ValueError):
            pass
    return out


def check_download_url(url: str) -> str:
    """ReportDownloadUrl の守り。https だけ、IP の直書き・利用者名つきは断る（ドメインは公式が「頼らない」と書くので固定しない）。"""
    u = urllib.parse.urlsplit(str(url or ""))
    host = u.hostname or ""
    if u.scheme != "https" or not host or "." not in host or u.username or u.password:
        raise MicrosoftError("レポートのダウンロードの URL の形が想定と違うので、落とさなかった（URL は表示しない）")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return url
    raise MicrosoftError("レポートのダウンロードの URL が IP の直書きなので、落とさなかった（URL は表示しない）")


class Client:
    """決まった URL にだけ POST し、レポートのファイルだけを鍵なしの GET で落とす。send・fetch・sleep・clock はテストで差し替える。"""

    def __init__(self, send: Optional[Send] = None, fetch: Optional[Fetch] = None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic, poll_interval: float = POLL_INTERVAL,
                 poll_timeout: float = POLL_TIMEOUT):
        self.send = send or _http_send
        self.fetch = fetch or http_get
        self.sleep = sleep
        self.clock = clock
        self.poll_interval = poll_interval
        self.poll_timeout = poll_timeout
        self._token = ""
        self._token_until = 0.0
        self._creds: Dict[str, str] = {}
        self._secrets: Tuple[str, ...] = ()
        self.calls = 0
        self.waited = 0.0

    def guard(self, method: str, url: str) -> None:
        """送る前の守り。形に合わない URL・ほかのメソッドは、送らずに断る。"""
        if method != "POST":
            raise ValueError(f"{method} は送らない（Microsoft 広告 API は決まった読み取りの操作の POST だけ）")
        if urllib.parse.urlsplit(url).query:
            raise ValueError("URL に引数を付けない（鍵・トークンは本文かヘッダーで送る）")
        if url != TOKEN_URL and url not in POST_ROUTES:
            raise ValueError(f"POST を送ってよい URL ではないので送らない: {url}")

    def _post(self, url: str, headers: Dict[str, str], body: bytes) -> Tuple[int, bytes]:
        self.guard("POST", url)
        try:
            status, _, raw = self.send("POST", url, headers, body)
        except Exception as ex:  # 通信の失敗。文には鍵を入れない
            raise MicrosoftError(f"Microsoft 広告の API につながらなかった（{type(ex).__name__}）") from None
        self.calls += 1
        return status, raw or b""

    def credentials(self) -> Dict[str, str]:
        if not self._creds:
            self._creds = load_credentials()
            self._secrets = tuple(v for k, v in self._creds.items() if k != "customer_id" and v)
        return self._creds

    def access_token(self) -> str:
        """更新トークンから 1 時間ほどのアクセストークンを作る（メモリにだけ置く）。"""
        if self._token and self.clock() < self._token_until:
            return self._token
        creds = self.credentials()
        form = {"client_id": creds["client_id"], "grant_type": "refresh_token", "refresh_token": creds["refresh_token"],
                "scope": SCOPE}
        if creds.get("client_secret"):
            form["client_secret"] = creds["client_secret"]
        status, raw = self._post(TOKEN_URL, {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
                                 urllib.parse.urlencode(form).encode())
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
            hint = ("更新トークンが期限切れか取り消された（パスワードの変更などでも起きる）。同意し直して更新トークンを作り、"
                    "鍵のファイルを書き換える") if err == "invalid_grant" else "鍵のファイルの client_id・client_secret を確かめる"
            raise MicrosoftError(f"Microsoft 広告のトークンを作れなかった（HTTP {status}" + (f"、{err}" if err else "") + "）"
                                 + (f": {desc.splitlines()[0][:200]}" if desc else "") + f"。直し方: {hint}")
        new_rt = str(data.get("refresh_token") or "")
        if new_rt and new_rt != creds["refresh_token"]:
            save_refresh_token(new_rt)
            creds["refresh_token"] = new_rt
        self._token = tok
        self._secrets = tuple(dict.fromkeys(self._secrets + (tok, new_rt) if new_rt else self._secrets + (tok,)))
        try:
            ttl = float(data.get("expires_in") or 3600)
        except (TypeError, ValueError):
            ttl = 3600.0
        self._token_until = self.clock() + max(60.0, ttl - TOKEN_MARGIN)
        return tok

    def call(self, url: str, body: dict, account_id: Optional[str] = None) -> dict:
        """操作を 1 つ呼ぶ。117 のときは 60 秒待って 1 回だけ呼び直す。"""
        for attempt in range(2):
            token = self.access_token()
            creds = self.credentials()
            headers = {"Authorization": f"Bearer {token}", "DeveloperToken": creds["developer_token"],
                       "Content-Type": "application/json", "Accept": "application/json"}
            if account_id:
                if not creds.get("customer_id"):
                    raise MicrosoftError("鍵のファイルに customer_id が無い。管理画面の URL の cid=… の数字を足す")
                headers["CustomerId"] = creds["customer_id"]
                headers["CustomerAccountId"] = account_id
            status, raw = self._post(url, headers, json.dumps(body).encode("utf-8"))
            try:
                data = json.loads(raw.decode("utf-8-sig") or "{}")
            except ValueError:
                raise MicrosoftError(f"Microsoft 広告の API の応答が読めなかった（HTTP {status}）") from None
            if 117 in _codes(data) and attempt == 0:
                self.sleep(RATE_WAIT)
                self.waited += RATE_WAIT
                continue
            if status >= 400 or _errors_of(data):
                raise MicrosoftError(explain_errors(data, status, self._secrets))
            return data if isinstance(data, dict) else {}
        raise MicrosoftError(explain_errors({"OperationErrors": [{"Code": 117, "ErrorCode": "CallRateExceeded"}]}, 400, ()))

    def download(self, url: str) -> bytes:
        """署名つきの URL から GET で落とす。鍵・トークンのヘッダーは付けない。URL はどこにも書かない。"""
        check_download_url(url)
        try:
            status, _, raw = self.fetch(url, {"Accept": "application/zip, application/octet-stream"})
        except Exception as ex:
            raise MicrosoftError(f"レポートのファイルを落とせなかった（{type(ex).__name__}。URL は表示しない）") from None
        self.calls += 1
        if status >= 400:
            raise MicrosoftError(f"レポートのファイルを落とせなかった（HTTP {status}。URL は 5 分で切れる。もう一度呼ぶ）")
        if len(raw or b"") > MAX_REPORT_BYTES:
            raise MicrosoftError("レポートのファイルが大きすぎる。期間を短くするか、level を上げる")
        return raw or b""

    def limits(self) -> dict:
        out: dict = {"呼んだ回数": self.calls,
                     "上限": "レポートの同時の依頼の数に上限（207）、1 分あたりの呼び出しに上限（117）。詳しい数は公式に非公開"}
        if self.waited:
            out["待った秒数"] = self.waited
        return out


def _client(client: Optional[Client]) -> Client:
    return client or Client()


# ---------------- 値の読み方 ----------------

def _num(v) -> Optional[float]:
    if v is None:
        return None
    s = str(v).strip().replace(",", "").rstrip("%")
    if s in ("", "--", "-"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _money(v: Optional[float], currency: str) -> Optional[float]:
    if v is None:
        return None
    return round(v) if currency in ("JPY", "") else round(v, 2)


def _ratio(a: Optional[float], b: Optional[float], scale: float = 1.0, nd: int = 2) -> Optional[float]:
    return round(a / b * scale, nd) if a is not None and b else None


def _metrics(m: Dict[str, Optional[float]], currency: str) -> dict:
    imp, clicks, spend = m.get("Impressions") or 0, m.get("Clicks") or 0, m.get("Spend") or 0
    conv = m.get("ConversionsQualified")
    allc = m.get("AllConversionsQualified")
    return {
        "表示": int(imp), "クリック": int(clicks), "CTR（%）": _ratio(clicks, imp, 100),
        "CPC": _money(spend / clicks, currency) if clicks else None, "費用": _money(spend, currency),
        "コンバージョン": round(conv, 2) if conv is not None else None,
        "CVR（%）": _ratio(conv, clicks, 100), "CPA": _money(spend / conv, currency) if conv else None,
        "コンバージョン（全て）": round(allc, 2) if allc is not None else None,
        "収益": _money(m.get("Revenue"), currency), "収益（全て）": _money(m.get("AllRevenue"), currency),
    }


def report_request(account_id: str, level: str, start: str, end: str, daily: bool) -> Tuple[dict, Tuple[str, ...]]:
    cols = (("TimePeriod",) if daily else ()) + LEVEL_COLUMNS[level] + METRIC_COLUMNS
    s, e = start.split("-"), end.split("-")
    req = {"ReportRequest": {
        "Type": REPORT_TYPE[level], "ReportName": f"ochinana-ads-read-{level}{'-daily' if daily else ''}",
        "Format": "Csv", "FormatVersion": "2.0", "ExcludeReportHeader": True, "ExcludeReportFooter": True,
        "ExcludeColumnHeaders": False, "ReturnOnlyCompleteData": False,
        "Aggregation": "Daily" if daily else "Summary", "Columns": list(cols),
        "Scope": {"AccountIds": [int(account_id)]},
        "Time": {"CustomDateRangeStart": {"Year": int(s[0]), "Month": int(s[1]), "Day": int(s[2])},
                 "CustomDateRangeEnd": {"Year": int(e[0]), "Month": int(e[1]), "Day": int(e[2])},
                 "ReportTimeZone": REPORT_TIME_ZONE},
    }}
    return req, cols


def parse_report_zip(raw: bytes, cols: Tuple[str, ...]) -> List[Dict[str, str]]:
    """ZIP の中の CSV を、列名（cols の順）をキーにした辞書の列にする。"""
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            names = [n for n in z.namelist() if not n.endswith("/")]
            if not names:
                raise MicrosoftError("レポートの ZIP が空だった")
            info = z.getinfo(names[0])
            if info.file_size > MAX_REPORT_BYTES:
                raise MicrosoftError("レポートのファイルが大きすぎる。期間を短くするか、level を上げる")
            text = z.read(info).decode("utf-8-sig")
    except zipfile.BadZipFile:
        raise MicrosoftError("レポートのファイルが ZIP ではなかった") from None
    except UnicodeDecodeError:
        raise MicrosoftError("レポートの文字コードが UTF-8 ではなかった") from None
    rows = [r for r in csv.reader(io.StringIO(text)) if any(x.strip() for x in r)]
    if not rows:
        return []
    head, body = rows[0], rows[1:]
    if [h.strip() for h in head] != list(cols):
        raise MicrosoftError("レポートの列の見出しが、頼んだ列と違う")
    out = []
    for r in body:
        if len(r) != len(cols):
            raise MicrosoftError("レポートの行の列の数がそろっていない")
        out.append(dict(zip(cols, r)))
    return out


def fetch_report(c: Client, account_id: str, level: str, start: str, end: str, daily: bool) -> List[Dict[str, str]]:
    """SubmitGenerateReport → PollGenerateReport（Pending の間）→ ReportDownloadUrl から落とす。"""
    req, cols = report_request(account_id, level, start, end, daily)
    rid = str(c.call(SUBMIT_URL, req, account_id).get("ReportRequestId") or "")
    if not rid:
        raise MicrosoftError("レポートの依頼の ID が返らなかった")
    deadline = c.clock() + c.poll_timeout
    while True:
        st = c.call(POLL_URL, {"ReportRequestId": rid}, account_id).get("ReportRequestStatus") or {}
        status = st.get("Status")
        if status == "Success":
            url = st.get("ReportDownloadUrl")
            if not url:
                return []  # 公式: Success でも、データが無ければ URL は空
            return parse_report_zip(c.download(str(url)), cols)
        if status != "Pending":
            raise MicrosoftError(f"レポートが {status or '不明'} で終わった。期間を短くするか、level を上げて、もう一度呼ぶ")
        if c.clock() >= deadline:
            raise MicrosoftError(f"レポートが {int(c.poll_timeout)} 秒で終わらなかった。少しあけて、もう一度呼ぶ")
        c.sleep(c.poll_interval)


# ---------------- 道具の中身 ----------------

def _check_level(level: str) -> str:
    if level not in LEVELS:
        raise ValueError(f"level は {' / '.join(LEVELS)} のどれか（受け取った値: {level!r}）")
    return level


def _currency(raw: List[Dict[str, str]]) -> str:
    return next((r.get("CurrencyCode") for r in raw if r.get("CurrencyCode")), "") or ""


def _row(r: Dict[str, str], level: str, daily: bool, currency: str) -> dict:
    d: dict = {}
    if daily:
        d["日付"] = r.get("TimePeriod")
    d["キャンペーン"] = r.get("CampaignName")
    d["キャンペーン ID"] = r.get("CampaignId")
    if level in ("adgroup", "ad"):
        d["広告グループ"] = r.get("AdGroupName")
    if level == "ad":
        d["広告"] = r.get("AdTitle") or f"（見出しなし・{r.get('AdType') or '種類不明'}）"
        d["広告 ID"] = r.get("AdId")
    d.update(_metrics({k: _num(r.get(k)) for k in METRIC_COLUMNS if k != "CurrencyCode"}, currency))
    d["通貨"] = r.get("CurrencyCode") or None
    return d


def _totals(raw: List[Dict[str, str]], currency: str) -> dict:
    sums: Dict[str, Optional[float]] = {}
    for k in METRIC_COLUMNS:
        if k == "CurrencyCode":
            continue
        vals = [v for v in (_num(r.get(k)) for r in raw) if v is not None]
        sums[k] = sum(vals) if vals else None
    return _metrics(sums, currency)


def _currency_note(currency: str) -> Optional[str]:
    if currency and currency != "JPY":
        return f"このアカウントの通貨は {currency}。金額は円ではなく {currency} のまま（換算していない）"
    return None


def _head(aid: str, start: str, end: str, unit: str) -> dict:
    return {"対象アカウント": f"Microsoft 広告 {aid}", "期間": f"{start}〜{end}（日本時間で指定）", "単位": unit}


def list_accounts(client: Optional[Client] = None) -> dict:
    """許可リストのアカウントの名前・状態（GetAccountsInfo の応答から、許可リストの ID だけを出す）。"""
    ids = ALLOW.ids()
    if not ids:
        raise ValueError(ALLOW.empty_message())
    c = _client(client)
    rows = []
    try:
        creds = c.credentials()
        body = {"OnlyParentAccounts": False}
        if creds.get("customer_id"):
            body["CustomerId"] = int(creds["customer_id"])
        seen = {str(a.get("Id")): a for a in (c.call(ACCOUNTS_URL, body).get("AccountsInfo") or []) if isinstance(a, dict)}
    except MicrosoftError as ex:
        seen = None
        err = str(ex)
    for aid in ids:
        if seen is None:
            rows.append({"ID": aid, "読めない理由": err})
        elif aid not in seen:
            rows.append({"ID": aid, "読めない理由": "この鍵のユーザーから見えるアカウントに無い。ID（アカウント番号ではない）と"
                                                "ユーザーの権限、鍵のファイルの customer_id を確かめる"})
        else:
            a = seen[aid]
            rows.append({"ID": aid, "名前": a.get("Name"), "アカウント番号": a.get("Number"),
                         "状態（原文）": a.get("AccountLifeCycleStatus"), "止まっている理由（原文）": a.get("PauseReason")})
    return {"対象アカウント": f"Microsoft 広告の許可リストの {len(ids)} 件", "期間": "指定なし（いまの設定）", "単位": "広告アカウント",
            "アカウント": rows, "呼び出しの上限": c.limits()}


def performance(account_id: str, start: str, end: str, level: str = "campaign", top_n: int = 20,
                client: Optional[Client] = None, out_dir: Optional[Path] = None) -> dict:
    """期間の合計（キャンペーン／広告グループ／広告 1 つごと）。"""
    from .. import convert, gaql
    from ..config import out_dir as _out

    aid = ALLOW.require(account_id)
    gaql.validate_period(start, end)
    _check_level(level)
    top_n = convert.clamp_top_n(top_n, 20, 100)
    c = _client(client)
    raw = fetch_report(c, aid, level, start, end, daily=False)
    currency = _currency(raw)
    rows = sorted((_row(r, level, False, currency) for r in raw), key=lambda r: -(r["費用"] or 0))
    out = {**_head(aid, start, end, f"{LEVEL_JA[level]} 1 つごとの期間合計。金額は {currency or '通貨不明'}"),
           "件数": {"行": len(rows), "表示した行": min(top_n, len(rows))},
           "合計": _totals(raw, currency) if rows else "この期間に配信が無い"}
    out["行"] = rows[:top_n] if rows else "まだ無い（この期間に配信が無い）"
    if len(rows) > top_n:
        path = (out_dir or _out()) / f"microsoft_performance_{aid}_{level}_{start}_{end}.csv"
        out["全件の CSV"] = convert.write_csv(path, rows)
    note = _currency_note(currency)
    out["注記"] = {**NOTES, **({"通貨": note} if note else {})}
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
    c = _client(client)
    raw = fetch_report(c, aid, level, start, end, daily=True)
    currency = _currency(raw)
    rows = sorted((_row(r, level, True, currency) for r in raw), key=lambda r: (r["日付"] or "", -(r["費用"] or 0)))
    by_day: Dict[str, List[Dict[str, str]]] = {}
    for r in raw:
        by_day.setdefault(r.get("TimePeriod") or "", []).append(r)
    days = [{"日付": d, **_totals(rs, currency)} for d, rs in sorted(by_day.items())]
    out = {**_head(aid, start, end, f"1 日 × {LEVEL_JA[level]} 1 つごと。下の表は 1 日ごとの合計。金額は {currency or '通貨不明'}"),
           "件数": {"行": len(rows), "日": len(days)}}
    out["日別の合計"] = days or "まだ無い（この期間に配信が無い）"
    if rows:
        path = (out_dir or _out()) / f"microsoft_daily_{aid}_{level}_{start}_{end}.csv"
        out["全件の CSV"] = convert.write_csv(path, rows)
    note = _currency_note(currency)
    out["注記"] = {**NOTES, **({"通貨": note} if note else {})}
    out["呼び出しの上限"] = c.limits()
    return out


# ---------------- つなぐ・確かめる ----------------

def discover(client: Optional[Client] = None) -> List[dict]:
    """この鍵で読めるアカウントの一覧（端末の connect check だけで使う。AI の道具からは呼ばない）。"""
    c = _client(client)
    creds = c.credentials()
    body = {"OnlyParentAccounts": False}
    if creds.get("customer_id"):
        body["CustomerId"] = int(creds["customer_id"])
    rows = []
    for a in c.call(ACCOUNTS_URL, body).get("AccountsInfo") or []:
        if not isinstance(a, dict) or not str(a.get("Id") or "").isdigit():
            continue
        st = str(a.get("AccountLifeCycleStatus") or "")
        rows.append({"ID": str(a["Id"]), "表示 ID": f"{a['Id']}（番号 {a.get('Number') or '-'}）", "名前": a.get("Name") or "",
                     "通貨": "-", "状態": "有効" if st == "Active" else st})
    return rows


def _key_step() -> dict:
    try:
        creds = load_credentials()
    except MicrosoftError as ex:
        return {"段": "1-2. 鍵の形", "結果": "直す", "理由": str(ex)}
    step = {"段": "1-2. 鍵の形", "結果": "よい", "持っている項目": sorted(creds),
            "注記": "スコープは msads.manage の 1 つだけで、読み取り専用のスコープは無い。同意したユーザーを「閲覧者（Viewer）」の"
                    "役割にすると、道具のコード（読むだけ）と合わせて二重の守りになる"}
    if "customer_id" not in creds:
        step["結果"] = "直す"
        step["理由"] = "customer_id が無い（レポートに要る）。管理画面の URL の cid=… の数字を鍵のファイルに足す"
    return step


def check(client: Optional[Client] = None) -> dict:
    """check_connection の Microsoft 広告の部分。鍵のファイル → 鍵の形 → 許可リスト → 各アカウント。"""
    steps: List[dict] = []
    stop = not_ready(SECRET, ALLOW, steps, SETUP, "Microsoft 広告")
    if stop:
        return stop
    steps.insert(1, _key_step())
    if steps[1]["結果"] == "直す":
        return {"段": steps, "結論": "鍵のファイルを直す。理由を見る。"}
    acc = list_accounts(client)
    ok = all("読めない理由" not in r for r in acc["アカウント"])
    steps.append({"段": "3. 許可リストのアカウント", "結果": "よい" if ok else "直す", "アカウント": acc["アカウント"]})
    return {"段": steps, "結論": ("Microsoft 広告もつながった（アカウントを読めた。数字は microsoft_get_performance で読む）。"
                                 if ok else "読めないアカウントがある。行の理由を見る。")}


CONNECTOR = register(Connector(
    name="microsoft", label="Microsoft 広告", secret=SECRET, allowlist=ALLOW, setup=SETUP, check=check, discover=discover,
    tools=("microsoft_list_accounts", "microsoft_get_performance", "microsoft_get_daily"),
))
