"""Google の「読むだけ」の API（GA4・Search Console）に共通の部品（2026-11-30）。

base.py の GetClient は GET だけを持つ。GA4 の runReport と Search Console の searchAnalytics.query は
公式の仕様で POST なので（下の出どころ）、GetClient では読めない。そこで、この部品は次の二重の守りにする。

1. コードの守り: GET も POST も、媒体ごとに決めた URL の形（正規表現）に合うものだけを送る。
   POST を許すのは「読み取りの問い合わせ」の決まった URL だけ（GA4 は properties/{数字}:runReport、
   Search Console は sites/{サイト}/searchAnalytics/query）。PUT・PATCH・DELETE を送る口は無い（テストで確かめる）。
2. API の側の守り: 要求するスコープは readonly だけ（analytics.readonly・webmasters.readonly）。
   この範囲のトークンでは、API の側でも書き込みが通らない。

鍵（サービスアカウントか authorized_user の JSON）は、環境変数でファイルの場所だけを受ける。
中身は呼ぶ直前にだけ読み、google-auth に渡す。記録・返り値・例外の文・CSV・URL には出さない。
トークンの更新（refresh）は google-auth が oauth2.googleapis.com へ送る。これは認証の仕組みで、データの書き込みではない。

出どころ（2026-11-30 に公式の頁で確認）:
- runReport: POST https://analyticsdata.googleapis.com/v1beta/{property=properties/*}:runReport
  https://developers.google.com/analytics/devguides/reporting/data/v1/rest/v1beta/properties/runReport
- searchAnalytics.query: POST https://www.googleapis.com/webmasters/v3/sites/siteUrl/searchAnalytics/query
  https://developers.google.com/webmaster-tools/v1/searchanalytics/query

base に移す候補: ReadOnlyClient（決まった URL だけの GET/POST）、load_credentials_info、scope_step。
"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from .base import FORBIDDEN_PARAMS, ConnectorError, Secret

# (method, url, json の本文) -> (HTTP の状態, 応答の本文)。テストで差し替える。
Send = Callable[[str, str, Optional[dict]], Tuple[int, bytes]]

# 書き込みができる（か、広すぎる）スコープ。authorized_user の JSON に書かれていれば知らせる。
WIDE_SCOPES = (
    "https://www.googleapis.com/auth/analytics",
    "https://www.googleapis.com/auth/analytics.edit",
    "https://www.googleapis.com/auth/analytics.manage.users",
    "https://www.googleapis.com/auth/webmasters",
    "https://www.googleapis.com/auth/cloud-platform",
)

KIND_JA = {"service_account": "サービスアカウント", "authorized_user": "本人の OAuth（authorized_user）"}


def load_credentials_info(secret: Secret, error: type = ConnectorError) -> dict:
    """鍵の JSON を読む（呼ぶ直前だけ）。中身は返り値として google-auth に渡すだけで、文には入れない。"""
    st = secret.status()
    if st.get("ファイル") != "ある":
        raise error(f"{secret.label}の鍵のファイルが無い。" + st.get("直し方", ""))
    try:
        info = json.loads(Path(os.environ[secret.env]).expanduser().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise error("鍵のファイルの JSON が読めない（中身は表示しない）") from None
    if not isinstance(info, dict) or info.get("type") not in KIND_JA:
        raise error("鍵のファイルの種類が違う。サービスアカウントの JSON（type が service_account）か、"
                    "authorized_user の JSON を使う（中身は表示しない）")
    return info


def granted_scopes(info: dict) -> List[str]:
    """authorized_user の JSON に書かれたスコープ（書かれていなければ空）。サービスアカウントは要求する側で決まるので空。"""
    s = info.get("scopes")
    if isinstance(s, str):
        s = s.split()
    return [str(x) for x in s] if isinstance(s, list) else []


def build_credentials(info: dict, scope: str, error: type = ConnectorError):
    """readonly のスコープだけを要求して、google-auth の認証を作る。失敗の文には中身を入れない。"""
    try:
        if info.get("type") == "service_account":
            from google.oauth2 import service_account

            return service_account.Credentials.from_service_account_info(info, scopes=[scope])
        from google.oauth2 import credentials

        return credentials.Credentials.from_authorized_user_info(info, scopes=[scope])
    except ImportError:
        raise error("google-auth が入っていない（google-ads の依存で入るはず）。`uv sync` で入れ直す") from None
    except Exception as ex:  # 鍵の形の誤り。文に中身を入れない
        raise error(f"鍵のファイルから認証を作れなかった（{type(ex).__name__}。中身は表示しない）。"
                    "ファイルを作り直す") from None


def scope_step(secret: Secret, scope: str, error: type = ConnectorError) -> dict:
    """check_connection の「鍵の種類と範囲」の段。種類とスコープの名前だけを見る（鍵の値は出さない）。"""
    try:
        info = load_credentials_info(secret, error)
    except ConnectorError as ex:
        return {"段": "1-2. 鍵の種類と範囲", "結果": "直す", "理由": str(ex)}
    kind = info["type"]
    step = {"段": "1-2. 鍵の種類と範囲", "結果": "よい", "種類": KIND_JA[kind], "要求するスコープ": scope}
    if kind == "service_account":
        step["注記"] = ("サービスアカウントのメール（鍵のファイルの client_email）を、読む先に閲覧の権限で足す。"
                      "閲覧だけにすると、readonly のスコープと合わせて二重の守りになる")
        return step
    scopes = granted_scopes(info)
    wide = [s for s in scopes if s in WIDE_SCOPES]
    if wide:
        step["結果"] = "注意（止めない）"
        step["注記"] = ("このファイルには書き込みのできる（か広い）スコープも書かれている: " + "・".join(wide)
                      + "。道具は readonly だけを要求するが、readonly だけで同意し直すと二重の守りになる")
    elif not scopes:
        step["注記"] = "ファイルにスコープが書かれていない。同意したときの範囲が readonly だけかは、ここでは確かめられない（未確認）"
    return step


def default_send(secret: Secret, scope: str, error: type = ConnectorError) -> Send:
    """本物の送り方。認証は最初に呼ぶときにだけ作る。ここは ReadOnlyClient の守りを通ったものだけを受ける。"""
    state: Dict[str, object] = {}

    def send(method: str, url: str, body: Optional[dict]) -> Tuple[int, bytes]:
        if "session" not in state:
            try:
                from google.auth.transport.requests import AuthorizedSession
            except ImportError:
                raise error("google-auth か requests が入っていない（google-ads の依存で入るはず）。`uv sync` で入れ直す") from None
            state["session"] = AuthorizedSession(build_credentials(load_credentials_info(secret, error), scope, error))
        try:
            res = state["session"].request(method, url, json=body, timeout=60)  # type: ignore[union-attr]
        except Exception as ex:  # 通信・トークン更新の失敗。文に鍵を入れない
            name = type(ex).__name__
            hint = "鍵が無効か、期限切れか、取り消された。鍵のファイルを作り直す" if "Refresh" in name else "通信を確かめる"
            raise error(f"API につながらなかった（{name}）。{hint}") from None
        return res.status_code, res.content

    return send


HINTS = {
    "UNAUTHENTICATED": "鍵が無効か期限切れ。鍵のファイルを作り直す",
    "PERMISSION_DENIED": "権限が無い。サービスアカウントのメール（か本人の Google アカウント）を読む先に足したか、"
                         "Google Cloud のプロジェクトでこの API を有効にしたかを確かめる",
    "RESOURCE_EXHAUSTED": "呼び出しの上限に達した。しばらくあけてから呼ぶ（期間を短くすると軽くなる）",
    "INVALID_ARGUMENT": "引数が違う（指標・ディメンションの名前、日付、組み合わせ）",
    "NOT_FOUND": "読む先が見つからない。ID かサイトの書き方を確かめる",
}
STATUS_BY_CODE = {400: "INVALID_ARGUMENT", 401: "UNAUTHENTICATED", 403: "PERMISSION_DENIED", 404: "NOT_FOUND", 429: "RESOURCE_EXHAUSTED"}


def explain_error(err: dict, status: int, label: str) -> str:
    """Google の API のエラー（{"error": {"code", "message", "status"}}）を、利用者に見せる文にする。"""
    st = str(err.get("status") or STATUS_BY_CODE.get(status, ""))
    msg = str(err.get("message") or "")[:300]
    hint = HINTS.get(st, "")
    if "has not been used" in msg or "is disabled" in msg or "SERVICE_DISABLED" in json.dumps(err):
        hint = "Google Cloud のプロジェクトで、この API を有効にする"
    return f"{label}の API のエラー（HTTP {status}" + (f"、{st}" if st else "") + f"）: {msg}" + (f" 直し方: {hint}" if hint else "")


class ReadOnlyClient:
    """決まった URL の形だけに送る。GET は get_routes、POST は post_routes（読み取りの問い合わせだけ）。

    send はテストで差し替える。無ければ google-auth の AuthorizedSession で送る。
    """

    def __init__(self, label: str, secret: Secret, scope: str, get_routes: Sequence[str], post_routes: Sequence[str],
                 error: type = ConnectorError, send: Optional[Send] = None):
        self.label = label
        self.secret = secret
        self.scope = scope
        self.get_routes = tuple(re.compile(p) for p in get_routes)
        self.post_routes = tuple(re.compile(p) for p in post_routes)
        self.error = error
        self.send = send or default_send(secret, scope, error)
        self.calls = 0

    def guard(self, method: str, url: str) -> None:
        """送る前の守り。形に合わない URL・ほかのメソッドは、送らずに断る。"""
        routes = {"GET": self.get_routes, "POST": self.post_routes}.get(method)
        if routes is None:
            raise ValueError(f"{method} は送らない（読むだけの道具。GET と、決まった問い合わせの POST だけ）")
        q = urllib.parse.urlsplit(url).query
        if any(k.lower() in FORBIDDEN_PARAMS for k, _ in urllib.parse.parse_qsl(q)):
            raise ValueError("鍵は URL に付けない（ヘッダーで送る）")
        if not any(r.fullmatch(url) for r in routes):
            raise ValueError(f"{method} を送ってよい URL の形ではないので送らない: {url}")

    def get(self, url: str) -> dict:
        return self._call("GET", url, None)

    def query(self, url: str, body: dict) -> dict:
        """読み取りの問い合わせ（POST）。URL は post_routes に合うものだけ。"""
        return self._call("POST", url, body)

    def _call(self, method: str, url: str, body: Optional[dict]) -> dict:
        self.guard(method, url)
        status, raw = self.send(method, url, body)
        self.calls += 1
        try:
            data = json.loads((raw or b"").decode("utf-8") or "{}")
        except ValueError:
            raise self.error(f"{self.label}の API の応答が読めなかった（HTTP {status}）") from None
        if status >= 400 or (isinstance(data, dict) and "error" in data):
            err = data.get("error") if isinstance(data, dict) else None
            raise self.error(explain_error(err if isinstance(err, dict) else {"message": str(err or "")}, status, self.label))
        return data if isinstance(data, dict) else {}
