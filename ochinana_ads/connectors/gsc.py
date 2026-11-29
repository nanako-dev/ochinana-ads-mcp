"""Google Search Console を読むだけの部品。検索の流入（クエリ・ページごとのクリック・表示・CTR・掲載順位）を読む（2026-11-30）。

守り:
- 読んでよいサイトは環境変数 ADS_ALLOWED_GSC_SITES（カンマ区切り。`sc-domain:example.com` か `https://example.com/`）。
  リストに無いサイトは、API を呼ぶ前に断る。サイトはコードに書かない。
- 鍵は環境変数 ADS_GSC_CREDENTIALS_FILE が指す JSON（サービスアカウントか authorized_user。GA4 と同じファイルでよい）。
- スコープは webmasters.readonly だけを要求する。
- 送るのは sites.list の GET と、searchAnalytics.query の POST だけ。
  searchAnalytics.query は公式の仕様で POST（読み取りの問い合わせ）。ほかの POST・PUT・PATCH・DELETE は送らない（google_read.py）。

公式で確かめたこと（2026-11-30）:
- searchAnalytics.query: POST https://www.googleapis.com/webmasters/v3/sites/siteUrl/searchAnalytics/query。
  スコープは webmasters.readonly か webmasters。日付は YYYY-MM-DD で太平洋時間、両端を含む。
  dimensions は country・device・page・query・searchAppearance・date・hour（ほかに brandedClassification）。
  type の既定は web。rowLimit は既定 1,000・1〜25,000、startRow は 0 から。dataState の既定は final（all で新しいデータも）。
  行はクリックの多い順（date でまとめたときは日付順）。全部の行を返す約束は無く、上位の行。ctr は 0〜1。
  metadata.first_incomplete_date は dataState=all かつ date でまとめたときに入る。
  https://developers.google.com/webmaster-tools/v1/searchanalytics/query
- sites.list: GET https://www.googleapis.com/webmasters/v3/sites。siteEntry[] に siteUrl と permissionLevel
  （siteOwner・siteFullUser・siteRestrictedUser・siteUnverifiedUser）。
  https://developers.google.com/webmaster-tools/v1/sites/list ・ https://developers.google.com/webmaster-tools/v1/sites
- 上限: サイトごと 1,200 QPM、ユーザーごと 1,200 QPM、プロジェクトごと 30,000,000 QPD・40,000 QPM。
  負荷の上限は 10 分と 1 日の単位で、期間が長いほど、page と query でまとめる・絞るほど重い。
  https://developers.google.com/webmaster-tools/limits
- 匿名化されたクエリは表にも API にも行が無い。合計（絞り込みなし）には入る。絞り込むと合計からも外れる。
  API で取り出せる行は 1 日・サイト・検索の種類ごとに 50,000 行まで。
  https://developers.google.com/search/blog/2022/10/performance-data-deep-dive
- データは通常 2〜3 日で見られるようになる。日付はカリフォルニアの時間。
  https://support.google.com/webmasters/answer/96568

未確認:
- サービスアカウントを Search Console のプロパティに「制限付きユーザー」で足せるか。公式に書かれているのは
  Indexing API の頁の「オーナーとして足す」手順だけ（https://developers.google.com/search/apis/indexing-api/v3/prereqs）。
  第三者の手順では「設定 → ユーザーと権限 → ユーザーを追加」で足している。足せなければ authorized_user の JSON を使う。
"""
from __future__ import annotations

import re
import urllib.parse
from pathlib import Path
from typing import List, Optional, Sequence

from .base import Allowlist, Connector, ConnectorError, Secret, not_ready, register
from .google_read import ReadOnlyClient, Send, scope_step

ENV_CREDENTIALS = "ADS_GSC_CREDENTIALS_FILE"
ENV_ALLOWED = "ADS_ALLOWED_GSC_SITES"
SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
BASE = "https://www.googleapis.com/webmasters/v3"

GET_ROUTES = (r"https://www\.googleapis\.com/webmasters/v3/sites",)
POST_ROUTES = (r"https://www\.googleapis\.com/webmasters/v3/sites/[A-Za-z0-9%._~-]+/searchAnalytics/query",)

DIMENSIONS = ("query", "page", "date", "device", "country", "searchAppearance")
DIM_JA = {"query": "クエリ", "page": "ページ", "date": "日付", "device": "デバイス", "country": "国", "searchAppearance": "検索での見え方"}
SEARCH_TYPES = ("web", "image", "video", "news", "discover", "googleNews")
DATA_STATES = ("final", "all")
PERMISSION_JA = {"siteOwner": "オーナー", "siteFullUser": "フルユーザー", "siteRestrictedUser": "制限付きユーザー",
                 "siteUnverifiedUser": "未確認のユーザー（読めない）"}
ROW_LIMIT = 25000   # 1 回の最大
MAX_ROWS = 50000    # 1 日・サイト・検索の種類ごとに取り出せる上限

NOTES = {
    "遅れ": "Search Console のデータは通常 2〜3 日たってから見られる。日付はカリフォルニアの時間（太平洋時間）",
    "匿名化": "ごく少ない人しか検索していないクエリは、個人を守るため行に出ない（匿名化）。"
              "そのため「行の合計」は「全体の合計」より小さい。絞り込むと全体の合計からも外れる",
    "上位の行": "API は全部の行を返す約束をしておらず、クリックの多い上位の行を返す。取り出せるのは 1 日・サイト・検索の種類ごとに 50,000 行まで",
    "CTR": "CTR は クリック ÷ 表示（API は 0〜1 で返すので、% に直した）",
    "掲載順位": "掲載順位は平均で、行どうしを足したり平均したりしない。全体の掲載順位は「全体の合計」の値を見る",
    "広告との違い": "ここは自然検索（広告ではない）のクリック。広告のクリックは入らない",
}


class GSCError(ConnectorError):
    """利用者に見せてよい文だけを持つ（鍵は入れない）。"""


def normalize_site(v: str) -> str:
    s = str(v or "").strip()
    if s.lower().startswith("sc-domain:"):
        host = s.split(":", 1)[1].strip().lower()
        if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", host):
            raise ValueError(f"ドメインのプロパティは sc-domain:example.com の形。受け取った値: {v!r}")
        return f"sc-domain:{host}"
    m = re.fullmatch(r"(https?)://([A-Za-z0-9.-]+)(/[^\s?#]*)?", s)
    if not m:
        raise ValueError(f"Search Console のサイトは sc-domain:example.com か https://example.com/ の形。受け取った値: {v!r}")
    path = m.group(3) or "/"
    if not path.endswith("/"):
        raise ValueError(f"URL プレフィックスのプロパティは、パスの末尾の / まで書く（例: https://example.com/blog/。ホストだけなら / を補う）。受け取った値: {v!r}")
    return f"{m.group(1).lower()}://{m.group(2).lower()}{path}"


SECRET = Secret(ENV_CREDENTIALS, "Search Console の",
                "Google Cloud でサービスアカウントの鍵（JSON）を作り、chmod 600 にして、この道具のフォルダの外に置く（GA4 と同じファイルでよい）")
ALLOW = Allowlist(ENV_ALLOWED, "Search Console の", normalize_site, "ochinana-ads-connect check --media gsc")

SETUP = ("①Google Cloud のプロジェクトで Google Search Console API を有効にする ②サービスアカウントと鍵（JSON）を作る（GA4 と同じでよい） "
         "③そのメールを Search Console のプロパティにユーザーとして足す "
         f"④鍵のファイルの場所を {ENV_CREDENTIALS} に入れる ⑤許可リスト（{ENV_ALLOWED}）。手順は README の「GA4・Search Console を読む」")


def make_client(send: Optional[Send] = None) -> ReadOnlyClient:
    return ReadOnlyClient("Search Console ", SECRET, SCOPE, GET_ROUTES, POST_ROUTES, GSCError, send)


def _client(client: Optional[ReadOnlyClient]) -> ReadOnlyClient:
    return client or make_client()


def query_url(site: str) -> str:
    return f"{BASE}/sites/{urllib.parse.quote(site, safe='')}/searchAnalytics/query"


def _sites(c: ReadOnlyClient) -> List[dict]:
    return [x for x in (c.get(f"{BASE}/sites").get("siteEntry") or []) if isinstance(x, dict)]


# ---------------- 道具の中身 ----------------

def list_sites(client: Optional[ReadOnlyClient] = None) -> dict:
    """許可リストのサイトと、この鍵の権限。許可リストに無いサイトは返さない。"""
    ids = ALLOW.ids()
    if not ids:
        raise ValueError(ALLOW.empty_message())
    c = _client(client)
    seen = {}
    for x in _sites(c):
        try:
            seen[normalize_site(x.get("siteUrl", ""))] = x.get("permissionLevel")
        except ValueError:
            continue
    rows = []
    for s in ids:
        if s not in seen:
            rows.append({"サイト": s, "読めない理由": "この鍵の Search Console に無い。サービスアカウントのメールをプロパティに足したか、書き方（sc-domain: か末尾の /）を確かめる"})
        elif seen[s] == "siteUnverifiedUser":
            rows.append({"サイト": s, "権限": PERMISSION_JA[seen[s]], "読めない理由": "所有権の確認が済んでいない"})
        else:
            rows.append({"サイト": s, "権限": PERMISSION_JA.get(seen[s], str(seen[s]))})
    return {"対象アカウント": f"Search Console の許可リストの {len(ids)} 件", "期間": "指定なし（いまの設定）", "単位": "サイト（プロパティ）",
            "サイト": rows}


def _check_dims(dimensions: Sequence[str]) -> List[str]:
    dims = [str(d).strip() for d in (dimensions or ()) if str(d).strip()]
    bad = [d for d in dims if d not in DIMENSIONS]
    if bad:
        raise ValueError(f"dimensions は {' / '.join(DIMENSIONS)} から選ぶ（受け取った値: {bad}）")
    if len(set(dims)) != len(dims):
        raise ValueError("同じディメンションを 2 回は指定できない")
    if not dims:
        raise ValueError("dimensions を 1 つ以上指定する（例: ['query']）")
    return dims


def query_body(start: str, end: str, dims: List[str], search_type: str, data_state: str,
               page_contains: str = "", query_contains: str = "", row_limit: int = ROW_LIMIT, start_row: int = 0) -> dict:
    body: dict = {"startDate": start, "endDate": end, "type": search_type, "dataState": data_state,
                  "rowLimit": row_limit, "startRow": start_row}
    if dims:
        body["dimensions"] = dims
    filters = []
    if page_contains:
        filters.append({"dimension": "page", "operator": "contains", "expression": page_contains})
    if query_contains:
        filters.append({"dimension": "query", "operator": "contains", "expression": query_contains})
    if filters:
        body["dimensionFilterGroups"] = [{"groupType": "and", "filters": filters}]
    return body


def _row(r: dict, dims: List[str]) -> dict:
    keys = list(r.get("keys") or [])
    d = {DIM_JA[k]: (keys[i] if i < len(keys) else None) for i, k in enumerate(dims)}
    ctr = r.get("ctr")
    d.update({"クリック": int(r.get("clicks") or 0), "表示": int(r.get("impressions") or 0),
              "CTR（%）": round(float(ctr) * 100, 2) if isinstance(ctr, (int, float)) else None,
              "掲載順位": round(float(r["position"]), 1) if isinstance(r.get("position"), (int, float)) else None})
    return d


def search_analytics(site: str, start: str, end: str, dimensions: Sequence[str] = ("query",), top_n: int = 20,
                     search_type: str = "web", data_state: str = "final", page_contains: str = "", query_contains: str = "",
                     client: Optional[ReadOnlyClient] = None, out_dir: Optional[Path] = None) -> dict:
    """クエリ・ページなどごとの クリック・表示・CTR・掲載順位。全体の合計（匿名化を含む）も並べる。"""
    from .. import convert, gaql
    from ..config import out_dir as _out

    s = ALLOW.require(site)
    gaql.validate_period(start, end)
    dims = _check_dims(dimensions)
    if search_type not in SEARCH_TYPES:
        raise ValueError(f"search_type は {' / '.join(SEARCH_TYPES)} のどれか（受け取った値: {search_type!r}）")
    if data_state not in DATA_STATES:
        raise ValueError(f"data_state は final（確定だけ・既定）か all（新しいデータも）（受け取った値: {data_state!r}）")
    top_n = convert.clamp_top_n(top_n, 20, 100)
    c = _client(client)
    url = query_url(s)
    raw: List[dict] = []
    first: dict = {}
    while len(raw) < MAX_ROWS:
        data = c.query(url, query_body(start, end, dims, search_type, data_state, page_contains, query_contains,
                                       ROW_LIMIT, len(raw)))
        first = first or data
        page = [x for x in (data.get("rows") or []) if isinstance(x, dict)]
        raw += page
        if len(page) < ROW_LIMIT:
            break
    capped = len(raw) >= MAX_ROWS
    rows = [_row(r, dims) for r in raw]
    # 全体の合計: ディメンション無しで 1 行（匿名化されたクエリを含む。絞り込みがあれば、それに合うものだけ）
    whole = c.query(url, query_body(start, end, [], search_type, data_state, page_contains, query_contains, 1, 0))
    whole_rows = [x for x in (whole.get("rows") or []) if isinstance(x, dict)]
    clicks = sum(r["クリック"] for r in rows)
    imp = sum(r["表示"] for r in rows)
    label = "・".join(DIM_JA[d] for d in dims)
    out = {"対象アカウント": f"Search Console {s}", "期間": f"{start}〜{end}（太平洋時間の日付）",
           "単位": f"{label} 1 つごとの期間合計（検索の種類: {search_type}、データ: {'確定だけ' if data_state == 'final' else '新しいデータも'}）",
           "件数": {"行": len(rows), "表示した行": min(top_n, len(rows))},
           "全体の合計": ({k: v for k, v in _row(whole_rows[0], []).items()} if whole_rows else "この期間に表示が無い"),
           "行の合計": {"クリック": clicks, "表示": imp, "CTR（%）": round(clicks / imp * 100, 2) if imp else None,
                    "注記": "行に出たものだけの和（匿名化されたクエリ・上位に入らない行を含まない）。掲載順位は足さない"}}
    out["行"] = rows[:top_n] if rows else "まだ無い（この期間に表示が無い、または絞り込みに合う行が無い）"
    if len(rows) > top_n:
        fname = f"gsc_{'_'.join(dims)}_{re.sub(r'[^A-Za-z0-9.-]+', '_', s).strip('_')}_{start}_{end}.csv"
        out["全件の CSV"] = convert.write_csv((out_dir or _out()) / fname, rows)
    meta = first.get("metadata") or {}
    warn = []
    if capped:
        warn.append(f"{MAX_ROWS:,} 行で止めた（API で取り出せる上限）。期間を短くするか、絞り込む")
    if meta.get("first_incomplete_date"):
        warn.append(f"{meta['first_incomplete_date']} 以降はまだ途中のデータで、これから変わりうる")
    if warn:
        out["注意"] = warn
    out["注記"] = NOTES
    out["呼び出しの上限"] = {"この道具で呼んだ回数": c.calls,
                       "公式の上限": "サイトごと・ユーザーごとに 1 分 1,200 回。負荷の上限は 10 分と 1 日の単位（期間が長い・page と query は重い）"}
    return out


# ---------------- つなぐ・確かめる ----------------

def discover(client: Optional[ReadOnlyClient] = None) -> List[dict]:
    """この鍵で見えるサイトの一覧（端末の connect check だけで使う。AI の道具からは呼ばない）。"""
    rows = []
    for x in _sites(_client(client)):
        try:
            s = normalize_site(x.get("siteUrl", ""))
        except ValueError:
            continue
        perm = x.get("permissionLevel")
        rows.append({"ID": s, "名前": "", "通貨": "-", "状態": "有効" if perm != "siteUnverifiedUser" else PERMISSION_JA[perm]})
    return rows


def check(client: Optional[ReadOnlyClient] = None) -> dict:
    """check_connection の Search Console の部分。鍵のファイル → 鍵の種類と範囲 → 許可リスト → 各サイト。"""
    steps: List[dict] = []
    stop = not_ready(SECRET, ALLOW, steps, SETUP, "Search Console")
    if stop:
        return stop
    steps.insert(1, scope_step(SECRET, SCOPE, GSCError))
    if steps[1]["結果"] == "直す":
        return {"段": steps, "結論": "鍵のファイルを直す。理由を見る。"}
    try:
        acc = list_sites(client)
    except GSCError as ex:
        steps.append({"段": "3. 許可リストのサイト", "結果": "直す", "理由": str(ex)})
        return {"段": steps, "結論": "Search Console の API につながらない。理由の「直し方」を見る。"}
    ok = all("読めない理由" not in r for r in acc["サイト"])
    steps.append({"段": "3. 許可リストのサイト", "結果": "よい" if ok else "直す", "サイト": acc["サイト"]})
    return {"段": steps, "結論": "Search Console もつながった。許可リストのサイトを読める。" if ok else "読めないサイトがある。行の理由を見る。"}


CONNECTOR = register(Connector(
    name="gsc", label="Search Console", secret=SECRET, allowlist=ALLOW, setup=SETUP, check=check, discover=discover,
    tools=("gsc_list_sites", "gsc_search_analytics"),
))
