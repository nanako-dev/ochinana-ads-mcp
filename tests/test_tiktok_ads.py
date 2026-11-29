"""TikTok 広告を読む部品（connectors/tiktok.py）。本物の API にはつながず、模擬の応答で確かめる。ID・名前は架空。"""
import argparse
import inspect
import json
import os
import urllib.parse

import pytest

from ochinana_ads import connect, tools
from ochinana_ads.connectors import base, tiktok

TOKEN = "fakeTikTokAccessTokenShouldNeverAppear0123456789abcdef"
A1, A2, OTHER = "7000000000000000111", "7000000000000000222", "7000000000000000999"


@pytest.fixture()
def env(tmp_path, monkeypatch):
    f = tmp_path / "tiktok_token.json"
    f.write_text(json.dumps({"access_token": TOKEN, "advertiser_ids": [A1, A2, OTHER], "scope": [4, 100]}), encoding="utf-8")
    os.chmod(f, 0o600)
    monkeypatch.setenv(tiktok.ENV_TOKEN_FILE, str(f))
    monkeypatch.setenv(tiktok.ENV_ALLOWED, f"{A1}, {A2}")
    monkeypatch.setenv("OCHINANA_ADS_OUT_DIR", str(tmp_path / "out"))
    return tmp_path


def adv(aid=A1, **kw):
    a = {"advertiser_id": aid, "name": "架空の広告アカウント", "currency": "JPY", "timezone": "Etc/GMT-9",
         "display_timezone": "Asia/Tokyo", "status": "STATUS_ENABLE"}
    a.update(kw)
    return a


def ok(data):
    return {"code": 0, "message": "OK", "request_id": "20261130000000FAKE", "data": data}


def info(*accounts):
    return ok({"list": list(accounts)})


def rep(rows, page=1, total_page=1):
    return ok({"list": rows, "page_info": {"page": page, "page_size": 1000, "total_number": len(rows), "total_page": total_page}})


def line(cid="1800000000000000001", name="架空キャンペーン A", spend="2000.00", imp="1000", clk="40", conv="4", reach="800", day=None, **m):
    dims = {"campaign_id": cid}
    if day:
        dims["stat_time_day"] = f"{day} 00:00:00"
    metrics = {"campaign_name": name, "spend": spend, "impressions": imp, "clicks": clk, "conversion": conv, "reach": reach,
               "currency": "JPY"}
    metrics.update(m)
    return {"dimensions": dims, "metrics": metrics}


class Fake:
    """GET の記録と、決めた応答を返す。道（path）ごとに応答を決め、page の値でページを分ける。"""

    def __init__(self, routes, headers=None):
        self.routes, self.calls, self.headers = routes, [], headers or {}

    def __call__(self, url, headers):
        self.calls.append((url, dict(headers)))
        u = urllib.parse.urlparse(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        resp = self.routes.get(u.path.replace("/open_api/v1.3", "", 1))
        if isinstance(resp, dict) and "_pages" in resp:
            resp = resp["_pages"].get(q.get("page"))
        if resp is None:
            return 404, {}, b"<html>404 page not found</html>"
        body = {k: v for k, v in resp.items() if k != "_status"}
        return resp.get("_status", 200), self.headers, json.dumps(body).encode()


def client(routes, headers=None):
    fake = Fake(routes, headers)
    return tiktok.make_client(fetch=fake, sleep=lambda s: None), fake


def query(url):
    return dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))


def report_urls(fake):
    return [u for u, _ in fake.calls if "/report/integrated/get/" in u]


def has_no_token(obj):
    return TOKEN not in json.dumps(obj, ensure_ascii=False)


# ---------------- 守り ----------------

def test_呼ぶのはGETだけで_書き込みの呼び方がコードに無い():
    src = inspect.getsource(tiktok)
    assert "urlopen(" not in src and "method=" not in src  # 外へ出る口は共通の口（base.http_get）の GET だけ
    assert '"POST"' not in src and ".delete(" not in src
    assert tiktok.http_get is base.http_get
    names = [n for n, _ in inspect.getmembers(tiktok.TikTokClient, inspect.isfunction)]
    assert not [n for n in names if n.lower().startswith(("post", "put", "patch", "delete", "create", "update"))]
    assert issubclass(tiktok.TikTokClient, base.GetClient)


def test_呼んでよい道は2つだけで_ほかの道は組み立てる前に断る(env):
    c, fake = client({})
    for good in ("/advertiser/info/", "/report/integrated/get/"):
        assert c.url(good).startswith("https://business-api.tiktok.com/open_api/v1.3/")
    for bad in ("/campaign/create/", "/campaign/status/update/", "/ad/update/", "/report/task/create/", "/oauth2/advertiser/get/",
                "/oauth2/access_token/", "/advertiser/info", "/report/integrated/get/../../campaign/create/", "/advertiser/update/"):
        with pytest.raises(ValueError, match="呼ぶ先の形"):
            c.get(bad)
    assert fake.calls == []


def test_鍵とアプリの秘密をURLに付ける呼び方は断る(env):
    c, fake = client({})
    for k in ("access_token", "token", "secret", "app_id", "auth_code", "Access-Token", "api_key"):
        with pytest.raises(ValueError, match="URL に付けない"):
            c.get("/advertiser/info/", {k: "x"})
    assert fake.calls == []


def test_許可リストに無いIDは_APIを呼ぶ前に断る(env):
    c, fake = client({"/advertiser/info/": info(adv())})
    with pytest.raises(ValueError, match="許可リストに無い"):
        tiktok.performance(OTHER, "2026-11-01", "2026-11-07", client=c)
    with pytest.raises(ValueError, match="許可リストに無い"):
        tiktok.daily(OTHER, "2026-11-01", "2026-11-07", client=c)
    with pytest.raises(ValueError, match="数字だけ"):
        tiktok.performance("act_123", "2026-11-01", "2026-11-07", client=c)
    assert fake.calls == []
    assert tiktok.ALLOW.ids() == (A1, A2)


def test_許可リストが空なら_用意の仕方を返す(env, monkeypatch):
    monkeypatch.setenv(tiktok.ENV_ALLOWED, "")
    c, fake = client({})
    with pytest.raises(ValueError, match="connect check --media tiktok"):
        tiktok.performance(A1, "2026-11-01", "2026-11-07", client=c)
    with pytest.raises(ValueError, match="connect check --media tiktok"):
        tiktok.list_accounts(client=c)
    assert fake.calls == []


def test_鍵はAccessTokenヘッダーだけで送り_URLにも返り値にもCSVにも出ない(env):
    rows = [line(cid=f"18000000000000001{i:02d}", name=f"架空 {i}", spend=str(100 + i)) for i in range(25)]
    c, fake = client({"/advertiser/info/": info(adv()), "/report/integrated/get/": rep(rows)})
    out = tiktok.performance(A1, "2026-11-01", "2026-11-07", top_n=5, client=c)
    for url, headers in fake.calls:
        assert headers["Access-Token"] == TOKEN and "Authorization" not in headers
        assert TOKEN not in url and "token" not in url.lower() and "secret" not in url
    assert has_no_token(out)
    csv_text = open(out["全件の CSV"], encoding="utf-8-sig").read()
    assert TOKEN not in csv_text and "架空 24" in csv_text


def test_鍵のファイルは1行の形でも読める(env, monkeypatch, tmp_path):
    f = tmp_path / "one_line.txt"
    f.write_text(TOKEN + "\n", encoding="utf-8")
    os.chmod(f, 0o600)
    monkeypatch.setenv(tiktok.ENV_TOKEN_FILE, str(f))
    assert tiktok.SECRET.read() == TOKEN and tiktok.token_file_advertiser_ids() == []


def test_本文のcodeが0以外なら_HTTP200でもエラーにし鍵を出さない(env):
    c, _ = client({"/advertiser/info/": {"code": 40105, "message": f"Access token {TOKEN} is invalid", "request_id": "RID1", "data": {}}})
    with pytest.raises(tiktok.TikTokError) as ei:
        tiktok.performance(A1, "2026-11-01", "2026-11-07", client=c)
    text = str(ei.value)
    assert TOKEN not in text and "[鍵]" in text and "code 40105" in text and "HTTP 200" in text
    assert "承認を取り消した" in text and "request_id RID1" in text


def test_上限のエラーは待ち方を返す(env):
    c, _ = client({"/advertiser/info/": info(adv()),
                   "/report/integrated/get/": {"code": 40100, "message": "Too many requests", "request_id": "RID2"}})
    with pytest.raises(tiktok.TikTokError) as ei:
        tiktok.performance(A1, "2026-11-01", "2026-11-07", client=c)
    assert "5 分" in str(ei.value) and "10 回/秒" in str(ei.value)


def test_HTTPのエラーで本文が読めなくても_読める文にする(env):
    c, _ = client({})  # 道に応答が無ければ 404 の HTML
    with pytest.raises(tiktok.TikTokError) as ei:
        tiktok.performance(A1, "2026-11-01", "2026-11-07", client=c)
    assert "HTTP 404" in str(ei.value) and "末尾の /" in str(ei.value)
    c, _ = client({"/advertiser/info/": {"code": 50000, "message": "System error", "_status": 200}})
    with pytest.raises(tiktok.TikTokError, match="TikTok 側の失敗"):
        tiktok.list_accounts(client=c)


def test_通信の失敗の文にも鍵を出さない(env):
    def boom(url, headers):
        raise OSError(f"failed with {headers['Access-Token']}")

    with pytest.raises(tiktok.TikTokError) as ei:
        tiktok.make_client(fetch=boom).get("/advertiser/info/", {"advertiser_ids": [A1]})
    assert TOKEN not in str(ei.value) and ei.value.__cause__ is None


def test_鍵のファイルの確かめは中身を開かない(env, monkeypatch):
    st = tiktok.SECRET.status()
    assert st["ファイル"] == "ある" and has_no_token(st)
    os.chmod(os.environ[tiktok.ENV_TOKEN_FILE], 0o644)
    assert "chmod 600" in json.dumps(tiktok.SECRET.status(), ensure_ascii=False)
    monkeypatch.delenv(tiktok.ENV_TOKEN_FILE)
    assert tiktok.ENV_TOKEN_FILE in tiktok.SECRET.status()["直し方"]


def test_広告アカウントの詳細は_個人の情報の項目を頼まない(env):
    c, fake = client({"/advertiser/info/": info(adv())})
    tiktok.list_accounts(client=c)
    q = query(fake.calls[0][0])
    assert json.loads(q["advertiser_ids"]) == [A1, A2]
    fields = json.loads(q["fields"])
    assert set(fields) == {"advertiser_id", "name", "currency", "timezone", "display_timezone", "status"}
    for private in ("email", "cellphone_number", "telephone_number", "address", "license_no", "license_url", "contacter", "balance"):
        assert private not in fields


# ---------------- 中身 ----------------

def test_期間の成果は_引数をGETで送り_日本語の列と合計と注記を返す(env):
    rows = [line(), line(cid="1800000000000000002", name="架空キャンペーン B", spend="3000.00", imp="3000", clk="60", conv="6", reach="2500")]
    c, fake = client({"/advertiser/info/": info(adv()), "/report/integrated/get/": rep(rows)})
    out = tiktok.performance(A1, "2026-11-01", "2026-11-07", client=c)
    q = query(report_urls(fake)[0])
    assert q["advertiser_id"] == A1 and q["report_type"] == "BASIC" and q["data_level"] == "AUCTION_CAMPAIGN"
    assert q["service_type"] == "AUCTION" and json.loads(q["dimensions"]) == ["campaign_id"]
    assert {"campaign_name", "spend", "impressions", "clicks", "conversion", "currency"} <= set(json.loads(q["metrics"]))
    assert q["start_date"] == "2026-11-01" and q["end_date"] == "2026-11-07" and q["page"] == "1" and q["page_size"] == "1000"
    assert out["対象アカウント"] == f"TikTok 広告 {A1}（架空の広告アカウント）"
    assert "Asia/Tokyo" in out["期間"] and "キャンペーン" in out["単位"] and "JPY" in out["単位"]
    r = out["行"][0]
    assert r["キャンペーン"] == "架空キャンペーン B" and r["キャンペーン ID"] == "1800000000000000002"  # 費用の多い順
    assert r["表示"] == 3000 and r["クリック"] == 60 and r["費用"] == 3000 and r["コンバージョン"] == 6
    assert r["CTR（%）"] == 2.0 and r["CPC"] == 50 and r["CPM"] == 1000 and r["CVR（%）"] == 10.0 and r["CPA"] == 500
    assert r["リーチ"] == 2500 and r["通貨"] == "JPY"
    t = out["合計"]
    assert t["表示"] == 4000 and t["クリック"] == 100 and t["費用"] == 5000 and t["コンバージョン"] == 10
    assert t["CTR（%）"] == 2.5 and t["CPC"] == 50 and t["CPM"] == 1250 and t["CVR（%）"] == 10.0 and t["CPA"] == 500
    assert "リーチ" not in t  # 人数は足さない
    for k in ("コンバージョン", "計算", "クリック", "リーチ", "遅れ", "金額", "削除したもの", "管理画面との違い"):
        assert k in out["注記"]
    assert "全件の CSV" not in out
    assert out["呼び出しの上限"]["呼んだ回数"] == 2 and "10 回/秒" in out["呼び出しの上限"]["公式の上限"]


def test_単位を変えられ_誤りは呼ぶ前に断る(env):
    ad = {"dimensions": {"ad_id": "1900000000000000001"},
          "metrics": {"campaign_name": "架空 C", "adgroup_name": "架空グループ", "ad_name": "架空の広告", "spend": "10", "impressions": "100",
                      "clicks": "2", "conversion": "-", "reach": "-", "currency": "JPY"}}
    c, fake = client({"/advertiser/info/": info(adv()), "/report/integrated/get/": rep([ad])})
    out = tiktok.performance(A1, "2026-11-01", "2026-11-07", level="ad", client=c)
    q = query(report_urls(fake)[0])
    assert q["data_level"] == "AUCTION_AD" and json.loads(q["dimensions"]) == ["ad_id"]
    assert {"campaign_name", "adgroup_name", "ad_name"} <= set(json.loads(q["metrics"]))
    r = out["行"][0]
    assert r["広告"] == "架空の広告" and r["広告グループ"] == "架空グループ" and r["広告 ID"] == "1900000000000000001"
    assert r["コンバージョン"] is None and r["CPA"] is None and r["リーチ"] is None  # "-" は 0 ではない
    n = len(fake.calls)
    with pytest.raises(ValueError, match="level"):
        tiktok.performance(A1, "2026-11-01", "2026-11-07", level="adset", client=c)
    with pytest.raises(ValueError, match="開始日"):
        tiktok.performance(A1, "2026-11-08", "2026-11-07", client=c)
    with pytest.raises(ValueError, match="365 日"):
        tiktok.performance(A1, "2025-01-01", "2026-11-07", client=c)
    with pytest.raises(ValueError, match="30 日"):
        tiktok.daily(A1, "2026-10-01", "2026-11-07", client=c)
    assert len(fake.calls) == n


def test_日別は_1日ごとの合計とCSVを返す(env):
    rows = [line(day="2026-11-01", name="架空 A", spend="100", imp="200", clk="10", conv="1"),
            line(cid="1800000000000000002", day="2026-11-01", name="架空 B", spend="300", imp="600", clk="20", conv="0"),
            line(day="2026-11-02", name="架空 A", spend="50", imp="100", clk="5", conv="2")]
    c, fake = client({"/advertiser/info/": info(adv()), "/report/integrated/get/": rep(rows)})
    out = tiktok.daily(A1, "2026-11-01", "2026-11-02", level="campaign", client=c)
    q = query(report_urls(fake)[0])
    assert json.loads(q["dimensions"]) == ["campaign_id", "stat_time_day"]
    days = out["日別の合計"]
    assert [d["日付"] for d in days] == ["2026-11-01", "2026-11-02"]
    assert days[0]["費用"] == 400 and days[0]["表示"] == 800 and days[0]["クリック"] == 30 and days[0]["コンバージョン"] == 1
    assert days[0]["CPA"] == 400 and days[1]["コンバージョン"] == 2 and days[1]["CPA"] == 25
    csv_text = open(out["全件の CSV"], encoding="utf-8-sig").read()
    head = csv_text.splitlines()[0]
    assert csv_text.count("\n") == 4 and "日付" in head and "キャンペーン" in head and "CPA" in head and "CTR（%）" in head


def test_ページはtotal_pageまで送る(env):
    p1 = rep([line(name="架空 1")], page=1, total_page=2)
    p2 = rep([line(cid="1800000000000000002", name="架空 2")], page=2, total_page=2)
    c, fake = client({"/advertiser/info/": info(adv()), "/report/integrated/get/": {"_pages": {"1": p1, "2": p2}}})
    out = tiktok.performance(A1, "2026-11-01", "2026-11-07", client=c)
    assert {r["キャンペーン"] for r in out["行"]} == {"架空 1", "架空 2"}
    urls = report_urls(fake)
    assert [query(u)["page"] for u in urls] == ["1", "2"]


def test_ページが多すぎれば止める(env, monkeypatch):
    monkeypatch.setattr(tiktok, "MAX_PAGES", 3)
    many = rep([line()], total_page=99)
    c, _ = client({"/advertiser/info/": info(adv()), "/report/integrated/get/": many})
    with pytest.raises(tiktok.TikTokError, match="3 ページで止めた"):
        tiktok.performance(A1, "2026-11-01", "2026-11-07", client=c)


def test_行が0件なら_配信が無いと返す(env):
    c, _ = client({"/advertiser/info/": info(adv()), "/report/integrated/get/": rep([])})
    out = tiktok.performance(A1, "2026-11-01", "2026-11-07", client=c)
    assert out["合計"] == "この期間に配信が無い" and "JPY" in out["単位"]
    out = tiktok.daily(A1, "2026-11-01", "2026-11-07", client=c)
    assert str(out["日別の合計"]).startswith("まだ無い") and "全件の CSV" not in out


def test_円以外のアカウントは注記し_小数2桁にする(env):
    c, _ = client({"/advertiser/info/": info(adv(currency="USD", display_timezone="America/New_York")),
                   "/report/integrated/get/": rep([line(spend="12.345", currency="USD")])})
    out = tiktok.performance(A1, "2026-11-01", "2026-11-07", client=c)
    assert "USD" in out["注記"]["通貨"] and out["行"][0]["費用"] == 12.35 and "America/New_York" in out["期間"]


def test_広告アカウントの情報が返らなければ_レポートを呼ばない(env):
    c, fake = client({"/advertiser/info/": info(), "/report/integrated/get/": rep([line()])})
    with pytest.raises(tiktok.TikTokError, match="レポートは呼んでいない"):
        tiktok.performance(A1, "2026-11-01", "2026-11-07", client=c)
    assert report_urls(fake) == []


def test_2万件の打ち切りの知らせと一部成功は_記録して注記する(env):
    body = rep([line()])
    body["code"] = 20001
    c, _ = client({"/advertiser/info/": info(adv()), "/report/integrated/get/": body},
                  headers={"X-Tt-Ads-Throttle": "Number of ad ids is equal or more than 20k, only return the top 20k id's results"})
    out = tiktok.performance(A1, "2026-11-01", "2026-11-07", client=c)
    assert "2 万件の打ち切り" in out["注記"] and "20k" in out["呼び出しの上限"]["TikTok からの知らせ"][0]
    assert "一部成功" in out["呼び出しの上限"]["注意"] and out["行"][0]["表示"] == 1000


def test_アカウントの一覧は_許可リストの分だけ1回で読む(env):
    c, fake = client({"/advertiser/info/": info(adv(A1), adv(OTHER, name="架空の外"))})
    out = tiktok.list_accounts(client=c)
    rows = {r["ID"]: r for r in out["アカウント"]}
    assert rows[A1]["名前"] == "架空の広告アカウント" and rows[A1]["状態"] == "有効" and rows[A1]["タイムゾーン"] == "Asia/Tokyo"
    assert "返らなかった" in rows[A2]["読めない理由"]
    assert OTHER not in json.dumps(out, ensure_ascii=False)  # 許可リストの外は返らせても出さない
    assert len(fake.calls) == 1 and has_no_token(out)
    assert out["対象アカウント"].startswith("TikTok 広告の許可リスト") and out["単位"] == "広告アカウント"


# ---------------- 接続の確かめ ----------------

def test_登録簿に入り_確かめの度合いは未確認と書く():
    c = base.REGISTRY["tiktok"]
    assert c.discover is tiktok.discover and c.check is tiktok.check
    assert c.verified.startswith("本物のアカウントでは未確認")
    assert c.tools == ("tiktok_list_accounts", "tiktok_get_performance", "tiktok_get_daily")


def test_checkは_用意が無ければ何が要るかを返し_APIを呼ばない(monkeypatch):
    monkeypatch.delenv(tiktok.ENV_TOKEN_FILE, raising=False)
    monkeypatch.delenv(tiktok.ENV_ALLOWED, raising=False)
    c, fake = client({})
    out = tiktok.check(client=c)
    assert out["段"][0]["結果"] == "まだ" and "まだつないでいない" in out["結論"] and "個人は不可" in out["結論"]
    assert fake.calls == []


def test_checkは_許可リストのアカウントが読めれば_つながったと返す(env):
    c, _ = client({"/advertiser/info/": info(adv(A1), adv(A2, name="架空 2"))})
    out = tiktok.check(client=c)
    assert out["結論"].startswith("TikTok 広告もつながった")
    assert [s["段"] for s in out["段"]] == ["1. 鍵のファイル", "2. 許可リスト", "3. 広告アカウントの詳細"]
    assert out["段"][2]["結果"] == "よい" and len(out["段"][2]["アカウント"]) == 2 and has_no_token(out)


def test_checkは_一部しか返らなければ注意_1件も無ければ直す(env):
    c, _ = client({"/advertiser/info/": info(adv(A1))})
    out = tiktok.check(client=c)
    assert out["段"][2]["結果"].startswith("注意") and out["段"][2]["返らなかった ID"] == [A2]
    c, _ = client({"/advertiser/info/": info()})
    out = tiktok.check(client=c)
    assert out["段"][2]["結果"] == "直す" and "合っていない" in out["結論"]
    c, _ = client({"/advertiser/info/": {"code": 40105, "message": "invalid token", "request_id": "R"}})
    out = tiktok.check(client=c)
    assert out["段"][2]["結果"] == "直す" and "40105" in out["段"][2]["理由"]


def test_check_connectionにTikTokの段が付く(monkeypatch):
    for c in base.REGISTRY.values():
        if c.secret:
            monkeypatch.delenv(c.secret.env, raising=False)
    monkeypatch.delenv("GOOGLE_ADS_CONFIGURATION_FILE_PATH", raising=False)
    out = tools.check_connection(run=lambda *a: [], accessible=lambda: [])
    part = out["TikTok 広告"]
    assert "結論" in part and part["確かめの度合い"].startswith("本物のアカウントでは未確認")


def test_discoverは_鍵のファイルのadvertiser_idsを詳細に渡す(env):
    c, fake = client({"/advertiser/info/": info(adv(A1), adv(OTHER, name="架空 2", currency="USD", status="STATUS_DISABLE"))})
    rows = tiktok.discover(client=c)
    assert json.loads(query(fake.calls[0][0])["advertiser_ids"]) == [A1, A2, OTHER]
    assert rows[0] == {"ID": A1, "表示 ID": A1, "名前": "架空の広告アカウント", "通貨": "JPY", "状態": "有効"}
    assert rows[1]["名前"].startswith("（情報が返らなかった）") and rows[2]["通貨"] == "USD" and rows[2]["状態"] == "STATUS_DISABLE"
    assert all("/oauth2/" not in u for u, _ in fake.calls)  # secret を URL に付ける一覧の端点は呼ばない


def test_discoverは_advertiser_idsが無ければ書き足し方を返す(env, monkeypatch, tmp_path):
    f = tmp_path / "only_token.json"
    f.write_text(json.dumps({"access_token": TOKEN}), encoding="utf-8")
    os.chmod(f, 0o600)
    monkeypatch.setenv(tiktok.ENV_TOKEN_FILE, str(f))
    c, fake = client({})
    with pytest.raises(tiktok.TikTokError, match="advertiser_ids") as ei:
        tiktok.discover(client=c)
    assert TOKEN not in str(ei.value) and fake.calls == []


def test_端末のcheckで_許可リストの1行を作る(env, monkeypatch, capsys):
    c, _ = client({"/advertiser/info/": info(adv(A1), adv(A2, name="架空 2"), adv(OTHER, name="架空 3", currency="USD"))})
    res = connect.cmd_check_media(argparse.Namespace(media="tiktok", allow_pipe=True), client=c, ask=lambda _: "3")
    assert res["line"] == f"{tiktok.ENV_ALLOWED}={OTHER}" and "USD" in res["notes"][0]
    shown = capsys.readouterr().out
    assert "AI に貼らない" in shown and TOKEN not in shown
    monkeypatch.delenv(tiktok.ENV_TOKEN_FILE)
    assert connect.cmd_check_media(argparse.Namespace(media="tiktok", allow_pipe=True), client=c, ask=lambda _: "1") is None
    assert "個人は不可" in capsys.readouterr().out
