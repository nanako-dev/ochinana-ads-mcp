"""GA4（Google アナリティクス 4）を読むだけの部品。LP の成果（ランディングページ × 参照元/メディア）を読む（2026-11-30）。

守り:
- 読んでよいプロパティは環境変数 ADS_ALLOWED_GA4_PROPERTY_IDS（数字のカンマ区切り。properties/ は付けても付けなくてもよい）。
  リストに無い ID は、API を呼ぶ前に断る。ID はコードに書かない。
- 鍵は環境変数 ADS_GA4_CREDENTIALS_FILE が指す JSON（サービスアカウントか authorized_user）。中身は呼ぶ直前にだけ読む。
- スコープは analytics.readonly だけを要求する。
- 送るのは、Admin API の GET（accountSummaries・properties/{数字}）と、Data API の runReport の POST だけ。
  runReport は公式の仕様で POST（読み取りの問い合わせ）。ほかの POST・PUT・PATCH・DELETE は送らない（google_read.py）。

公式で確かめたこと（2026-11-30）:
- runReport: POST https://analyticsdata.googleapis.com/v1beta/{property=properties/*}:runReport。
  スコープは analytics.readonly か analytics。limit を書かなければ 10,000 行、1 回の最大は 250,000 行。offset は 0 から。
  returnPropertyQuota で上限の残りが返る。
  https://developers.google.com/analytics/devguides/reporting/data/v1/rest/v1beta/properties/runReport
- 応答: rows・totals・rowCount・metadata・propertyQuota など。metadata に dataLossFromOtherRow・subjectToThresholding・
  samplingMetadatas・currencyCode・timeZone・emptyReason。
  https://developers.google.com/analytics/devguides/reporting/data/v1/rest/v1beta/RunReportResponse
  https://developers.google.com/analytics/devguides/reporting/data/v1/rest/v1beta/ResponseMetaData
- 指標・ディメンションの名前（landingPage・landingPagePlusQueryString・sessionSourceMedium・sessions・engagedSessions・
  keyEvents・totalRevenue・totalUsers・newUsers・averageSessionDuration）と、エンゲージのあったセッション・直帰率の定義。
  https://developers.google.com/analytics/devguides/reporting/data/v1/api-schema
- 上限（標準のプロパティ）: トークン 1 日 200,000・1 時間 40,000・プロジェクトごと 1 時間 14,000、同時 10。
  https://developers.google.com/analytics/devguides/reporting/data/v1/quotas
- accountSummaries.list: GET https://analyticsadmin.googleapis.com/v1beta/accountSummaries、pageSize は既定 50・最大 200。
  https://developers.google.com/analytics/devguides/config/admin/v1/rest/v1beta/accountSummaries/list
- properties.get: GET https://analyticsadmin.googleapis.com/v1beta/{name=properties/*}。displayName・timeZone・currencyCode・serviceLevel。
  https://developers.google.com/analytics/devguides/config/admin/v1/rest/v1beta/properties
- データの遅れ: 処理に 24〜48 時間かかることがあり、遅れて届くデータは最大 7 日。
  https://support.google.com/analytics/answer/11198161

未確認:
- 1 回に指定できる指標・ディメンションの数の上限（公式の runReport の頁には書かれていない）。ここでは指標 7・ディメンション 2 に抑える。
- 率の指標（engagementRate など）が 0〜1 か 0〜100 か（公式の頁に書かれていない）。そのため率は API から取らず、件数から計算する。
- totals が metricAggregations=TOTAL で返る形（RESERVED_TOTAL の行）は公式の説明どおりに読むが、本物の応答では未確認。
- サービスアカウントのメールを GA4 のプロパティに足す手順は、開発者向けの公式の頁では見つからなかった（第三者の手順では
  「管理 → プロパティのアクセス管理 → ＋ → 閲覧者」）。
"""
from __future__ import annotations

import re
import urllib.parse
from pathlib import Path
from typing import Dict, List, Optional

from .base import Allowlist, Connector, ConnectorError, Secret, not_ready, register
from .google_read import ReadOnlyClient, Send, scope_step

ENV_CREDENTIALS = "ADS_GA4_CREDENTIALS_FILE"
ENV_ALLOWED = "ADS_ALLOWED_GA4_PROPERTY_IDS"
SCOPE = "https://www.googleapis.com/auth/analytics.readonly"
DATA_BASE = "https://analyticsdata.googleapis.com/v1beta"
ADMIN_BASE = "https://analyticsadmin.googleapis.com/v1beta"

GET_ROUTES = (
    r"https://analyticsadmin\.googleapis\.com/v1beta/accountSummaries(\?[A-Za-z0-9=&%._~-]*)?",
    r"https://analyticsadmin\.googleapis\.com/v1beta/properties/\d+",
)
POST_ROUTES = (r"https://analyticsdata\.googleapis\.com/v1beta/properties/\d+:runReport",)

METRICS = ("sessions", "engagedSessions", "keyEvents", "totalRevenue", "totalUsers", "newUsers", "averageSessionDuration")
PAGE_LIMIT = 10000   # 公式の既定と同じ。最大は 250,000
MAX_ROWS = 100000    # これを超えたら止める（期間を短くしてもらう）
SUMMARY_PAGE_SIZE = 200  # accountSummaries の最大

NOTES = {
    "遅れ": "GA4 のデータは処理に 24〜48 時間かかることがあり、その間は数字が変わる。遅れて届くデータは最大 7 日。"
            "直近 2〜3 日の数字は確定ではない（公式: support.google.com/analytics/answer/11198161）",
    "キーイベント": "キーイベントは、GA4 で「キーイベント」に指定したイベントの数（セッションの数ではない。1 回の訪問で 2 回数えることがある）",
    "率": "エンゲージ率・直帰率・キーイベント/セッションは、API の率の指標ではなく件数から計算した（率の単位が公式の頁に書かれていないため）。"
          "エンゲージのあったセッションは「10 秒を超えた・キーイベントがあった・2 画面以上見た」のどれか（公式の定義）",
    "ランディングページ": "ランディングページはセッションの最初のページビューのパス。ページビューの無いセッションは (not set) になる",
    "ユーザー": "ユーザーの数は重なるので、行を足し上げない。合計は API の合計（TOTAL）を使う",
    "広告との違い": "GA4 のセッションと、広告の管理画面のクリックは数え方が違うので一致しない",
}


class GA4Error(ConnectorError):
    """利用者に見せてよい文だけを持つ（鍵は入れない）。"""


def normalize_property_id(v: str) -> str:
    s = str(v or "").strip()
    s = s[len("properties/"):] if s.lower().startswith("properties/") else s
    if not re.fullmatch(r"\d{5,15}", s):
        raise ValueError(f"GA4 のプロパティ ID は数字（properties/ は付けても付けなくてもよい）。受け取った値: {v!r}")
    return s


SECRET = Secret(ENV_CREDENTIALS, "GA4 の",
                "Google Cloud でサービスアカウントの鍵（JSON）を作り、chmod 600 にして、この道具のフォルダの外に置く")
ALLOW = Allowlist(ENV_ALLOWED, "GA4 の", normalize_property_id, "ochinana-ads-connect check --media ga4")

SETUP = ("①Google Cloud のプロジェクトで Google Analytics Data API と Google Analytics Admin API を有効にする "
         "②サービスアカウントと鍵（JSON）を作る ③そのメールを GA4 のプロパティに閲覧者で足す "
         f"④鍵のファイルの場所を {ENV_CREDENTIALS} に入れる ⑤許可リスト（{ENV_ALLOWED}）。手順は README の「GA4・Search Console を読む」")


def make_client(send: Optional[Send] = None) -> ReadOnlyClient:
    return ReadOnlyClient("GA4 ", SECRET, SCOPE, GET_ROUTES, POST_ROUTES, GA4Error, send)


def _client(client: Optional[ReadOnlyClient]) -> ReadOnlyClient:
    return client or make_client()


# ---------------- 値の読み方 ----------------

def _num(v) -> Optional[float]:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _ratio(a: Optional[float], b: Optional[float], scale: float = 100.0, nd: int = 2) -> Optional[float]:
    return round(a / b * scale, nd) if a is not None and b else None


def _money(v: Optional[float], currency: str) -> Optional[float]:
    if v is None:
        return None
    return round(v) if currency == "JPY" else round(v, 2)


def _metric_row(m: Dict[str, Optional[float]], currency: str) -> dict:
    s, e, k = m.get("sessions"), m.get("engagedSessions"), m.get("keyEvents")
    dur = m.get("averageSessionDuration")
    return {
        "セッション": int(s or 0),
        "エンゲージのあったセッション": int(e or 0),
        "エンゲージ率（%）": _ratio(e, s),
        "直帰率（%）": _ratio((s or 0) - (e or 0), s) if s else None,
        "キーイベント": round(k, 2) if k is not None else None,
        "キーイベント/セッション（%）": _ratio(k, s),
        "収益": _money(m.get("totalRevenue"), currency),
        "ユーザー": int(m["totalUsers"]) if m.get("totalUsers") is not None else None,
        "新規ユーザー": int(m["newUsers"]) if m.get("newUsers") is not None else None,
        "平均セッション時間（秒）": round(dur, 1) if dur is not None else None,
    }


def parse_report(data: dict) -> List[dict]:
    """runReport の応答を、ディメンションと指標の名前つきの辞書の列にする。"""
    dims = [h.get("name") for h in data.get("dimensionHeaders") or []]
    mets = [h.get("name") for h in data.get("metricHeaders") or []]
    out = []
    for r in data.get("rows") or []:
        dv = [x.get("value") for x in r.get("dimensionValues") or []]
        mv = [_num(x.get("value")) for x in r.get("metricValues") or []]
        out.append({"d": dict(zip(dims, dv)), "m": dict(zip(mets, mv))})
    return out


def _totals_from(data: dict) -> Optional[Dict[str, Optional[float]]]:
    mets = [h.get("name") for h in data.get("metricHeaders") or []]
    tot = data.get("totals") or []
    if not tot:
        return None
    return dict(zip(mets, [_num(x.get("value")) for x in tot[0].get("metricValues") or []]))


def _quota(q: Optional[dict]) -> dict:
    out = {}
    for k, v in (q or {}).items():
        if isinstance(v, dict) and ("consumed" in v or "remaining" in v):
            out[k] = {"使った": v.get("consumed"), "残り": v.get("remaining")}
    return out or {"状態": "応答に上限の情報が無かった"}


def _warnings(meta: dict) -> List[str]:
    w = []
    if meta.get("subjectToThresholding"):
        w.append("しきい値が当たっている: 人数の少ない行は、個人を特定しないよう GA4 が省いている（合計と行の和が合わないことがある）")
    if meta.get("dataLossFromOtherRow"):
        w.append("種類が多すぎて、一部の行が (other) にまとめられた。期間を短くするか、参照元/メディアを外す")
    for s in meta.get("samplingMetadatas") or []:
        read, space = _num(s.get("samplesReadCount")), _num(s.get("samplingSpaceSize"))
        pct = f"{read / space * 100:.1f}%" if read and space else "割合は不明"
        w.append(f"サンプリングされている（イベントの {pct} を使った推計）")
    if meta.get("emptyReason"):
        w.append(f"空の理由（GA4 の文）: {meta['emptyReason']}")
    return w


# ---------------- 道具の中身 ----------------

def _property(c: ReadOnlyClient, pid: str) -> dict:
    return c.get(f"{ADMIN_BASE}/properties/{pid}")


def list_properties(client: Optional[ReadOnlyClient] = None) -> dict:
    """許可リストのプロパティの名前・時間帯・通貨。"""
    ids = ALLOW.ids()
    if not ids:
        raise ValueError(ALLOW.empty_message())
    c = _client(client)
    rows = []
    for pid in ids:
        try:
            p = _property(c, pid)
            rows.append({"ID": pid, "名前": p.get("displayName"), "時間帯": p.get("timeZone"), "通貨": p.get("currencyCode"),
                         "種類": p.get("propertyType"), "サービスの段": p.get("serviceLevel")})
        except GA4Error as ex:
            rows.append({"ID": pid, "読めない理由": str(ex)})
    return {"対象アカウント": f"GA4 の許可リストの {len(ids)} 件", "期間": "指定なし（いまの設定）", "単位": "プロパティ",
            "プロパティ": rows}


def _filter(field: str, value: str) -> dict:
    return {"filter": {"fieldName": field, "stringFilter": {"matchType": "CONTAINS", "value": value, "caseSensitive": False}}}


def report_body(start: str, end: str, page_dim: str, by_source: bool, page_contains: str = "",
                source_contains: str = "", offset: int = 0) -> dict:
    dims = [{"name": page_dim}] + ([{"name": "sessionSourceMedium"}] if by_source else [])
    body: dict = {
        "dateRanges": [{"startDate": start, "endDate": end}],
        "dimensions": dims,
        "metrics": [{"name": m} for m in METRICS],
        "orderBys": [{"metric": {"metricName": "sessions"}, "desc": True}],
        "metricAggregations": ["TOTAL"],
        "limit": str(PAGE_LIMIT),
        "offset": str(offset),
        "returnPropertyQuota": True,
    }
    filters = []
    if page_contains:
        filters.append(_filter(page_dim, page_contains))
    if source_contains and by_source:
        filters.append(_filter("sessionSourceMedium", source_contains))
    if len(filters) == 1:
        body["dimensionFilter"] = filters[0]
    elif filters:
        body["dimensionFilter"] = {"andGroup": {"expressions": filters}}
    return body


def landing_pages(property_id: str, start: str, end: str, top_n: int = 20, by_source: bool = True,
                  with_query: bool = False, page_contains: str = "", source_contains: str = "",
                  client: Optional[ReadOnlyClient] = None, out_dir: Optional[Path] = None) -> dict:
    """ランディングページ（× 参照元/メディア）ごとの、セッション・エンゲージ・キーイベント・収益。"""
    from .. import convert, gaql
    from ..config import out_dir as _out

    pid = ALLOW.require(property_id)
    gaql.validate_period(start, end)
    if source_contains and not by_source:
        raise ValueError("source_contains は by_source=True のときだけ使える")
    top_n = convert.clamp_top_n(top_n, 20, 100)
    page_dim = "landingPagePlusQueryString" if with_query else "landingPage"
    c = _client(client)
    try:
        prop = _property(c, pid)
    except GA4Error:
        prop = {}
    url = f"{DATA_BASE}/properties/{pid}:runReport"
    raw: List[dict] = []
    first: dict = {}
    offset = 0
    while True:
        data = c.query(url, report_body(start, end, page_dim, by_source, page_contains, source_contains, offset))
        first = first or data
        page = parse_report(data)
        raw += page
        total = int(_num(data.get("rowCount")) or 0)
        offset += len(page)
        if not page or offset >= total:
            break
        if offset >= MAX_ROWS:
            raise GA4Error(f"行が多すぎる（{MAX_ROWS:,} 行で止めた）。期間を短くするか、by_source=False にする")
    meta = first.get("metadata") or {}
    currency = meta.get("currencyCode") or prop.get("currencyCode") or ""
    tz = meta.get("timeZone") or prop.get("timeZone") or "プロパティの時間帯"
    rows = []
    for r in raw:
        d = {"ランディングページ": r["d"].get(page_dim)}
        if by_source:
            d["参照元/メディア"] = r["d"].get("sessionSourceMedium")
        d.update(_metric_row(r["m"], currency))
        rows.append(d)
    rows.sort(key=lambda r: -r["セッション"])
    unit = "ランディングページ" + (" × 参照元/メディア" if by_source else "") + " 1 組ごとの期間合計"
    name = f"（{prop['displayName']}）" if prop.get("displayName") else ""
    out = {"対象アカウント": f"GA4 プロパティ {pid}{name}", "期間": f"{start}〜{end}（{tz} の日付）",
           "単位": f"{unit}。収益は {currency or '通貨不明'}",
           "件数": {"行": len(rows), "表示した行": min(top_n, len(rows))}}
    tot = _totals_from(first)
    if tot:
        out["合計"] = _metric_row(tot, currency)
    elif rows:
        s = {k: sum((r["m"].get(k) or 0) for r in raw) for k in ("sessions", "engagedSessions", "keyEvents", "totalRevenue")}
        part = _metric_row(s, currency)
        out["合計"] = {k: v for k, v in part.items() if k not in ("ユーザー", "新規ユーザー", "平均セッション時間（秒）")}
    else:
        out["合計"] = "この期間にセッションが無い"
    out["行"] = rows[:top_n] if rows else "まだ無い（この期間にセッションが無い、または絞り込みに合う行が無い）"
    if len(rows) > top_n:
        fname = f"ga4_landing_pages_{pid}_{start}_{end}.csv"
        out["全件の CSV"] = convert.write_csv((out_dir or _out()) / fname, rows)
    w = _warnings(meta)
    if w:
        out["注意"] = w
    if currency and currency != "JPY":
        out["通貨"] = f"このプロパティの通貨は {currency}。収益は換算していない"
    out["注記"] = NOTES
    out["呼び出しの上限"] = _quota(first.get("propertyQuota"))
    return out


# ---------------- つなぐ・確かめる ----------------

def discover(client: Optional[ReadOnlyClient] = None) -> List[dict]:
    """この鍵で読めるプロパティの一覧（端末の connect check だけで使う。AI の道具からは呼ばない）。"""
    c = _client(client)
    rows: List[dict] = []
    token = ""
    for _ in range(50):
        q = {"pageSize": str(SUMMARY_PAGE_SIZE)}
        if token:
            q["pageToken"] = token
        data = c.get(f"{ADMIN_BASE}/accountSummaries?" + urllib.parse.urlencode(q))
        for a in data.get("accountSummaries") or []:
            for p in a.get("propertySummaries") or []:
                try:
                    pid = normalize_property_id(p.get("property", ""))
                except ValueError:
                    continue
                rows.append({"ID": pid, "表示 ID": f"properties/{pid}",
                             "名前": f"{a.get('displayName') or ''} / {p.get('displayName') or ''}", "通貨": "-"})
        token = data.get("nextPageToken") or ""
        if not token:
            return rows
    raise GA4Error("アカウントが多すぎる（50 ページで止めた）")


def check(client: Optional[ReadOnlyClient] = None) -> dict:
    """check_connection の GA4 の部分。鍵のファイル → 鍵の種類と範囲 → 許可リスト → 各プロパティ。"""
    steps: List[dict] = []
    stop = not_ready(SECRET, ALLOW, steps, SETUP, "GA4")
    if stop:
        return stop
    steps.insert(1, scope_step(SECRET, SCOPE, GA4Error))
    if steps[1]["結果"] == "直す":
        return {"段": steps, "結論": "鍵のファイルを直す。理由を見る。"}
    try:
        acc = list_properties(client)
    except GA4Error as ex:
        steps.append({"段": "3. 許可リストのプロパティ", "結果": "直す", "理由": str(ex)})
        return {"段": steps, "結論": "GA4 の API につながらない。理由の「直し方」を見る。"}
    ok = all("読めない理由" not in r for r in acc["プロパティ"])
    steps.append({"段": "3. 許可リストのプロパティ", "結果": "よい" if ok else "直す", "プロパティ": acc["プロパティ"]})
    return {"段": steps, "結論": ("GA4 もつながった（プロパティの設定を読めた。レポートは ga4_landing_pages で読む）。" if ok
                                 else "読めないプロパティがある。行の理由を見る。")}


CONNECTOR = register(Connector(
    name="ga4", label="GA4", secret=SECRET, allowlist=ALLOW, setup=SETUP, check=check, discover=discover,
    tools=("ga4_list_properties", "ga4_landing_pages"),
))
