"""媒体をつなぐ共通の口。どの媒体も同じ守りで読む（2026-11-30）。

守り（Google と同じ考えを、全部の媒体にそろえる）:
- 鍵: 環境変数でファイルの「場所」だけを受ける（Secret）。中身は呼ぶ直前にだけ読み、ヘッダーで送る。
  記録・返り値・例外の文・CSV・URL には出さない。状態の確かめ（status）は中身を開かない。
- 許可リスト: 環境変数のカンマ区切り（Allowlist）。リストに無い ID は、API を呼ぶ前に断る。ID はコードに書かない。
- 呼び出し: GetClient は GET だけを持つ。POST・DELETE を送る口は無い（テストで確かめる）。
  鍵を URL に付ける引数（access_token など）は断る。
- 接続の確かめ: 媒体ごとに Connector を登録簿（REGISTRY）に入れると、check_connection と
  `ochinana-ads-connect check --media <名前>` に同じ形で出る。

新しい媒体を足すときは、このファイルの部品で Connector を作り、register() する（connectors/meta.py が見本）。
"""
from __future__ import annotations

import json
import os
import re
import stat as _stat
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent.parent

Fetch = Callable[[str, Dict[str, str]], Tuple[int, Dict[str, str], bytes]]


class ConnectorError(RuntimeError):
    """利用者に見せてよい文だけを持つ（鍵・鍵の入った URL は入れない）。"""


# ---------------- 鍵のファイル ----------------

@dataclass
class Secret:
    """鍵のファイル。env にはファイルの場所だけを入れる。how_to は、無いときに返す用意の仕方。"""

    env: str
    label: str
    how_to: str
    json_keys: Tuple[str, ...] = ("access_token", "token", "api_key")

    def status(self) -> dict:
        """有無・大きさ・権限・置き場所だけを見る（中身は開かない）。"""
        path = os.environ.get(self.env)
        if not path:
            return {"設定": "無い", "直し方": f"{self.how_to}。ファイルの場所を環境変数 {self.env} に入れて、AI のアプリを起動し直す"}
        p = Path(path).expanduser()
        if not p.is_file():
            return {"設定": "ある", "ファイル": "見つからない", "場所": str(p), "直し方": "場所を確かめる"}
        st = p.stat()
        out = {"設定": "ある", "ファイル": "ある", "場所": str(p), "大きさ": f"{st.st_size} バイト"}
        warn = []
        if st.st_mode & (_stat.S_IRGRP | _stat.S_IROTH):
            warn.append("ほかのユーザーも読める権限になっている。chmod 600 で本人だけにする")
        if ROOT in p.resolve().parents:
            warn.append("この道具のフォルダの中にある。誤って公開しないよう、フォルダの外へ移す")
        if warn:
            out["注意"] = warn
        return out

    def ready(self) -> bool:
        return self.status().get("ファイル") == "ある"

    def read(self, error: type = ConnectorError) -> str:
        """呼ぶ直前にだけ読む。1 行の文字列、KEY=VALUE の 1 行、{"access_token": "..."} の JSON のどれか。値はどこにも書かない。"""
        st = self.status()
        if st.get("ファイル") != "ある":
            raise error(f"{self.label}の鍵のファイルが無い。" + st.get("直し方", ""))
        text = Path(os.environ[self.env]).expanduser().read_text(encoding="utf-8").strip()
        if text.startswith("{"):
            try:
                data = json.loads(text)
            except ValueError:
                raise error("鍵のファイルの JSON が読めない（中身は表示しない）") from None
            text = next((str(data[k]).strip() for k in self.json_keys if data.get(k)), "")
        elif "=" in text and "\n" not in text and re.fullmatch(r"[A-Z][A-Z0-9_]*=.+", text):
            text = text.split("=", 1)[1].strip()
        if not text or "\n" in text or " " in text:
            raise error("鍵のファイルの形が違う。鍵だけを 1 行で書く（中身は表示しない）")
        return text


# ---------------- 許可リスト ----------------

@dataclass
class Allowlist:
    """環境変数のカンマ区切りの ID。normalize は ID の形をそろえる関数（形が違えば ValueError）。"""

    env: str
    label: str
    normalize: Callable[[str], str]
    pick_command: str

    def ids(self) -> Tuple[str, ...]:
        out = []
        for x in re.split(r"[,\s、]+", os.environ.get(self.env, "")):
            if x.strip():
                out.append(self.normalize(x))
        return tuple(dict.fromkeys(out))

    def empty_message(self) -> str:
        return (f"{self.label}の許可リストが空。本人が端末で `{self.pick_command}` を動かし、"
                f"出た 1 行（{self.env}=…）を AI のアプリの設定に足す")

    def require(self, value: str) -> str:
        v = self.normalize(value)
        allowed = self.ids()
        if not allowed:
            raise ValueError(self.empty_message())
        if v not in allowed:
            raise ValueError(f"{v} は{self.label}の許可リストに無いので読まない（API は呼んでいない）")
        return v


# ---------------- GET だけの呼び出し ----------------

def _user_agent() -> str:
    """API に送るときの名乗り。道具の名前と版だけ（使う人やアカウントの情報は入れない）。
    名乗りを付けないと Python の既定の名乗りになり、API の手前の門番（Cloudflare など）に止められることがある
    （ChatGPT の広告の API で、HTTP 403・エラー 1010 になるのを実物で確かめた）。ブラウザのふりはしない。"""
    try:
        from importlib.metadata import version
        return f"ochinana-ads-mcp/{version('ochinana-ads-mcp')}"
    except Exception:  # noqa: BLE001  入れ方によっては版が読めない
        return "ochinana-ads-mcp"


USER_AGENT = _user_agent()


def http_get(url: str, headers: Dict[str, str]) -> Tuple[int, Dict[str, str], bytes]:
    """外へ出る口はここだけ。method は GET に固定。"""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **headers}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=60) as res:  # noqa: S310  読む先は各媒体の API の URL だけ
            return res.status, {k.lower(): v for k, v in res.headers.items()}, res.read()
    except urllib.error.HTTPError as ex:
        return ex.code, {k.lower(): v for k, v in (ex.headers or {}).items()}, ex.read() or b""


def scrub(text: str, token: str) -> str:
    return text.replace(token, "[鍵]") if token else text


FORBIDDEN_PARAMS = ("access_token", "token", "api_key", "key", "client_secret", "refresh_token")


class GetClient:
    """GET だけを持つ呼び出しの部品。媒体ごとに、base_url・鍵・エラーの読み方・上限の見方を渡す。

    fetch と sleep はテストで差し替える。explain(err_json, status, token) は、利用者に見せる文を返す（鍵は scrub する）。
    throttle(headers) は、待つ秒数（0 なら待たない）と、使った割合の辞書を返す。
    """

    def __init__(self, base_url: str, secret: Secret, error: type = ConnectorError,
                 explain: Optional[Callable[[dict, int, str], str]] = None,
                 throttle: Optional[Callable[[Dict[str, str]], Tuple[float, Dict[str, float]]]] = None,
                 auth_header: Callable[[str], Dict[str, str]] = lambda t: {"Authorization": f"Bearer {t}"},
                 fetch: Optional[Fetch] = None, sleep: Callable[[float], None] = time.sleep,
                 path_pattern: str = r"/[A-Za-z0-9_./:-]+"):
        self.base_url = base_url.rstrip("/")
        self.secret = secret
        self.error = error
        self.explain = explain or (lambda err, status, token: f"API のエラー（HTTP {status}）: {scrub(json.dumps(err, ensure_ascii=False), token)[:300]}")
        self.throttle = throttle
        self.auth_header = auth_header
        self.fetch = fetch or http_get
        self.sleep = sleep
        self.path_pattern = path_pattern
        self.usage: Dict[str, float] = {}
        self.waited = 0.0

    def url(self, path: str, params: Optional[Dict[str, str]] = None) -> str:
        params = dict(params or {})
        bad = [k for k in params if k.lower() in FORBIDDEN_PARAMS]
        if bad:
            raise ValueError("鍵は URL に付けない（ヘッダーで送る）")
        if not re.fullmatch(self.path_pattern, path):
            raise ValueError(f"呼ぶ先の形が違う: {path!r}")
        return f"{self.base_url}{path}" + ("?" + urllib.parse.urlencode(params) if params else "")

    def get(self, path: str, params: Optional[Dict[str, str]] = None) -> dict:
        url = self.url(path, params)
        token = self.secret.read(self.error)
        try:
            status, headers, body = self.fetch(url, {**self.auth_header(token), "Accept": "application/json"})
        except Exception as ex:  # 通信の失敗。文には鍵を入れない
            raise self.error(f"API につながらなかった（{type(ex).__name__}）") from None
        if self.throttle:
            wait, self.usage = self.throttle(headers)
        else:
            wait = 0.0
        try:
            data = json.loads(body.decode("utf-8") or "{}")
        except ValueError:
            raise self.error(f"API の応答が読めなかった（HTTP {status}）") from None
        if status >= 400 or (isinstance(data, dict) and "error" in data):
            err = data.get("error") if isinstance(data, dict) else data
            raise self.error(self.explain(err if isinstance(err, dict) else {"message": str(err)}, status, token))
        if wait > 0:
            self.sleep(wait)
            self.waited += wait
        return data

    def limits(self) -> dict:
        out: dict = {"使った割合（%）": self.usage or "ヘッダーが無かった"}
        if self.waited:
            out["待った秒数"] = self.waited
        return out


# ---------------- 登録簿 ----------------

@dataclass
class Connector:
    """媒体 1 つ分の登録。check は check_connection の段（dict）、discover は端末の一覧（list[dict]、ID・名前・通貨…）。"""

    name: str
    label: str
    secret: Optional[Secret]
    allowlist: Optional[Allowlist]
    setup: str
    check: Callable[..., dict]
    discover: Optional[Callable[..., List[dict]]] = None
    verified: str = "本物のアカウントでは未確認（公式の仕様と模擬の応答のテストで作った）"
    tools: Tuple[str, ...] = field(default_factory=tuple)


REGISTRY: Dict[str, Connector] = {}


def register(c: Connector) -> Connector:
    REGISTRY[c.name] = c
    return c


def check_all(clients: Optional[Dict[str, object]] = None) -> Dict[str, dict]:
    """登録した媒体の確かめをまとめる。1 つが止まっても、ほかは続ける。"""
    out: Dict[str, dict] = {}
    for name, c in REGISTRY.items():
        try:
            res = c.check((clients or {}).get(name))
        except (ValueError, ConnectorError) as ex:
            res = {"結論": f"確かめで止まった: {ex}"}
        res.setdefault("確かめの度合い", c.verified)
        out[c.label] = res
    return out


def not_ready(secret: Secret, allowlist: Optional[Allowlist], steps: List[dict], setup: str, label: str) -> Optional[dict]:
    """鍵と許可リストの段を足し、どちらかが無ければ「まだ」の結論を返す（あれば None）。"""
    f = secret.status()
    steps.append({"段": "1. 鍵のファイル", "結果": "よい" if f.get("ファイル") == "ある" else "まだ", **f})
    ids = allowlist.ids() if allowlist else ("-",)
    if allowlist:
        steps.append({"段": "2. 許可リスト", "結果": "よい" if ids else "まだ",
                      **({"件数": f"{len(ids)} 件"} if ids else {"直し方": allowlist.empty_message()})})
    if f.get("ファイル") != "ある" or not ids:
        return {"段": steps, "結論": f"{label}はまだつないでいない（使わないなら、このままでよい）。用意するもの: {setup}"}
    return None
