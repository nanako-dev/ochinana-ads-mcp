"""Search Console を読むだけの部品（connectors/gsc.py）。本物の API は呼ばない。サイトは架空。"""
import csv
import json
import os
import re
from pathlib import Path

import pytest

from ochinana_ads import tools
from ochinana_ads.connectors import base, gsc

SITE = "https://example.com/"
DOMAIN = "sc-domain:example.com"
FAKE_KEY = "FAKE-PRIVATE-KEY-should-not-appear-gsc"


class FakeSend:
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def __call__(self, method, url, body):
        self.calls.append((method, url, body))
        for m, pat, resp in self.routes:
            if m == method and re.search(pat, url):
                r = resp(body) if callable(resp) else resp
                return 200, json.dumps(r).encode()
        return 404, json.dumps({"error": {"code": 404, "message": "not found", "status": "NOT_FOUND"}}).encode()


@pytest.fixture
def env(tmp_path, monkeypatch):
    f = tmp_path / "gsc_key.json"
    f.write_text(json.dumps({"type": "service_account", "client_email": "reader@example-project.iam.gserviceaccount.com",
                             "private_key": FAKE_KEY, "token_uri": "https://oauth2.googleapis.com/token"}))
    os.chmod(f, 0o600)
    monkeypatch.setenv(gsc.ENV_CREDENTIALS, str(f))
    monkeypatch.setenv(gsc.ENV_ALLOWED, f"{SITE}, {DOMAIN}")
    return tmp_path


SITES = {"siteEntry": [{"siteUrl": SITE, "permissionLevel": "siteRestrictedUser"},
                       {"siteUrl": DOMAIN, "permissionLevel": "siteOwner"},
                       {"siteUrl": "https://other.example/", "permissionLevel": "siteOwner"}]}
ROWS = [{"keys": ["見本 検索"], "clicks": 30, "impressions": 600, "ctr": 0.05, "position": 3.26},
        {"keys": ["見本 予約"], "clicks": 10, "impressions": 1000, "ctr": 0.01, "position": 8.04}]
WHOLE = {"rows": [{"clicks": 55, "impressions": 2000, "ctr": 0.0275, "position": 6.12}]}


def _query(body):
    return {"rows": ROWS} if body.get("dimensions") else WHOLE


def _send(q=_query):
    return FakeSend([("GET", r"/webmasters/v3/sites$", SITES), ("POST", r"/searchAnalytics/query$", q)])


# ---------------- 守り ----------------

def test_サイトの書き方をそろえる():
    assert gsc.normalize_site("SC-DOMAIN:Example.COM") == DOMAIN
    assert gsc.normalize_site("https://Example.com/") == SITE
    assert gsc.normalize_site("https://example.com") == SITE  # ホストだけなら末尾の / を補う
    assert gsc.normalize_site("https://example.com/blog/") == "https://example.com/blog/"
    for bad in ("example.com", "https://example.com/blog", "sc-domain:", "ftp://example.com/"):
        with pytest.raises(ValueError):
            gsc.normalize_site(bad)


def test_許可リストの外のサイトは_APIを呼ぶ前に断る(env):
    s = _send()
    with pytest.raises(ValueError, match="許可リストに無い"):
        gsc.search_analytics("https://other.example/", "2026-11-01", "2026-11-07", client=gsc.make_client(s))
    assert s.calls == []


def test_POSTは決まった問い合わせのURLだけ(env):
    s = _send()
    c = gsc.make_client(s)
    for url in (f"{gsc.BASE}/sites/{'https%3A%2F%2Fexample.com%2F'}",            # サイトを足す（PUT）の URL
                f"{gsc.BASE}/sites/https%3A%2F%2Fexample.com%2F/sitemaps/x",     # サイトマップの送信
                "https://searchconsole.googleapis.com/v1/urlInspection/index:inspect"):
        with pytest.raises(ValueError, match="送ってよい URL"):
            c.query(url, {})
    for m in ("PUT", "DELETE", "PATCH"):
        with pytest.raises(ValueError, match="送らない"):
            c._call(m, f"{gsc.BASE}/sites/https%3A%2F%2Fexample.com%2F", None)
    assert s.calls == []
    assert gsc.query_url(SITE) == f"{gsc.BASE}/sites/https%3A%2F%2Fexample.com%2F/searchAnalytics/query"
    assert gsc.query_url(DOMAIN) == f"{gsc.BASE}/sites/sc-domain%3Aexample.com/searchAnalytics/query"
    c.guard("POST", gsc.query_url(SITE))
    c.guard("POST", gsc.query_url(DOMAIN))


def test_要求するスコープはreadonlyだけ():
    assert gsc.SCOPE == "https://www.googleapis.com/auth/webmasters.readonly"


def test_鍵の中身は返り値に出ない(env):
    out = gsc.check(gsc.make_client())  # 本物の口。偽の鍵では通信の前に止まる
    text = json.dumps(out, ensure_ascii=False)
    assert FAKE_KEY not in text and "reader@" not in text and out["段"][-1]["結果"] == "直す"
    with pytest.raises(gsc.GSCError) as ei:
        gsc.list_sites(gsc.make_client())
    assert FAKE_KEY not in str(ei.value)


# ---------------- 行の変換・合計・CSV ----------------

def test_クエリの行を変換し_全体の合計と行の合計を並べる(env, tmp_path):
    s = _send()
    out = gsc.search_analytics(SITE, "2026-11-01", "2026-11-07", client=gsc.make_client(s), out_dir=tmp_path / "out")
    assert out["対象アカウント"] == f"Search Console {SITE}" and "太平洋時間" in out["期間"] and "クエリ" in out["単位"]
    r = out["行"][0]
    assert r == {"クエリ": "見本 検索", "クリック": 30, "表示": 600, "CTR（%）": 5.0, "掲載順位": 3.3}
    assert out["全体の合計"]["クリック"] == 55 and out["全体の合計"]["掲載順位"] == 6.1
    assert out["行の合計"]["クリック"] == 40 and out["行の合計"]["CTR（%）"] == 2.5
    assert "匿名化" in out["注記"] and "遅れ" in out["注記"]
    body = s.calls[0][2]
    assert body["dimensions"] == ["query"] and body["type"] == "web" and body["dataState"] == "final"
    assert body["rowLimit"] == gsc.ROW_LIMIT and body["startRow"] == 0
    assert "dimensions" not in s.calls[-1][2]  # 全体の合計はディメンション無し


def test_上位N行を返し_全件はCSVに書く(env, tmp_path):
    out = gsc.search_analytics(DOMAIN, "2026-11-01", "2026-11-07", dimensions=["page", "query"], top_n=1,
                               client=gsc.make_client(_send(lambda b: {"rows": [
                                   {"keys": ["https://example.com/a", "見本"], "clicks": 3, "impressions": 9, "ctr": 0.3333, "position": 1.5},
                                   {"keys": ["https://example.com/b", "見本"], "clicks": 1, "impressions": 9, "ctr": 0.1111, "position": 4.0}]}
                                   if b.get("dimensions") else WHOLE)), out_dir=tmp_path / "out")
    assert len(out["行"]) == 1 and out["行"][0]["ページ"] == "https://example.com/a"
    p = Path(out["全件の CSV"])
    assert p.name.startswith("gsc_page_query_sc-domain_example.com_")
    with p.open(encoding="utf-8-sig") as f:
        assert [r["ページ"] for r in csv.DictReader(f)] == ["https://example.com/a", "https://example.com/b"]


def test_行をstartRowで送って読む(env, monkeypatch):
    monkeypatch.setattr(gsc, "ROW_LIMIT", 2)
    many = [{"keys": [f"q{i}"], "clicks": 5 - i, "impressions": 10, "ctr": 0.1, "position": 2.0} for i in range(3)]

    def q(body):
        if not body.get("dimensions"):
            return WHOLE
        return {"rows": many[body["startRow"]:body["startRow"] + body["rowLimit"]]}
    s = _send(q)
    out = gsc.search_analytics(SITE, "2026-11-01", "2026-11-07", client=gsc.make_client(s))
    assert out["件数"]["行"] == 3
    assert [b["startRow"] for m, u, b in s.calls if b.get("dimensions")] == [0, 2]


def test_絞り込みと途中のデータの知らせ(env):
    s = _send(lambda b: {"rows": ROWS, "metadata": {"first_incomplete_date": "2026-11-06"}} if b.get("dimensions") else WHOLE)
    out = gsc.search_analytics(SITE, "2026-11-01", "2026-11-07", dimensions=("date",), data_state="all",
                               page_contains="/lp/", client=gsc.make_client(s))
    assert any("2026-11-06" in w for w in out["注意"])
    assert s.calls[0][2]["dimensionFilterGroups"] == [{"groupType": "and", "filters": [
        {"dimension": "page", "operator": "contains", "expression": "/lp/"}]}]


def test_引数の誤りは呼ぶ前に断る(env):
    s = _send()
    c = gsc.make_client(s)
    for kw in ({"dimensions": ["hour"]}, {"dimensions": ["query", "query"]}, {"dimensions": []},
               {"search_type": "shopping"}, {"data_state": "hourly_all"}):
        with pytest.raises(ValueError):
            gsc.search_analytics(SITE, "2026-11-01", "2026-11-07", client=c, **kw)
    assert s.calls == []


# ---------------- つなぐ・確かめる ----------------

def test_list_sitesは許可リストのサイトだけを返す(env):
    out = gsc.list_sites(gsc.make_client(_send()))
    text = json.dumps(out, ensure_ascii=False)
    assert "other.example" not in text
    assert [r["サイト"] for r in out["サイト"]] == [SITE, DOMAIN] and out["サイト"][0]["権限"] == "制限付きユーザー"


def test_checkは未確認のサイトを直すと返す(env):
    s = FakeSend([("GET", r"/sites$", {"siteEntry": [{"siteUrl": SITE, "permissionLevel": "siteUnverifiedUser"}]})])
    out = gsc.check(gsc.make_client(s))
    assert out["段"][-1]["結果"] == "直す" and "読めないサイト" in out["結論"]


def test_checkは用意が無ければまだと返し_APIを呼ばない(monkeypatch):
    monkeypatch.delenv(gsc.ENV_CREDENTIALS, raising=False)
    s = _send()
    assert "まだつないでいない" in gsc.check(gsc.make_client(s))["結論"] and s.calls == []


def test_discoverは見えるサイトを全部返す_端末だけで使う(env):
    rows = gsc.discover(gsc.make_client(_send()))
    assert [r["ID"] for r in rows] == [SITE, DOMAIN, "https://other.example/"]


def test_登録簿に入り_check_connectionに出る(monkeypatch):
    assert base.REGISTRY["gsc"].discover is gsc.discover
    for c in base.REGISTRY.values():
        if c.secret:
            monkeypatch.delenv(c.secret.env, raising=False)
    monkeypatch.delenv("GOOGLE_ADS_CONFIGURATION_FILE_PATH", raising=False)
    out = tools.check_connection(run=lambda *a: [], accessible=lambda: [])
    assert "結論" in out["Search Console"]
