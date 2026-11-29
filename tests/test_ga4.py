"""GA4 を読むだけの部品（connectors/ga4.py・google_read.py）。本物の API は呼ばない。プロパティ ID は架空。"""
import csv
import json
import os
import re
from pathlib import Path

import pytest

import ochinana_ads
from ochinana_ads import tools
from ochinana_ads.connectors import base, ga4, google_read

PID = "123456789"
OTHER = "987654321"
FAKE_KEY = "FAKE-PRIVATE-KEY-should-not-appear-ga4"
FAKE_REFRESH = "fake-refresh-token-should-not-appear-ga4"
PKG = Path(ochinana_ads.__file__).resolve().parent


class FakeSend:
    """(method, URL の正規表現, 応答) の表で返す。呼ばれた順に calls に残す。"""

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


def _sa_file(tmp_path, **extra):
    f = tmp_path / "ga4_key.json"
    f.write_text(json.dumps({"type": "service_account", "client_email": "reader@example-project.iam.gserviceaccount.com",
                             "private_key": FAKE_KEY, "token_uri": "https://oauth2.googleapis.com/token", **extra}))
    os.chmod(f, 0o600)
    return f


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv(ga4.ENV_CREDENTIALS, str(_sa_file(tmp_path)))
    monkeypatch.setenv(ga4.ENV_ALLOWED, f"properties/{PID}")
    return tmp_path


PROPERTY = {"name": f"properties/{PID}", "displayName": "見本のサイト", "timeZone": "Asia/Tokyo", "currencyCode": "JPY",
            "propertyType": "PROPERTY_TYPE_ORDINARY", "serviceLevel": "GOOGLE_ANALYTICS_STANDARD"}


def _report(rows, total=None, row_count=None, meta=None):
    dims = [{"name": "landingPage"}, {"name": "sessionSourceMedium"}]
    mets = [{"name": m, "type": "TYPE_INTEGER"} for m in ga4.METRICS]

    def mv(vals):
        return [{"value": str(v)} for v in vals]
    out = {"dimensionHeaders": dims, "metricHeaders": mets,
           "rows": [{"dimensionValues": [{"value": p}, {"value": s}], "metricValues": mv(v)} for p, s, v in rows],
           "rowCount": row_count if row_count is not None else len(rows),
           "metadata": {"currencyCode": "JPY", "timeZone": "Asia/Tokyo", **(meta or {})},
           "propertyQuota": {"tokensPerDay": {"consumed": 12, "remaining": 199988}, "tokensPerHour": {"consumed": 12, "remaining": 39988}}}
    if total:
        out["totals"] = [{"dimensionValues": [{"value": "RESERVED_TOTAL"}, {"value": "RESERVED_TOTAL"}], "metricValues": mv(total)}]
    return out


# sessions, engagedSessions, keyEvents, totalRevenue, totalUsers, newUsers, averageSessionDuration
ROWS = [("/lp/a", "google / cpc", (100, 60, 5, 12000.4, 90, 70, 45.25)),
        ("/lp/b", "google / organic", (300, 150, 3, 0, 250, 200, 30))]
TOTAL = (400, 210, 8, 12000.4, 330, 265, 33.8)


def _send(report=None):
    return FakeSend([("GET", r"/v1beta/properties/\d+$", PROPERTY),
                     ("POST", r":runReport$", report or _report(ROWS, TOTAL))])


# ---------------- 守り ----------------

def test_許可リストの外のプロパティは_APIを呼ぶ前に断る(env):
    s = _send()
    with pytest.raises(ValueError, match="許可リストに無い"):
        ga4.landing_pages(OTHER, "2026-11-01", "2026-11-07", client=ga4.make_client(s))
    assert s.calls == []


def test_許可リストが空なら_つなぎ方を返して呼ばない(env, monkeypatch):
    monkeypatch.setenv(ga4.ENV_ALLOWED, "")
    s = _send()
    with pytest.raises(ValueError, match="connect check --media ga4"):
        ga4.list_properties(ga4.make_client(s))
    assert s.calls == []


def test_プロパティIDの形をそろえる():
    assert ga4.normalize_property_id("properties/123456789") == PID
    assert ga4.normalize_property_id(" 123456789 ") == PID
    for bad in ("abc", "properties/12", "123-456-789"):
        with pytest.raises(ValueError):
            ga4.normalize_property_id(bad)


def test_POSTは決まったrunReportのURLだけ_ほかのメソッドは送らない(env):
    s = _send()
    c = ga4.make_client(s)
    with pytest.raises(ValueError, match="送ってよい URL"):
        c.query(f"{ga4.ADMIN_BASE}/properties/{PID}", {"displayName": "x"})  # 設定の URL へ POST しない
    with pytest.raises(ValueError, match="送ってよい URL"):
        c.query(f"{ga4.DATA_BASE}/properties/{PID}:batchRunReports", {})
    with pytest.raises(ValueError, match="送ってよい URL"):
        c.query(f"https://evil.example/v1beta/properties/{PID}:runReport", {})
    for m in ("PATCH", "DELETE", "PUT"):
        with pytest.raises(ValueError, match="送らない"):
            c._call(m, f"{ga4.ADMIN_BASE}/properties/{PID}", {})
    with pytest.raises(ValueError, match="送ってよい URL"):
        c.get(f"{ga4.DATA_BASE}/properties/{PID}:runReport")
    with pytest.raises(ValueError, match="URL に付けない"):
        c.get(f"{ga4.ADMIN_BASE}/accountSummaries?access_token=x")
    assert s.calls == []


def test_コードに書き込みの呼び方が無く_POSTは問い合わせの口の1か所だけ():
    srcs = {n: (PKG / "connectors" / n).read_text(encoding="utf-8") for n in ("ga4.py", "gsc.py", "google_read.py")}
    for name, s in srcs.items():
        code = "\n".join(l for l in s.splitlines() if not l.lstrip().startswith("#"))
        assert not re.search(r'["\'](PUT|PATCH|DELETE)["\']', code), name
        assert "urlopen(" not in code and "requests.post" not in code and ".delete(" not in code, name
        if name != "google_read.py":
            assert '"POST"' not in code and "'POST'" not in code, name  # 媒体の部品は c.query だけを使う
    assert srcs["google_read.py"].count('"POST"') == 2  # 守りの表と、query の 1 か所
    assert ga4.POST_ROUTES == (r"https://analyticsdata\.googleapis\.com/v1beta/properties/\d+:runReport",)


def test_要求するスコープはreadonlyだけ():
    assert ga4.SCOPE == "https://www.googleapis.com/auth/analytics.readonly"
    assert ga4.make_client(_send()).scope == ga4.SCOPE


def test_鍵の中身は_エラーの文にも返り値にも出ない(env):
    # send を差し替えない（本物の口）。偽の鍵では google-auth が認証を作れないので、通信の前に止まる
    out = ga4.list_properties(ga4.make_client())
    text = json.dumps(out, ensure_ascii=False)
    assert "読めない理由" in out["プロパティ"][0]
    assert FAKE_KEY not in text and "reader@" not in text
    st = json.dumps(base.REGISTRY["ga4"].check(), ensure_ascii=False)
    assert FAKE_KEY not in st


def test_APIのエラーは直し方をつけて返す(env):
    s = FakeSend([])

    def deny(method, url, body):
        s.calls.append(url)
        return 403, json.dumps({"error": {"code": 403, "message": "User does not have sufficient permissions for this property.",
                                          "status": "PERMISSION_DENIED"}}).encode()
    with pytest.raises(ga4.GA4Error, match="閲覧|足したか"):
        ga4.landing_pages(PID, "2026-11-01", "2026-11-07", client=ga4.make_client(deny))


# ---------------- 行の変換・合計・CSV ----------------

def test_ランディングページの行を変換し_率は件数から計算する(env, tmp_path):
    s = _send()
    out = ga4.landing_pages(PID, "2026-11-01", "2026-11-07", client=ga4.make_client(s), out_dir=tmp_path / "out")
    assert out["対象アカウント"] == f"GA4 プロパティ {PID}（見本のサイト）"
    assert "Asia/Tokyo" in out["期間"] and "JPY" in out["単位"]
    top = out["行"][0]
    assert top["ランディングページ"] == "/lp/b" and top["参照元/メディア"] == "google / organic"  # セッションの多い順
    a = out["行"][1]
    assert a["セッション"] == 100 and a["エンゲージ率（%）"] == 60.0 and a["直帰率（%）"] == 40.0
    assert a["キーイベント/セッション（%）"] == 5.0 and a["収益"] == 12000 and a["平均セッション時間（秒）"] == 45.2
    assert out["合計"]["セッション"] == 400 and out["合計"]["ユーザー"] == 330  # 合計は API の TOTAL
    assert out["呼び出しの上限"]["tokensPerDay"]["残り"] == 199988
    assert "全件の CSV" not in out and "遅れ" in out["注記"]
    method, url, body = s.calls[-1]
    assert method == "POST" and url.endswith(f"/properties/{PID}:runReport")
    assert [d["name"] for d in body["dimensions"]] == ["landingPage", "sessionSourceMedium"]
    assert body["dateRanges"] == [{"startDate": "2026-11-01", "endDate": "2026-11-07"}] and body["returnPropertyQuota"] is True


def test_上位N行を返し_全件はCSVに書く(env, tmp_path):
    out = ga4.landing_pages(PID, "2026-11-01", "2026-11-07", top_n=1, client=ga4.make_client(_send()), out_dir=tmp_path / "out")
    assert len(out["行"]) == 1 and out["件数"] == {"行": 2, "表示した行": 1}
    p = Path(out["全件の CSV"])
    with p.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert [r["ランディングページ"] for r in rows] == ["/lp/b", "/lp/a"]
    assert FAKE_KEY not in p.read_text(encoding="utf-8-sig")


def test_ページを送って全部読む(env, monkeypatch):
    monkeypatch.setattr(ga4, "PAGE_LIMIT", 2)
    rows = [(f"/p{i}", "x / y", (10 - i, 1, 0, 0, 1, 1, 1)) for i in range(3)]

    def page(body):
        off = int(body["offset"])
        return _report(rows[off:off + 2], row_count=3)
    s = FakeSend([("GET", r"/properties/\d+$", PROPERTY), ("POST", r":runReport$", page)])
    out = ga4.landing_pages(PID, "2026-11-01", "2026-11-07", client=ga4.make_client(s))
    assert out["件数"]["行"] == 3
    assert [int(b["offset"]) for m, u, b in s.calls if m == "POST"] == [0, 2]


def test_しきい値とotherの行を知らせる(env):
    rep = _report(ROWS, TOTAL, meta={"subjectToThresholding": True, "dataLossFromOtherRow": True})
    out = ga4.landing_pages(PID, "2026-11-01", "2026-11-07", client=ga4.make_client(_send(rep)))
    assert any("しきい値" in w for w in out["注意"]) and any("(other)" in w for w in out["注意"])


def test_絞り込みと参照元なし(env):
    s = _send()
    ga4.landing_pages(PID, "2026-11-01", "2026-11-07", by_source=False, with_query=True, page_contains="/lp/",
                      client=ga4.make_client(s))
    body = s.calls[-1][2]
    assert [d["name"] for d in body["dimensions"]] == ["landingPagePlusQueryString"]
    assert body["dimensionFilter"]["filter"]["fieldName"] == "landingPagePlusQueryString"
    with pytest.raises(ValueError, match="by_source"):
        ga4.landing_pages(PID, "2026-11-01", "2026-11-07", by_source=False, source_contains="cpc", client=ga4.make_client(s))


def test_期間の形が違えば断る(env):
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        ga4.landing_pages(PID, "2026/11/01", "2026-11-07", client=ga4.make_client(_send()))


# ---------------- つなぐ・確かめる ----------------

def test_discoverはaccountSummariesのページを送る(env):
    pages = {"": {"accountSummaries": [{"displayName": "見本の会社", "propertySummaries": [
        {"property": f"properties/{PID}", "displayName": "見本のサイト"}]}], "nextPageToken": "t2"},
             "t2": {"accountSummaries": [{"displayName": "別の見本", "propertySummaries": [
                 {"property": f"properties/{OTHER}", "displayName": "別のサイト"}]}]}}
    s = FakeSend([("GET", r"/accountSummaries", lambda b: None)])

    def send(method, url, body):
        s.calls.append(url)
        tok = re.search(r"pageToken=([^&]+)", url)
        return 200, json.dumps(pages[tok.group(1) if tok else ""]).encode()
    rows = ga4.discover(ga4.make_client(send))
    assert [r["ID"] for r in rows] == [PID, OTHER] and "pageSize=200" in s.calls[0]


def test_checkは用意が無ければまだと返し_APIを呼ばない(monkeypatch):
    monkeypatch.delenv(ga4.ENV_CREDENTIALS, raising=False)
    s = _send()
    out = ga4.check(ga4.make_client(s))
    assert "まだつないでいない" in out["結論"] and s.calls == []


def test_checkは鍵の種類とプロパティを確かめる(env):
    out = ga4.check(ga4.make_client(_send()))
    assert [x["段"] for x in out["段"]][:3] == ["1. 鍵のファイル", "1-2. 鍵の種類と範囲", "2. 許可リスト"]
    assert out["段"][1]["種類"] == "サービスアカウント" and "つながった" in out["結論"]


def test_authorized_userの広いスコープは知らせる(tmp_path, monkeypatch):
    f = tmp_path / "user.json"
    f.write_text(json.dumps({"type": "authorized_user", "client_id": "x.apps.googleusercontent.com", "client_secret": "fake-secret",
                             "refresh_token": FAKE_REFRESH, "scopes": ["https://www.googleapis.com/auth/analytics"]}))
    os.chmod(f, 0o600)
    monkeypatch.setenv(ga4.ENV_CREDENTIALS, str(f))
    monkeypatch.setenv(ga4.ENV_ALLOWED, PID)
    out = ga4.check(ga4.make_client(_send()))
    assert out["段"][1]["結果"].startswith("注意")
    assert FAKE_REFRESH not in json.dumps(out, ensure_ascii=False) and "fake-secret" not in json.dumps(out, ensure_ascii=False)


def test_種類の違う鍵のファイルは直すと返す(tmp_path, monkeypatch):
    f = tmp_path / "k.json"
    f.write_text(json.dumps({"access_token": FAKE_KEY}))
    os.chmod(f, 0o600)
    monkeypatch.setenv(ga4.ENV_CREDENTIALS, str(f))
    monkeypatch.setenv(ga4.ENV_ALLOWED, PID)
    out = ga4.check(ga4.make_client(_send()))
    assert out["段"][1]["結果"] == "直す" and FAKE_KEY not in json.dumps(out, ensure_ascii=False)


def test_登録簿に入り_check_connectionに出る(monkeypatch):
    assert base.REGISTRY["ga4"].discover is ga4.discover
    for c in base.REGISTRY.values():
        if c.secret:
            monkeypatch.delenv(c.secret.env, raising=False)
    monkeypatch.delenv("GOOGLE_ADS_CONFIGURATION_FILE_PATH", raising=False)
    out = tools.check_connection(run=lambda *a: [], accessible=lambda: [])
    assert "結論" in out["GA4"] and out["GA4"]["確かめの度合い"]
