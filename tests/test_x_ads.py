"""X の広告を読む部品（connectors/x_ads.py）。本物の API にはつながず、模擬の応答で確かめる。ID・名前・鍵は架空。"""
import argparse
import inspect
import json
import os
import urllib.parse

import pytest

from ochinana_ads import connect, tools
from ochinana_ads.connectors import base, x_ads

CK, CS = "fakeConsumerKey0123456789", "fakeConsumerSecretShouldNeverAppear0123456789"
AT, AS = "1111-fakeAccessTokenShouldNeverAppear", "fakeAccessSecretShouldNeverAppear9876"
SECRETS = (CK, CS, AT, AS)
A1, A2, OTHER = "fake1aa", "fake2bb", "fake9zz"
NOW = 1798000000.0  # 2026-12 のある時刻（架空の「今」。Asia/Tokyo は +09:00 で固定）


def write_creds(path, **over):
    data = {"consumer_key": CK, "consumer_secret": CS, "access_token": AT, "access_token_secret": AS}
    data.update(over)
    path.write_text(json.dumps({k: v for k, v in data.items() if v is not None}), encoding="utf-8")
    os.chmod(path, 0o600)


@pytest.fixture()
def env(tmp_path, monkeypatch):
    f = tmp_path / "x_ads.json"
    write_creds(f)
    monkeypatch.setenv(x_ads.ENV_CRED_FILE, str(f))
    monkeypatch.setenv(x_ads.ENV_ALLOWED, f"{A1}, {A2}")
    monkeypatch.setenv("OCHINANA_ADS_OUT_DIR", str(tmp_path / "out"))
    return tmp_path


def account(aid=A1, **kw):
    a = {"name": "架空の広告アカウント", "business_name": None, "timezone": "Asia/Tokyo",
         "timezone_switch_at": "2020-01-01T15:00:00Z", "id": aid, "approval_status": "ACCEPTED", "deleted": False}
    a.update(kw)
    return {"data": a, "request": {"params": {"account_id": aid}}}


def camp(cid, name, currency="JPY", status="ACTIVE"):
    return {"id": cid, "name": name, "currency": currency, "entity_status": status, "deleted": False}


def eng(imp, clicks, url_clicks, spend_yen, engagements=None, days=1):
    """ENGAGEMENT と BILLING の指標。days 日ぶんの配列にする（最初の日に全部を入れ、ほかの日は null）。"""
    def arr(v):
        return [v] + [None] * (days - 1)
    return {"impressions": arr(imp), "clicks": arr(clicks), "url_clicks": arr(url_clicks),
            "engagements": arr(engagements if engagements is not None else clicks),
            "billed_charge_local_micro": arr(int(spend_yen * 1_000_000)), "likes": None}


def conv(site=0, purchases=0, days=1):
    def obj(v):
        return {"metric": [v] + [None] * (days - 1), "order_quantity": None, "sale_amount": None}
    return {"conversion_site_visits": obj(site), "conversion_purchases": obj(purchases), "conversion_sign_ups": None,
            "conversion_custom": obj(0), "conversion_downloads": None, "conversion_add_to_carts": obj(99)}


class Fake:
    """GET の記録と、決めた応答を返す。統計は (entity_id, metric_groups) ごとの指標を返す。"""

    def __init__(self, routes=None, stats=None, active=None, headers=None):
        self.routes, self.stats, self.active = routes or {}, stats or {}, active
        self.calls, self.headers = [], headers or {}

    def __call__(self, url, headers):
        self.calls.append((url, dict(headers)))
        u = urllib.parse.urlparse(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        path = u.path
        if path.endswith("/active_entities"):
            ids = self.active if self.active is not None else sorted({k[0] for k in self.stats})
            return 200, self.headers, json.dumps({"data": [{"entity_id": i, "placements": ["ALL_ON_TWITTER"]} for i in ids]}).encode()
        if path.startswith("/12/stats/accounts/"):
            groups = q["metric_groups"]
            data = []
            for eid in q["entity_ids"].split(","):
                m = self.stats.get((eid, groups))
                if m is not None:
                    data.append({"id": eid, "id_data": [{"segment": None, "metrics": m}]})
            return 200, self.headers, json.dumps({"data_type": "stats", "data": data, "request": {"params": q}}).encode()
        resp = self.routes.get(path)
        if callable(resp):
            resp = resp(q)
        if resp is None:
            return 404, {}, json.dumps({"errors": [{"code": "NOT_FOUND", "message": "not found"}]}).encode()
        body = {k: v for k, v in resp.items() if k != "_status"}
        return resp.get("_status", 200), self.headers, json.dumps(body).encode()


def client(fake):
    return x_ads.make_client(fetch=fake, sleep=lambda s: None, now=lambda: NOW, nonce=lambda: "fixednonce")


def routes_for(aid=A1, camps=None, roles=("CAMPAIGN_ANALYST",), currency="JPY"):
    camps = camps or []
    return {
        f"/12/accounts/{aid}": account(aid),
        f"/12/accounts/{aid}/authenticated_user_access": {"data": {"user_id": "1", "permissions": list(roles)}},
        f"/12/accounts/{aid}/funding_instruments": {"data": [{"id": "fi1", "currency": currency}], "next_cursor": None},
        f"/12/accounts/{aid}/campaigns": {"data": camps, "next_cursor": None},
    }


def stats_calls(fake):
    return [u for u, _ in fake.calls if "/12/stats/accounts/" in u and "active_entities" not in u]


def query(url):
    return dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))


def text_has_no_secret(obj):
    s = json.dumps(obj, ensure_ascii=False)
    return not any(x in s for x in SECRETS)


# ---------------- 署名（公式の例） ----------------

OFFICIAL_BASE = ("POST&https%3A%2F%2Fapi.x.com%2F1.1%2Fstatuses%2Fupdate.json&include_entities%3Dtrue%26oauth_consumer_key%3Dxvz1evFS4wEEPTGEFPHBog"
                 "%26oauth_nonce%3DkYjzVBB8Y0ZFabxSWbWovY3uYSQ2pTgmZeNu2VS4cg%26oauth_signature_method%3DHMAC-SHA1%26oauth_timestamp%3D1318622958"
                 "%26oauth_token%3D370773112-GmHxMAgYyLbNEtIKZeRNFsMKPR9EyMZeS9weJAEb%26oauth_version%3D1.0%26status%3DHello%2520Ladies%2520%252B"
                 "%2520Gentlemen%252C%2520a%2520signed%2520OAuth%2520request%2521")
OFFICIAL_PARAMS = [("status", "Hello Ladies + Gentlemen, a signed OAuth request!"), ("include_entities", "true"),
                   ("oauth_consumer_key", "xvz1evFS4wEEPTGEFPHBog"), ("oauth_nonce", "kYjzVBB8Y0ZFabxSWbWovY3uYSQ2pTgmZeNu2VS4cg"),
                   ("oauth_signature_method", "HMAC-SHA1"), ("oauth_timestamp", "1318622958"),
                   ("oauth_token", "370773112-GmHxMAgYyLbNEtIKZeRNFsMKPR9EyMZeS9weJAEb"), ("oauth_version", "1.0")]
OFFICIAL_CS, OFFICIAL_TS = "kAcSOqF21Fu85e7zjz7ZN2U4ZRhfV3WpwPAoE3Z7kBw", "LswwdoUaIvS8ltyTt5jkRh4J50vUPVVHtR2YPi5kE"


def test_署名の基の文字列は_公式の例と同じになる():
    # https://docs.x.com/fundamentals/authentication/oauth-1-0a/creating-a-signature の例（例の値は公式が無効にした値）
    got = x_ads.base_string("POST", "https://api.x.com/1.1/statuses/update.json", OFFICIAL_PARAMS)
    assert got == OFFICIAL_BASE and got.count("&") == 2


def test_署名は_公式の例の値になる():
    assert x_ads.signature(OFFICIAL_BASE, OFFICIAL_CS, OFFICIAL_TS) == "Ls93hJiZbQ3akF3HF3x1Bz8/zU4="


def test_ヘッダーは7つの組で_値をpercent_encodingする():
    creds = x_ads.Credentials("xvz1evFS4wEEPTGEFPHBog", OFFICIAL_CS, "370773112-GmHxMAgYyLbNEtIKZeRNFsMKPR9EyMZeS9weJAEb", OFFICIAL_TS)
    h = x_ads.oauth_header("POST", "https://api.x.com/1.1/statuses/update.json",
                           [("status", "Hello Ladies + Gentlemen, a signed OAuth request!"), ("include_entities", "true")],
                           creds, "kYjzVBB8Y0ZFabxSWbWovY3uYSQ2pTgmZeNu2VS4cg", 1318622958)
    assert h.startswith("OAuth ") and h.count('="') == 7
    assert 'oauth_signature="Ls93hJiZbQ3akF3HF3x1Bz8%2FzU4%3D"' in h
    assert 'oauth_signature_method="HMAC-SHA1"' in h and 'oauth_version="1.0"' in h
    assert OFFICIAL_CS not in h and OFFICIAL_TS not in h  # 秘密の 2 つはヘッダーに入らない


def test_percent_encodingは_RFC3986の決まり():
    assert x_ads.pct("2026-11-01T15:00:00Z") == "2026-11-01T15%3A00%3A00Z"
    assert x_ads.pct("a,b") == "a%2Cb" and x_ads.pct("+") == "%2B" and x_ads.pct("~-._") == "~-._"
    assert x_ads.pct("日") == "%E6%97%A5"


def test_送るURLと署名の引数がそろう(env):
    fake = Fake(routes_for())
    c = client(fake)
    c.get(f"/12/accounts/{A1}/campaigns", {"campaign_ids": "c1,c2", "count": "1000"})
    url, headers = fake.calls[0]
    assert url == f"https://ads-api.x.com/12/accounts/{A1}/campaigns?campaign_ids=c1%2Cc2&count=1000"
    auth = headers["Authorization"]
    parts = dict(p.split("=", 1) for p in auth[len("OAuth "):].split(", "))
    sig = urllib.parse.unquote(parts.pop("oauth_signature").strip('"'))
    oauth = [(k, urllib.parse.unquote(v.strip('"'))) for k, v in parts.items()]
    base_ = x_ads.base_string("GET", f"https://ads-api.x.com/12/accounts/{A1}/campaigns",
                              [("campaign_ids", "c1,c2"), ("count", "1000")] + oauth)
    assert x_ads.signature(base_, CS, AS) == sig
    assert dict(oauth)["oauth_timestamp"] == str(int(NOW)) and dict(oauth)["oauth_nonce"] == "fixednonce"


# ---------------- 守り ----------------

def test_呼ぶのはGETだけで_書き込みの呼び方がコードに無い():
    token_src = inspect.getsource(x_ads._post_token)  # POST はトークンの作り直しの送り口の中だけ（TOKEN_URL だけ）
    src = inspect.getsource(x_ads)
    assert src.count(token_src) == 1
    src = src.replace(token_src, "")
    assert "urlopen(" not in src and "method=" not in src  # Ads API への口は共通の口（base.http_get）の GET だけ
    assert x_ads.http_get is base.http_get
    assert '"POST"' not in src and "'POST'" not in src
    assert token_src.index("guard_token_url(url)") < token_src.index("urlopen(")
    names = [n for n, _ in inspect.getmembers(x_ads.XAdsClient, inspect.isfunction)]
    assert not [n for n in names if n.lower().startswith(("post", "put", "patch", "delete"))]
    assert issubclass(x_ads.XAdsClient, base.GetClient)
    assert 'oauth_header("GET"' in inspect.getsource(x_ads.XAdsClient.get)


def test_呼んでよい道だけを組み立て_ほかは断る(env):
    fake = Fake()
    c = client(fake)
    for ok in ("/12/accounts", f"/12/accounts/{A1}", f"/12/accounts/{A1}/campaigns", f"/12/accounts/{A1}/line_items",
               f"/12/accounts/{A1}/promoted_tweets", f"/12/accounts/{A1}/funding_instruments",
               f"/12/accounts/{A1}/authenticated_user_access", f"/12/stats/accounts/{A1}", f"/12/stats/accounts/{A1}/active_entities"):
        assert c.url(ok).startswith("https://ads-api.x.com/12/")
    for bad in (f"/12/stats/jobs/accounts/{A1}", f"/12/accounts/{A1}/campaigns/c1", f"/12/accounts/{A1}/tailored_audiences",
                f"/12/batch/accounts/{A1}/campaigns", "/11/accounts", f"/12/accounts/{A1}/../x", "/2/tweets"):
        with pytest.raises(ValueError, match="呼ぶ先の形"):
            c.get(bad)
    assert fake.calls == []


def test_許可リストに無いIDは_APIを呼ぶ前に断る(env):
    fake = Fake(routes_for())
    c = client(fake)
    for fn in (x_ads.performance, x_ads.daily):
        with pytest.raises(ValueError, match="許可リストに無い"):
            fn(OTHER, "2026-11-01", "2026-11-07", client=c)
    with pytest.raises(ValueError, match="英数字"):
        x_ads.performance("act-123!", "2026-11-01", "2026-11-07", client=c)
    assert fake.calls == []
    assert x_ads.ALLOW.ids() == (A1, A2)


def test_許可リストが空なら_用意の仕方を返す(env, monkeypatch):
    monkeypatch.setenv(x_ads.ENV_ALLOWED, "")
    fake = Fake()
    c = client(fake)
    with pytest.raises(ValueError, match="connect check --media x"):
        x_ads.performance(A1, "2026-11-01", "2026-11-07", client=c)
    with pytest.raises(ValueError, match="connect check --media x"):
        x_ads.list_accounts(client=c)
    assert fake.calls == []


def test_鍵と署名はヘッダーだけで送り_URLにも返り値にもCSVにも出ない(env):
    camps = [camp(f"c{i}", f"架空 {i}") for i in range(25)]
    stats = {(f"c{i}", "ENGAGEMENT,BILLING"): eng(100, 5, 3, 100 + i) for i in range(25)}
    fake = Fake(routes_for(camps=camps), stats)
    out = x_ads.performance(A1, "2026-11-01", "2026-11-07", top_n=5, client=client(fake))
    sigs = set()
    for url, headers in fake.calls:
        assert headers["Authorization"].startswith("OAuth ")
        assert not any(x in url for x in SECRETS) and "oauth_" not in url
        assert CS not in headers["Authorization"] and AS not in headers["Authorization"]
        sigs.add(headers["Authorization"].split("oauth_signature=")[1].split(",")[0])
        assert sigs  # 署名は URL ごとに作る
    assert len(sigs) > 1
    assert text_has_no_secret(out) and "oauth_signature" not in json.dumps(out, ensure_ascii=False)
    csv_text = open(out["全件の CSV"], encoding="utf-8-sig").read()
    assert not any(x in csv_text for x in SECRETS) and "架空 24" in csv_text


def test_鍵や署名の引数をURLに付ける呼び方は断る(env):
    fake = Fake()
    c = client(fake)
    for k in ("access_token", "token", "api_key", "oauth_signature", "oauth_token", "OAUTH_NONCE"):
        with pytest.raises(ValueError, match="URL に付けない"):
            c.get(f"/12/accounts/{A1}", {k: "x"})
    assert fake.calls == []


def test_APIのエラーの文に鍵が混じっても_出さない(env):
    fake = Fake({f"/12/accounts/{A1}": {"errors": [{"code": "UNAUTHORIZED_ACCESS", "message": f"bad {CK} {AT} {AS}"}], "_status": 401}})
    with pytest.raises(x_ads.XAdsError) as ei:
        x_ads.performance(A1, "2026-11-01", "2026-11-07", client=client(fake))
    text = str(ei.value)
    assert not any(x in text for x in SECRETS) and "[鍵]" in text
    assert "HTTP 401" in text and "UNAUTHORIZED_ACCESS" in text and "作り直した" in text


def test_エラーの形ごとに_読める文と直し方を返す(env):
    cases = [
        ({"errors": [{"code": "INVALID_PARAMETER", "message": "Expected time", "parameter": "start_time"}], "_status": 400},
         ["HTTP 400", "INVALID_PARAMETER", "start_time"]),
        ({"errors": [{"code": "UNAUTHORIZED_CLIENT_APPLICATION", "message": "no"}], "_status": 403}, ["Ads API の承認"]),
        ({"errors": [{"code": "TOO_MANY_REQUESTS", "message": "rate"}], "_status": 429}, ["250 回/15 分", "UTC より後に呼ぶ"]),
        ({"errors": [{"code": "SERVICE_UNAVAILABLE", "message": "busy"}], "_status": 503}, ["30 秒より後"]),
    ]
    for resp, words in cases:
        fake = Fake({f"/12/accounts/{A1}": resp}, headers={"x-rate-limit-reset": str(int(NOW) + 600), "retry-after": "30"})
        with pytest.raises(x_ads.XAdsError) as ei:
            x_ads.performance(A1, "2026-11-01", "2026-11-07", client=client(fake))
        for w in words:
            assert w in str(ei.value), (w, str(ei.value))


def test_本文がJSONでないエラーは_HTTPの番号で読む(env):
    def fetch(url, headers):
        return 404, {}, b"<html>not found</html>"

    with pytest.raises(x_ads.XAdsError, match="HTTP 404"):
        x_ads.make_client(fetch=fetch, now=lambda: NOW).get(f"/12/accounts/{A1}")


def test_通信の失敗の文にも鍵を出さない(env):
    def boom(url, headers):
        raise OSError(f"failed with {headers['Authorization']} {CS}")

    with pytest.raises(x_ads.XAdsError) as ei:
        x_ads.make_client(fetch=boom, now=lambda: NOW).get(f"/12/accounts/{A1}")
    assert not any(x in str(ei.value) for x in SECRETS) and ei.value.__cause__ is None


def test_鍵のファイルは4つの値を読み_足りなければ名前だけ返す(env):
    creds = x_ads.read_credentials()
    assert creds.values() == SECRETS and not any(x in repr(creds) for x in SECRETS)
    f = env / "x_ads.json"
    write_creds(f, access_token_secret=None)
    with pytest.raises(x_ads.XAdsError, match="access_token_secret") as ei:
        x_ads.read_credentials()
    assert not any(x in str(ei.value) for x in SECRETS)
    f.write_text(json.dumps({"api_key": CK, "api_key_secret": CS, "access_token": AT, "access_token_secret": AS}))
    assert x_ads.read_credentials().consumer_secret == CS  # 開発者コンソールの呼び名でも読む
    f.write_text("not json " + CS)
    with pytest.raises(x_ads.XAdsError, match="JSON が読めない") as ei:
        x_ads.read_credentials()
    assert CS not in str(ei.value)
    write_creds(f, consumer_key="has space")
    with pytest.raises(x_ads.XAdsError, match="空白"):
        x_ads.read_credentials()


def test_鍵のファイルの確かめは中身を開かない(env, monkeypatch):
    st = x_ads.SECRET.status()
    assert st["ファイル"] == "ある" and text_has_no_secret(st)
    os.chmod(os.environ[x_ads.ENV_CRED_FILE], 0o644)
    assert "chmod 600" in json.dumps(x_ads.SECRET.status(), ensure_ascii=False)
    monkeypatch.delenv(x_ads.ENV_CRED_FILE)
    assert x_ads.ENV_CRED_FILE in x_ads.SECRET.status()["直し方"]


# ---------------- 期間と時間帯 ----------------

def test_期間は7日ずつに分け_日は広告アカウントの時間帯の0時で区切る():
    from datetime import timedelta

    wins = x_ads._windows("2026-11-01", "2026-11-16", timedelta(hours=9))
    assert [(w[0].isoformat(), w[1]) for w in wins] == [("2026-11-01", 7), ("2026-11-08", 7), ("2026-11-15", 2)]
    assert wins[0][2] == "2026-10-31T15:00:00Z" and wins[0][3] == "2026-11-07T15:00:00Z"  # 公式の例（Asia/Tokyo）と同じ形
    assert wins[-1][3] == "2026-11-16T15:00:00Z"  # end_time は含まないので、終わりの翌日の 0 時
    la = x_ads._windows("2026-11-01", "2026-11-01", timedelta(hours=-8))
    assert la[0][2] == "2026-11-01T08:00:00Z"
    india = x_ads._windows("2026-11-01", "2026-11-01", timedelta(hours=5, minutes=30))
    assert india[0][2] == "2026-11-01T00:00:00+0530"


def test_オフセットは今日のものを使う():
    from datetime import datetime, timezone

    summer = datetime(2026, 7, 1, tzinfo=timezone.utc).timestamp()
    winter = datetime(2026, 12, 1, tzinfo=timezone.utc).timestamp()
    assert x_ads._offset("America/Los_Angeles", summer).total_seconds() == -7 * 3600
    assert x_ads._offset("America/Los_Angeles", winter).total_seconds() == -8 * 3600
    with pytest.raises(x_ads.XAdsError, match="時間帯が読めない"):
        x_ads._offset("Not/AZone", winter)


def test_期間と単位と置き場所の誤りは_呼ぶ前に断る(env):
    fake = Fake(routes_for())
    c = client(fake)
    with pytest.raises(ValueError, match="開始日"):
        x_ads.daily(A1, "2026-11-08", "2026-11-07", client=c)
    with pytest.raises(ValueError, match="31 日"):
        x_ads.performance(A1, "2026-10-01", "2026-11-07", client=c)
    with pytest.raises(ValueError, match="level"):
        x_ads.performance(A1, "2026-11-01", "2026-11-07", level="adset", client=c)
    with pytest.raises(ValueError, match="placements"):
        x_ads.performance(A1, "2026-11-01", "2026-11-07", placements="PUBLISHER_NETWORK", client=c)
    assert fake.calls == []
    assert x_ads._check_placements("all") == x_ads.PLACEMENTS and x_ads._check_level("広告グループ") == "line_item"


# ---------------- 中身 ----------------

def test_期間の成果は_引数を公式の形で送り_日本語の列と合計と注記を返す(env):
    camps = [camp("c1", "架空キャンペーン A"), camp("c2", "架空キャンペーン B", status="PAUSED")]
    stats = {("c1", "ENGAGEMENT,BILLING"): eng(1000, 40, 20, 2000), ("c1", "WEB_CONVERSION"): conv(site=3, purchases=1),
             ("c2", "ENGAGEMENT,BILLING"): eng(3000, 60, 50, 3000.4), ("c2", "WEB_CONVERSION"): conv(site=5)}
    fake = Fake(routes_for(camps=camps), stats)
    out = x_ads.performance(A1, "2026-11-01", "2026-11-07", client=client(fake))
    act = [u for u, _ in fake.calls if "active_entities" in u][0]
    assert query(act) == {"entity": "CAMPAIGN", "start_time": "2026-10-31T15:00:00Z", "end_time": "2026-11-07T15:00:00Z"}
    sc = stats_calls(fake)
    assert len(sc) == 2  # 1 つの窓 × 1 つの置き場所 × 成果とそれ以外の 2 回
    q = query(sc[0])
    assert q["entity"] == "CAMPAIGN" and q["entity_ids"] == "c1,c2" and q["granularity"] == "TOTAL"
    assert q["placement"] == "ALL_ON_TWITTER" and q["start_time"] == "2026-10-31T15:00:00Z" and q["end_time"] == "2026-11-07T15:00:00Z"
    assert sorted(query(u)["metric_groups"] for u in sc) == ["ENGAGEMENT,BILLING", "WEB_CONVERSION"]
    assert out["対象アカウント"].startswith(f"X の広告 {A1}") and "Asia/Tokyo" in out["期間"] and "キャンペーン" in out["単位"]
    r = out["行"][0]
    assert r["キャンペーン"] == "架空キャンペーン B" and r["状態"] == "停止"  # 費用の多い順
    assert r["表示"] == 3000 and r["クリック（全部）"] == 60 and r["リンクのクリック"] == 50 and r["費用"] == 3000
    assert r["CTR（%）"] == 2.0 and r["CPC"] == 50 and r["リンクの CPC"] == 60 and r["CPM"] == 1000
    assert r["コンバージョン"] == 5 and r["CPA"] == 600 and r["CVR（%）"] == 10.0 and r["通貨"] == "JPY"
    r2 = out["行"][1]
    assert r2["コンバージョン"] == 4 and r2["購入"] == 1  # カート追加（99）は公式の合計の式に入らない
    assert r2["表示あたりの CVR（%）"] == 0.4
    t = out["合計"]
    assert t["表示"] == 4000 and t["クリック（全部）"] == 100 and t["リンクのクリック"] == 70 and t["費用"] == 5000
    assert t["CTR（%）"] == 2.5 and t["CPC"] == 50 and t["CPM"] == 1250 and t["コンバージョン"] == 9 and t["CPA"] == 556
    for k in ("クリック", "CTR と CPC", "コンバージョン", "CVR", "遅れ", "null", "置き場所", "無いもの", "時間帯"):
        assert k in out["注記"]
    assert "SPOTLIGHT" in out["注記"]["置き場所"]
    assert "全件の CSV" not in out
    lim = out["呼び出しの上限"]
    assert lim["同期の統計を呼んだ回数"] == 2 and "250 回/15 分" in lim["公式の上限"]


def test_長い期間と20を超える対象は_分けて呼ぶ(env):
    camps = [camp(f"c{i:02d}", f"架空 {i}") for i in range(25)]
    stats = {(f"c{i:02d}", "ENGAGEMENT,BILLING"): eng(10, 1, 1, 10) for i in range(25)}
    fake = Fake(routes_for(camps=camps), stats)
    out = x_ads.performance(A1, "2026-11-01", "2026-11-16", client=client(fake))
    sc = stats_calls(fake)
    assert len(sc) == 2 * 3 * 2  # 対象 2 組 × 窓 3 つ × 2 回
    assert all(len(query(u)["entity_ids"].split(",")) <= 20 for u in sc)
    assert {query(u)["start_time"] for u in sc} == {"2026-10-31T15:00:00Z", "2026-11-07T15:00:00Z", "2026-11-14T15:00:00Z"}
    assert out["合計"]["表示"] == 25 * 10 * 3 and out["件数"]["期間の分け方"].startswith("3 回")


def test_置き場所を全部にすると_3つを読んで足す(env):
    stats = {("c1", "ENGAGEMENT,BILLING"): eng(100, 10, 5, 100)}
    fake = Fake(routes_for(camps=[camp("c1", "架空")]), stats)
    out = x_ads.performance(A1, "2026-11-01", "2026-11-07", placements="all", client=client(fake))
    assert sorted({query(u)["placement"] for u in stats_calls(fake)}) == sorted(x_ads.PLACEMENTS)
    assert out["行"][0]["表示"] == 300 and "SPOTLIGHT と TREND も足す" not in out["注記"]["置き場所"]


def test_呼ぶ回数が多すぎるなら_統計を呼ぶ前に断る(env, monkeypatch):
    monkeypatch.setattr(x_ads, "MAX_STATS_CALLS", 5)
    fake = Fake(routes_for(camps=[camp("c1", "架空")]), {("c1", "ENGAGEMENT,BILLING"): eng(1, 1, 1, 1)})
    with pytest.raises(ValueError, match="多すぎる"):
        x_ads.performance(A1, "2026-11-01", "2026-11-21", placements="all", client=client(fake))
    assert stats_calls(fake) == []


def test_日別は_1日ごとの合計とCSVを返す(env):
    m1 = {"impressions": [200, 100], "clicks": [10, 5], "url_clicks": [8, 4], "engagements": [12, 6],
          "billed_charge_local_micro": [100_000_000, 50_000_000]}
    m2 = {"impressions": [600, None], "clicks": [20, None], "url_clicks": [10, None], "engagements": [20, None],
          "billed_charge_local_micro": [300_000_000, None]}
    stats = {("c1", "ENGAGEMENT,BILLING"): m1, ("c2", "ENGAGEMENT,BILLING"): m2,
             ("c1", "WEB_CONVERSION"): {"conversion_site_visits": {"metric": [1, 2]}}}
    fake = Fake(routes_for(camps=[camp("c1", "架空 A"), camp("c2", "架空 B")]), stats)
    out = x_ads.daily(A1, "2026-11-01", "2026-11-02", client=client(fake))
    assert {query(u)["granularity"] for u in stats_calls(fake)} == {"DAY"}
    days = out["日別の合計"]
    assert [d["日付"] for d in days] == ["2026-11-01", "2026-11-02"]
    assert days[0]["費用"] == 400 and days[0]["表示"] == 800 and days[0]["クリック（全部）"] == 30 and days[0]["コンバージョン"] == 1
    assert days[1]["費用"] == 50 and days[1]["コンバージョン"] == 2 and days[1]["CPA"] == 25
    csv_text = open(out["全件の CSV"], encoding="utf-8-sig").read()
    head = csv_text.splitlines()[0]
    assert csv_text.count("\n") == 5 and "日付" in head and "キャンペーン" in head and "CPA" in head and "表示" in head


def test_広告グループと広告の単位は_親の名前を引く(env):
    routes = routes_for(camps=[camp("c1", "架空キャンペーン")])
    routes[f"/12/accounts/{A1}/line_items"] = {"data": [{"id": "li1", "name": "架空グループ", "campaign_id": "c1", "currency": "JPY",
                                                         "entity_status": "ACTIVE", "objective": "WEBSITE_CLICKS"}]}
    routes[f"/12/accounts/{A1}/promoted_tweets"] = {"data": [{"id": "pt1", "line_item_id": "li1", "tweet_id": "880290790664060928",
                                                              "entity_status": "ACTIVE", "deleted": True}]}
    stats = {("pt1", "ENGAGEMENT,BILLING"): eng(10, 1, 1, 5)}
    fake = Fake(routes, stats)
    out = x_ads.performance(A1, "2026-11-01", "2026-11-07", level="広告", client=client(fake))
    r = out["行"][0]
    assert r["キャンペーン"] == "架空キャンペーン" and r["広告グループ"] == "架空グループ" and r["目的"] == "WEBSITE_CLICKS"
    assert r["ポスト ID"] == "880290790664060928" and r["状態"] == "削除"
    assert query(stats_calls(fake)[0])["entity"] == "PROMOTED_TWEET"
    lists = [query(u) for u, _ in fake.calls if "/promoted_tweets" in u or "/line_items" in u]
    assert all(q["with_deleted"] == "true" for q in lists)  # 消した対象の統計も読める（公式の FAQ）


def test_成果のJSONの形が読めなければ_0にせず注記する(env):
    stats = {("c1", "ENGAGEMENT,BILLING"): eng(100, 10, 5, 100), ("c1", "WEB_CONVERSION"): {"conversion_purchases": {"count": 3}}}
    fake = Fake(routes_for(camps=[camp("c1", "架空")]), stats)
    out = x_ads.performance(A1, "2026-11-01", "2026-11-07", client=client(fake))
    assert str(out["合計"]["コンバージョン"]).startswith("足さない") and out["合計"]["CPA"] is None
    assert "成果の形" in out["注記"]


def test_動いた対象が無ければ_統計を呼ばずに配信が無いと返す(env):
    fake = Fake(routes_for(), {}, active=[])
    out = x_ads.performance(A1, "2026-11-01", "2026-11-07", client=client(fake))
    assert str(out["合計"]).startswith("この期間に配信が無い") and stats_calls(fake) == []
    out = x_ads.daily(A1, "2026-11-01", "2026-11-07", client=client(fake))
    assert str(out["日別の合計"]).startswith("まだ無い") and "全件の CSV" not in out


def test_円以外の通貨は_桁をそろえて注記する(env):
    stats = {("c1", "ENGAGEMENT,BILLING"): eng(1000, 10, 10, 12.345678)}
    fake = Fake(routes_for(camps=[camp("c1", "架空", currency="USD")]), stats)
    out = x_ads.performance(A1, "2026-11-01", "2026-11-07", client=client(fake))
    assert out["行"][0]["費用"] == 12.35 and out["行"][0]["通貨"] == "USD" and "USD" in out["注記"]["通貨"]
    assert x_ads._money(1_234_567, "KWD") == 1.235 and x_ads._money(1_500_000_000, "JPY") == 1500


def test_通貨が混じれば_金額を足さない(env):
    stats = {("c1", "ENGAGEMENT,BILLING"): eng(10, 1, 1, 10), ("c2", "ENGAGEMENT,BILLING"): eng(10, 1, 1, 10)}
    fake = Fake(routes_for(camps=[camp("c1", "架空 1"), camp("c2", "架空 2", currency="USD")]), stats)
    out = x_ads.performance(A1, "2026-11-01", "2026-11-07", client=client(fake))
    assert "通貨が混じる" in out["合計"]["注意"]


def test_時間帯の切り替えの日が期間にあれば注記する(env):
    routes = routes_for(camps=[camp("c1", "架空")])
    routes[f"/12/accounts/{A1}"] = account(timezone_switch_at="2026-11-03T15:00:00Z")
    fake = Fake(routes, {("c1", "ENGAGEMENT,BILLING"): eng(1, 1, 1, 1)})
    out = x_ads.performance(A1, "2026-11-01", "2026-11-07", client=client(fake))
    assert "穴があく" in out["注記"]["時間帯の切り替え"]


def test_上限のヘッダーは記録し_残りが0で1分以内に戻るなら待つ(env):
    slept = []
    h = {"x-account-rate-limit-remaining": "0", "x-account-rate-limit-reset": str(int(NOW) + 20),
         "x-rate-limit-limit": "250", "content-type": "application/json"}
    fake = Fake(routes_for(), headers=h)
    c = x_ads.make_client(fetch=fake, sleep=slept.append, now=lambda: NOW, nonce=lambda: "n")
    c.get(f"/12/accounts/{A1}")
    assert slept == [21.0] and c.rate["x-rate-limit-limit"] == 250.0
    h2 = {"x-rate-limit-remaining": "0", "x-rate-limit-reset": str(int(NOW) + 900)}
    c2 = x_ads.make_client(fetch=Fake(routes_for(), headers=h2), sleep=slept.append, now=lambda: NOW, nonce=lambda: "n")
    c2.get(f"/12/accounts/{A1}")
    assert slept == [21.0]  # 15 分も待たない（次に呼んで 429 なら、時刻を返す）


def test_ページはnext_cursorで送る(env):
    def pages(q):
        if q.get("cursor") == "c-2":
            return {"data": [{"id": "fi2", "currency": "USD"}], "next_cursor": None}
        return {"data": [{"id": "fi1", "currency": "JPY"}], "next_cursor": "c-2"}

    routes = routes_for()
    routes[f"/12/accounts/{A1}/funding_instruments"] = pages
    fake = Fake(routes)
    assert x_ads._currencies(client(fake), A1) == ["JPY", "USD"]
    assert query([u for u, _ in fake.calls if "funding" in u][1])["cursor"] == "c-2"


def test_アカウントの一覧は_ID付きの読み取りで役割と通貨を返す(env):
    routes = {**routes_for(A1, roles=("ACCOUNT_ADMIN", "TWEET_COMPOSER")), **routes_for(A2, currency="USD")}
    fake = Fake(routes)
    out = x_ads.list_accounts(client=client(fake))
    rows = {r["ID"]: r for r in out["アカウント"]}
    assert rows[A1]["名前"] == "架空の広告アカウント" and rows[A1]["時間帯"] == "Asia/Tokyo" and rows[A1]["承認の状態"] == "承認"
    assert rows[A1]["通貨"] == "JPY" and "Account administrator" in rows[A1]["役割"]
    assert "Campaign analyst" in rows[A1]["注意"][0]  # 書き込める役割なら、読むだけの役割を勧める
    assert rows[A2]["役割"] == ["Campaign analyst"] and "USD" in rows[A2]["注意"][0]
    assert all(urllib.parse.urlparse(u).path != "/12/accounts" for u, _ in fake.calls)  # ID の無い GET accounts（5 回/15 分）は呼ばない
    assert text_has_no_secret(out)


def test_アカウントの一覧で_読めないアカウントは理由を返す(env):
    fake = Fake(routes_for(A1))
    out = x_ads.list_accounts(client=client(fake))
    rows = {r["ID"]: r for r in out["アカウント"]}
    assert "HTTP 404" in rows[A2]["読めない理由"] and rows[A1]["名前"]


# ---------------- 接続の確かめ ----------------

def test_登録簿に入り_確かめの度合いは未確認と書く():
    c = base.REGISTRY["x"]
    assert c.discover is x_ads.discover and c.check is x_ads.check and c.label == "X の広告"
    assert c.verified.startswith("本物のアカウントでは未確認")
    assert c.tools == ("x_list_accounts", "x_get_performance", "x_get_daily")


def test_checkは_用意が無ければ何が要るかを返し_APIを呼ばない(monkeypatch):
    monkeypatch.delenv(x_ads.ENV_CRED_FILE, raising=False)
    monkeypatch.delenv(x_ads.ENV_ALLOWED, raising=False)
    fake = Fake()
    out = x_ads.check(client=client(fake))
    assert out["段"][0]["結果"] == "まだ" and "まだつないでいない" in out["結論"] and "Ads API Access Form" in out["結論"]
    assert fake.calls == []


def test_checkは_鍵の形が違えば_APIを呼ばずに直すと返す(env):
    write_creds(env / "x_ads.json", consumer_secret=None)
    fake = Fake(routes_for())
    out = x_ads.check(client=client(fake))
    assert out["段"][2]["結果"] == "直す" and "consumer_secret" in out["段"][2]["理由"] and fake.calls == []


def test_checkは_読めればつながったと返す(env):
    fake = Fake({**routes_for(A1), **routes_for(A2)})
    out = x_ads.check(client=client(fake))
    assert out["結論"].startswith("X の広告もつながった")
    assert [s["段"] for s in out["段"]] == ["1. 鍵のファイル", "2. 許可リスト", "3. 鍵のファイルの中身", "4. 許可リストのアカウント"]
    assert {r["ID"] for r in out["段"][3]["読めた"]} == {A1, A2} and text_has_no_secret(out)


def test_checkは_読めなければ直すと返す(env):
    fake = Fake({f"/12/accounts/{A1}": {"errors": [{"code": "UNAUTHORIZED_ACCESS", "message": "x"}], "_status": 401},
                 f"/12/accounts/{A2}": {"errors": [{"code": "ACCOUNT_NOT_FOUND", "message": "x"}], "_status": 403}})
    out = x_ads.check(client=client(fake))
    assert out["段"][3]["結果"] == "直す" and "読めなかった" in out["結論"]
    fake = Fake(routes_for(A1))
    out = x_ads.check(client=client(fake))
    assert out["段"][3]["結果"].startswith("注意") and out["結論"].startswith("X の広告もつながった")


def test_check_connectionにXの段が付く(monkeypatch):
    for c in base.REGISTRY.values():
        if c.secret:
            monkeypatch.delenv(c.secret.env, raising=False)
    monkeypatch.delenv("GOOGLE_ADS_CONFIGURATION_FILE_PATH", raising=False)
    out = tools.check_connection(run=lambda *a: [], accessible=lambda: [])
    part = out["X の広告"]
    assert "結論" in part and part["確かめの度合い"].startswith("本物のアカウントでは未確認")


def test_discoverは_共通の端末の一覧の形で返す(env):
    fake = Fake({"/12/accounts": {"data": [account(A1)["data"], account(OTHER, name="架空 2", approval_status="UNDER_REVIEW")["data"]],
                                  "next_cursor": None}})
    rows = x_ads.discover(client=client(fake))
    assert rows[0] == {"ID": A1, "表示 ID": A1, "名前": "架空の広告アカウント", "通貨": "-", "状態": "有効"}
    assert rows[1]["状態"] == "承認の状態 UNDER_REVIEW"
    assert query(fake.calls[0][0]) == {"count": "1000"}


def test_端末のcheckで_許可リストの1行を作る(env, monkeypatch, capsys):
    fake = Fake({"/12/accounts": {"data": [account(A1)["data"], account(OTHER, name="架空 2")["data"]], "next_cursor": None}})
    res = connect.cmd_check_media(argparse.Namespace(media="x", allow_pipe=True), client=client(fake), ask=lambda _: "2")
    assert res["line"] == f"{x_ads.ENV_ALLOWED}={OTHER}"
    shown = capsys.readouterr().out
    assert "AI に貼らない" in shown and not any(x in shown for x in SECRETS)
    monkeypatch.delenv(x_ads.ENV_CRED_FILE)
    assert connect.cmd_check_media(argparse.Namespace(media="x", allow_pipe=True), client=client(fake), ask=lambda _: "1") is None
    assert "Ads API" in capsys.readouterr().out


# ---------------- OAuth 2.0（Bearer・ads.read・更新） ----------------

O2_AT, O2_RT = "fakeO2AccessTokenShouldNeverAppear111", "fakeO2RefreshTokenShouldNeverAppear222"
O2_CID, O2_CS = "fakeO2ClientId333", "fakeO2ClientSecretShouldNeverAppear444"
NEW_AT, NEW_RT = "fakeO2NewAccessTokenShouldNeverAppear555", "fakeO2NewRefreshTokenShouldNeverAppear666"
O2_SECRETS = (O2_AT, O2_RT, O2_CS, NEW_AT, NEW_RT)


def write_o2(path, **over):
    data = {"access_token": O2_AT, "refresh_token": O2_RT, "client_id": O2_CID, "scope": "ads.read offline.access",
            "expires_at": int(NOW + 3600), "メモ": "本人のメモ（書き換えない）"}
    data.update(over)
    path.write_text(json.dumps({k: v for k, v in data.items() if v is not None}, ensure_ascii=False), encoding="utf-8")
    os.chmod(path, 0o600)


class FakeToken:
    """トークンの発行の口（POST）の模擬。送った URL・ヘッダー・本文を記録し、決めた応答を返す。"""

    def __init__(self, status=200, body=None):
        self.status = status
        self.body = body if body is not None else {"token_type": "bearer", "expires_in": 7200, "access_token": NEW_AT,
                                                   "scope": "ads.read offline.access", "refresh_token": NEW_RT}
        self.calls = []

    def __call__(self, url, headers, body):
        self.calls.append((url, dict(headers), dict(urllib.parse.parse_qsl(body.decode()))))
        return self.status, {}, json.dumps(self.body).encode()


def o2_client(fake, token=None):
    return x_ads.make_client(fetch=fake, sleep=lambda s: None, now=lambda: NOW, nonce=lambda: "fixednonce",
                             token_send=token or FakeToken())


def no_o2_secret(obj):
    s = json.dumps(obj, ensure_ascii=False) if not isinstance(obj, str) else obj
    return not any(x in s for x in O2_SECRETS)


def test_OAuth2の鍵のファイルを見分けて読み_中身はreprに出さない(env):
    f = env / "x_ads.json"
    write_o2(f)
    creds = x_ads.read_credentials()
    assert isinstance(creds, x_ads.OAuth2Credentials)
    assert creds.scope == ("ads.read", "offline.access") and creds.can_refresh() and creds.expires_at == NOW + 3600
    assert no_o2_secret(repr(creds))
    write_o2(f, refresh_token=None, client_id=None, scope=["ads.read"], expires_at=None)
    creds = x_ads.read_credentials()
    assert not creds.can_refresh() and creds.scope == ("ads.read",) and creds.expires_at is None
    write_o2(f, access_token=None, refresh_token=None)
    with pytest.raises(x_ads.XAdsError, match="access_token が無い") as ei:
        x_ads.read_credentials()
    assert no_o2_secret(str(ei.value))
    write_o2(f, access_token="has space")
    with pytest.raises(x_ads.XAdsError, match="空白"):
        x_ads.read_credentials()
    write_o2(f, expires_at="あした")
    with pytest.raises(x_ads.XAdsError, match="expires_at"):
        x_ads.read_credentials()
    # 1.0a の項目が 1 つでもあれば 1.0a とみて、足りない項目を返す（OAuth 2.0 と取り違えない）
    write_o2(f, consumer_key=CK)
    with pytest.raises(x_ads.XAdsError, match="consumer_secret"):
        x_ads.read_credentials()


def test_OAuth2ではBearerをヘッダーだけで送り_署名もURLの鍵も付けない(env):
    write_o2(env / "x_ads.json")
    fake = Fake(routes_for())
    token = FakeToken()
    out = x_ads.list_accounts(client=o2_client(fake, token))
    assert out["アカウント"][0]["ID"] == A1 and token.calls == []  # 期限の内なので作り直さない
    for url, headers in fake.calls:
        assert headers["Authorization"] == f"Bearer {O2_AT}" and "oauth_signature" not in headers["Authorization"]
        assert O2_AT not in url and "oauth_" not in url and url.startswith("https://ads-api.x.com/12/")
    assert no_o2_secret(out)


def test_OAuth2の期限が近ければ_決まったURLだけに更新のPOSTを送り_鍵のファイルの決まった項目だけ書き換える(env):
    f = env / "x_ads.json"
    write_o2(f, expires_at=int(NOW + 60), client_secret=O2_CS)  # 5 分を切っている
    fake = Fake(routes_for())
    token = FakeToken()
    x_ads.list_accounts(client=o2_client(fake, token))
    assert len(token.calls) == 1
    url, headers, form = token.calls[0]
    assert url == x_ads.TOKEN_URL == "https://api.x.com/2/oauth2/token"
    assert form == {"grant_type": "refresh_token", "refresh_token": O2_RT, "client_id": O2_CID}
    assert headers["Content-Type"] == "application/x-www-form-urlencoded"
    import base64 as b64
    assert headers["Authorization"] == "Basic " + b64.b64encode(f"{O2_CID}:{O2_CS}".encode()).decode()  # confidential のアプリ
    assert all(h["Authorization"] == f"Bearer {NEW_AT}" for _, h in fake.calls)
    saved = json.loads(f.read_text(encoding="utf-8"))
    assert saved["access_token"] == NEW_AT and saved["refresh_token"] == NEW_RT  # 1 回限りなので新しいものを保存する
    assert saved["expires_at"] == int(NOW + 7200) and saved["scope"] == "ads.read offline.access"
    assert saved["メモ"] == "本人のメモ（書き換えない）" and saved["client_id"] == O2_CID and saved["client_secret"] == O2_CS
    assert oct(os.stat(f).st_mode & 0o777) == "0o600"
    assert not [p for p in env.iterdir() if p.name.startswith(".ochinana-ads-")]  # 一時ファイルを残さない


def test_publicのアプリはBasicを付けず_本文のclient_idだけで更新する(env):
    write_o2(env / "x_ads.json", expires_at=int(NOW - 1))
    token = FakeToken()
    x_ads.list_accounts(client=o2_client(Fake(routes_for()), token))
    _, headers, form = token.calls[0]
    assert "Authorization" not in headers and form["client_id"] == O2_CID


def test_OAuth2で401なら_1回だけ作り直して呼び直す(env):
    write_o2(env / "x_ads.json", expires_at=None)  # 期限が分からないときは、401 で作り直す
    seen = []

    def fetch(url, headers):
        seen.append(headers["Authorization"])
        if headers["Authorization"] == f"Bearer {O2_AT}":
            return 401, {}, json.dumps({"errors": [{"code": "UNAUTHORIZED_ACCESS", "message": "x"}]}).encode()
        return 200, {}, json.dumps(account(A1)).encode()

    token = FakeToken()
    c = o2_client(fetch, token)
    assert c.get(f"/12/accounts/{A1}")["data"]["id"] == A1
    assert seen == [f"Bearer {O2_AT}", f"Bearer {NEW_AT}"] and len(token.calls) == 1


def test_OAuth2で作り直しても401なら_読める文と直し方を返し_鍵を出さない(env):
    write_o2(env / "x_ads.json", expires_at=None)

    def fetch(url, headers):
        return 401, {}, json.dumps({"errors": [{"code": "UNAUTHORIZED_ACCESS", "message": f"bad {headers['Authorization']}"}]}).encode()

    token = FakeToken()
    with pytest.raises(x_ads.XAdsError) as ei:
        o2_client(fetch, token).get(f"/12/accounts/{A1}")
    msg = str(ei.value)
    assert "2 時間" in msg and no_o2_secret(msg) and len(token.calls) == 1


def test_更新トークンが使えなければ_鍵を出さずに取り直し方を返す(env):
    f = env / "x_ads.json"
    write_o2(f, expires_at=int(NOW - 1))
    token = FakeToken(400, {"error": "invalid_request", "error_description": f"Value passed for the token was invalid {O2_RT}"})
    fake = Fake(routes_for())
    with pytest.raises(x_ads.XAdsError) as ei:
        o2_client(fake, token).get(f"/12/accounts/{A1}")
    msg = str(ei.value)
    assert "1 回限り" in msg and "offline.access" in msg and no_o2_secret(msg)
    assert fake.calls == [] and json.loads(f.read_text(encoding="utf-8"))["refresh_token"] == O2_RT  # 失敗では書き換えない


def test_作り直せない鍵で期限が切れていれば_APIを呼ばずに直し方を返す(env):
    write_o2(env / "x_ads.json", expires_at=int(NOW - 1), refresh_token=None)
    fake, token = Fake(routes_for()), FakeToken()
    with pytest.raises(x_ads.XAdsError, match="offline.access"):
        o2_client(fake, token).get(f"/12/accounts/{A1}")
    assert fake.calls == [] and token.calls == []


def test_トークンの発行の口は_決まったURLのほかへは送らない(env, monkeypatch):
    sent = []
    monkeypatch.setattr(x_ads.urllib.request, "urlopen", lambda req, timeout=None: sent.append(req.full_url))
    for bad in ("https://ads-api.x.com/12/accounts", "https://api.x.com/2/oauth2/token?x=1", "http://api.x.com/2/oauth2/token",
                "https://api.x.com/2/oauth2/revoke", "https://api.x.com.example/2/oauth2/token"):
        with pytest.raises(ValueError, match="POST を送ってよい URL ではない"):
            x_ads.guard_token_url(bad)
        with pytest.raises(ValueError):
            x_ads._post_token(bad, {}, b"")
    assert sent == []
    x_ads.guard_token_url(x_ads.TOKEN_URL)
    names = [n for n, _ in inspect.getmembers(x_ads.XAdsClient, inspect.isfunction)]
    assert not [n for n in names if n.lower().startswith(("post", "put", "patch", "delete"))]
    assert "guard_token_url(TOKEN_URL)" in inspect.getsource(x_ads.XAdsClient._refresh)


class FakeRes:
    def __init__(self, status, body):
        self.status, self.headers, self._body = status, {"Content-Type": "application/json"}, body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_既定の送り口は_本文だけで決まったURLへPOSTし_APIはGETのまま(env, monkeypatch):
    """本物の送り口（_post_token）を、urlopen だけ差し替えて通す。POST は TOKEN_URL への 1 回だけで、値は本文に入る。"""
    f = env / "x_ads.json"
    write_o2(f, expires_at=int(NOW - 1))
    sent = []

    def fake_urlopen(req, timeout=None):
        sent.append((req.get_method(), req.full_url, dict(req.header_items()), req.data))
        return FakeRes(200, json.dumps({"token_type": "bearer", "expires_in": 7200, "access_token": NEW_AT,
                                        "scope": "ads.read offline.access", "refresh_token": NEW_RT}).encode())

    monkeypatch.setattr(x_ads.urllib.request, "urlopen", fake_urlopen)
    fake = Fake(routes_for())
    c = x_ads.make_client(fetch=fake, sleep=lambda s: None, now=lambda: NOW, nonce=lambda: "fixednonce")
    assert c.token_send is x_ads._post_token
    x_ads.list_accounts(client=c)
    assert len(sent) == 1
    method, url, headers, body = sent[0]
    assert method == "POST" and url == x_ads.TOKEN_URL and "?" not in url
    assert dict(urllib.parse.parse_qsl(body.decode())) == {"grant_type": "refresh_token", "refresh_token": O2_RT,
                                                          "client_id": O2_CID}
    assert all(u.startswith("https://ads-api.x.com/12/") and O2_RT not in u and NEW_AT not in u for u, _ in fake.calls)
    assert json.loads(f.read_text(encoding="utf-8"))["refresh_token"] == NEW_RT
    assert oct(os.stat(f).st_mode & 0o777) == "0o600"


def test_既定の送り口のHTTPの誤りも_鍵を出さずに直し方を返す(env, monkeypatch):
    import io
    import urllib.error

    f = env / "x_ads.json"
    write_o2(f, expires_at=int(NOW - 1))
    before = f.read_text(encoding="utf-8")
    body = json.dumps({"error": "invalid_request", "error_description": f"Value passed for the token was invalid {O2_RT}"}).encode()

    def fake_urlopen(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, io.BytesIO(body))

    monkeypatch.setattr(x_ads.urllib.request, "urlopen", fake_urlopen)
    fake = Fake(routes_for())
    c = x_ads.make_client(fetch=fake, sleep=lambda s: None, now=lambda: NOW, nonce=lambda: "fixednonce")
    with pytest.raises(x_ads.XAdsError) as ei:
        c.get(f"/12/accounts/{A1}")
    msg = str(ei.value)
    assert "HTTP 400" in msg and "1 回限り" in msg and no_o2_secret(msg)
    assert fake.calls == [] and f.read_text(encoding="utf-8") == before  # 失敗では書き換えない

    def broken(req, timeout=None):
        raise OSError(f"connection reset {O2_RT}")

    monkeypatch.setattr(x_ads.urllib.request, "urlopen", broken)
    with pytest.raises(x_ads.XAdsError, match="つながらなかった（OSError）") as ei:
        x_ads.make_client(fetch=fake, sleep=lambda s: None, now=lambda: NOW, nonce=lambda: "fixednonce").get(f"/12/accounts/{A1}")
    assert no_o2_secret(str(ei.value))


def test_鍵のファイルの書き換えは_決まった項目だけ(env):
    write_o2(env / "x_ads.json")
    with pytest.raises(ValueError, match="書き換えてよい項目ではない"):
        x_ads.save_tokens({"client_id": "other"})


def test_checkは_OAuth1なら読むだけの区分が無いと注記し_OAuth2のads_readを勧める(env):
    fake = Fake({**routes_for(A1), **routes_for(A2)})
    out = x_ads.check(client=client(fake))
    step = out["段"][2]
    assert step["方式"] == "OAuth 1.0a" and step["結果"] == "よい"
    notes = " ".join(step["注記"])
    assert "読むだけの区分が無い" in notes and "ads.read" in notes and "2027-01-31" in notes


def test_checkは_OAuth2ならスコープを見せ_ads_readだけなら読むだけと書く(env):
    f = env / "x_ads.json"
    write_o2(f)
    out = x_ads.check(client=o2_client(Fake({**routes_for(A1), **routes_for(A2)})))
    step = out["段"][2]
    assert step["方式"].startswith("OAuth 2.0") and step["スコープ"] == "ads.read offline.access" and step["結果"] == "よい"
    assert any("鍵の側でも読むだけ" in n for n in step["注記"]) and out["結論"].startswith("X の広告もつながった")
    assert no_o2_secret(out)
    write_o2(f, scope="ads.read ads.write offline.access")
    step = x_ads.check(client=o2_client(Fake({**routes_for(A1), **routes_for(A2)})))["段"][2]
    assert step["結果"].startswith("注意") and any("ads.write がある" in n for n in step["注記"])
    write_o2(f, scope="tweet.read users.read")
    step = x_ads.check(client=o2_client(Fake({**routes_for(A1), **routes_for(A2)})))["段"][2]
    assert step["結果"] == "直す" and any("ads.read が無い" in n for n in step["注記"])
    assert any("offline.access が無い" in n for n in step["注記"])


def test_checkは_スコープが分からなくても_作り直しでXが返したスコープを見せる(env):
    write_o2(env / "x_ads.json", scope=None, expires_at=int(NOW - 1))
    out = x_ads.check(client=o2_client(Fake({**routes_for(A1), **routes_for(A2)})))
    step = out["段"][2]
    assert step["スコープ"] == "ads.read offline.access" and "アクセストークンの期限（UTC）" in step and no_o2_secret(out)
