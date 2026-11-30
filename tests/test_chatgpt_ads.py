"""ChatGPT の広告を読む部品（connectors/chatgpt.py）。本物の API にはつながず、模擬の応答で確かめる。ID・名前は架空。"""
import argparse
import inspect
import json
import os
import urllib.parse

import pytest

from ochinana_ads import connect, tools
from ochinana_ads.connectors import base, chatgpt

KEY = "sk-ads-fakeKeyValueShouldNeverAppear0123456789"
A1, A2, OTHER = "adacct_fake111", "adacct_fake222", "adacct_fake999"


@pytest.fixture()
def env(tmp_path, monkeypatch):
    f = tmp_path / "chatgpt_ads.key"
    f.write_text(KEY + "\n", encoding="utf-8")
    os.chmod(f, 0o600)
    monkeypatch.setenv(chatgpt.ENV_KEY_FILE, str(f))
    monkeypatch.setenv(chatgpt.ENV_ALLOWED, f"{A1}, {A2}")
    monkeypatch.setenv("OCHINANA_ADS_OUT_DIR", str(tmp_path / "out"))
    return tmp_path


def account(aid=A1, **kw):
    a = {"id": aid, "name": "架空の法人", "account_name": "架空の広告アカウント", "url": "https://example.com", "preview_url": None,
         "status": "active", "timezone": "Asia/Tokyo", "currency_code": "JPY", "review": {"status": "approved"}}
    a.update(kw)
    return a


class Fake:
    """GET の記録と、決めた応答を返す。道（path）ごとに応答を決め、after の値でページを分ける。"""

    def __init__(self, routes, headers=None):
        self.routes, self.calls, self.headers = routes, [], headers or {}

    def __call__(self, url, headers):
        self.calls.append((url, dict(headers)))
        u = urllib.parse.urlparse(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        resp = self.routes.get(u.path.replace("/v1", "", 1))
        if isinstance(resp, dict) and "_pages" in resp:
            resp = resp["_pages"].get(q.get("after"))
        if resp is None:
            return 404, {}, json.dumps({"error": {"message": "not found", "type": "invalid_request_error"}}).encode()
        body = {k: v for k, v in resp.items() if k != "_status"}
        return resp.get("_status", 200), self.headers, json.dumps(body).encode()


def client(routes, headers=None):
    fake = Fake(routes, headers)
    return chatgpt.make_client(fetch=fake, sleep=lambda s: None), fake


def ins(**kw):
    r = {"id": "start=1:end=2:entity_id=cmpn_fake1", "campaign_id": "cmpn_fake1", "campaign_name": "架空キャンペーン A",
         "campaign_status": "active", "impressions": 1000, "clicks": 40, "spend": 2000.0, "ctr": 0.04, "cpc": 50.0, "cpm": 2000.0,
         "conversions": 4, "cpa": 500.0, "post_click_cvr": 0.075, "order_created_attributed_sales": 8000.0,
         "order_created_attributed_sales_currency": "JPY", "order_created_roas": 4.0}
    r.update(kw)
    return r


def page(rows, has_more=False, last_id=None):
    return {"object": "list", "data": rows, "count": len(rows), "first_id": rows[0]["id"] if rows else None,
            "last_id": last_id if last_id is not None else (rows[-1]["id"] if rows else None), "has_more": has_more}


def query(url):
    return urllib.parse.parse_qs(urllib.parse.urlparse(url).query)


# ---------------- 守り ----------------

def test_呼ぶのはGETだけで_書き込みの呼び方がコードに無い():
    src = inspect.getsource(chatgpt)
    assert "urlopen(" not in src and "method=" not in src  # 外へ出る口は共通の口（base.http_get）の GET だけ
    assert chatgpt.http_get is base.http_get
    names = [n for n, _ in inspect.getmembers(chatgpt.ChatGPTClient, inspect.isfunction)]
    assert not [n for n in names if n.lower().startswith(("post", "put", "patch", "delete"))]
    assert issubclass(chatgpt.ChatGPTClient, base.GetClient)


def test_呼んでよい道は3つだけで_ほかの道は組み立てる前に断る(env):
    c, fake = client({})
    for ok in ("/ad_account", "/ad_accounts", "/ad_account/insights"):
        assert c.url(ok).startswith("https://api.ads.openai.com/v1/")
    for bad in ("/ad_account/pause", "/campaigns", "/campaigns/cmpn_1/pause", "/api_keys", "/conversions/insights",
                "/ad_account/insights/../pause", "/upload"):
        with pytest.raises(ValueError, match="呼ぶ先の形"):
            c.get(bad)
    assert fake.calls == []


def test_許可リストに無いIDは_APIを呼ぶ前に断る(env):
    c, fake = client({"/ad_account": account()})
    with pytest.raises(ValueError, match="許可リストに無い"):
        chatgpt.performance(OTHER, "2026-11-01", "2026-11-07", client=c)
    with pytest.raises(ValueError, match="許可リストに無い"):
        chatgpt.daily(OTHER, "2026-11-01", "2026-11-07", client=c)
    with pytest.raises(ValueError, match="adacct_"):
        chatgpt.performance("123", "2026-11-01", "2026-11-07", client=c)
    assert fake.calls == []
    assert chatgpt.ALLOW.ids() == (A1, A2)


def test_許可リストが空なら_用意の仕方を返す(env, monkeypatch):
    monkeypatch.setenv(chatgpt.ENV_ALLOWED, "")
    c, fake = client({})
    with pytest.raises(ValueError, match="connect check --media chatgpt"):
        chatgpt.performance(A1, "2026-11-01", "2026-11-07", client=c)
    with pytest.raises(ValueError, match="connect check --media chatgpt"):
        chatgpt.list_accounts(client=c)
    assert fake.calls == []


def test_キーが別の広告アカウントのものなら_Insightsを呼ばずに断る(env):
    c, fake = client({"/ad_account": account(A2), "/ad_account/insights": page([ins()])})
    with pytest.raises(chatgpt.ChatGPTError, match="別の広告アカウント") as ei:
        chatgpt.performance(A1, "2026-11-01", "2026-11-07", client=c)
    assert A2 in str(ei.value)  # 許可リストにあるアカウントなら ID を出す
    assert all("/insights" not in u for u, _ in fake.calls)
    c, _ = client({"/ad_account": account(OTHER)})
    with pytest.raises(chatgpt.ChatGPTError) as ei:
        chatgpt.daily(A1, "2026-11-01", "2026-11-07", client=c)
    assert OTHER not in str(ei.value) and "ID は出さない" in str(ei.value)  # 許可リストの外の ID は出さない


def test_鍵はヘッダーだけで送り_URLにも返り値にもCSVにも出ない(env):
    rows = [ins(id=f"r{i}", campaign_name=f"架空 {i}", spend=100 + i) for i in range(25)]
    c, fake = client({"/ad_account": account(), "/ad_account/insights": page(rows)})
    out = chatgpt.performance(A1, "2026-11-01", "2026-11-07", top_n=5, client=c)
    for url, headers in fake.calls:
        assert headers["Authorization"] == f"Bearer {KEY}"
        assert KEY not in url and "api_key" not in url and "token" not in url
    assert TEXT_HAS_NO_KEY(out)
    csv_text = open(out["全件の CSV"], encoding="utf-8-sig").read()
    assert KEY not in csv_text and "架空 24" in csv_text


def TEXT_HAS_NO_KEY(obj):
    return KEY not in json.dumps(obj, ensure_ascii=False)


def test_鍵をURLに付ける呼び方は断る(env):
    c, fake = client({})
    for k in ("api_key", "access_token", "token", "key[]"):
        with pytest.raises(ValueError, match="URL に付けない"):
            c.get("/ad_account", {k: "x"})
    assert fake.calls == []


def test_APIのエラーの文に鍵が混じっても_出さない(env):
    c, _ = client({"/ad_account": {"error": {"message": f"Invalid API key {KEY}", "type": "invalid_request_error"}, "_status": 401}})
    with pytest.raises(chatgpt.ChatGPTError) as ei:
        chatgpt.performance(A1, "2026-11-01", "2026-11-07", client=c)
    text = str(ei.value)
    assert KEY not in text and "[鍵]" in text and "HTTP 401" in text and "Advertiser API キー" in text


def test_エラーの本文の形が違っても_読める文にする(env):
    # 本文の形は公式に記載が無い（未確認）ので、message・detail の平らな形でも読む
    c, _ = client({"/ad_account": {"detail": "rate limited", "_status": 429}})
    with pytest.raises(chatgpt.ChatGPTError) as ei:
        chatgpt.performance(A1, "2026-11-01", "2026-11-07", client=c)
    assert "HTTP 429" in str(ei.value) and "rate limited" in str(ei.value) and "600 回/分" in str(ei.value)
    c, _ = client({"/ad_account": {"error": "server busy", "_status": 503}})
    with pytest.raises(chatgpt.ChatGPTError, match="一時的な失敗"):
        chatgpt.performance(A1, "2026-11-01", "2026-11-07", client=c)


def test_成功の応答のerrorがnullなら_エラーと取り違えない(env):
    c, _ = client({"/ad_account": account(error=None), "/ad_account/insights": page([ins()])})
    out = chatgpt.performance(A1, "2026-11-01", "2026-11-07", client=c)
    assert out["行"][0]["表示"] == 1000


def test_通信の失敗の文にも鍵を出さない(env):
    def boom(url, headers):
        raise OSError(f"failed with {headers['Authorization']}")

    with pytest.raises(chatgpt.ChatGPTError) as ei:
        chatgpt.make_client(fetch=boom).get("/ad_account")
    assert KEY not in str(ei.value) and ei.value.__cause__ is None


def test_鍵のファイルの確かめは中身を開かない(env, monkeypatch):
    st = chatgpt.SECRET.status()
    assert st["ファイル"] == "ある" and KEY not in json.dumps(st, ensure_ascii=False)
    os.chmod(os.environ[chatgpt.ENV_KEY_FILE], 0o644)
    assert "chmod 600" in json.dumps(chatgpt.SECRET.status(), ensure_ascii=False)
    monkeypatch.delenv(chatgpt.ENV_KEY_FILE)
    assert chatgpt.ENV_KEY_FILE in chatgpt.SECRET.status()["直し方"]


# ---------------- 中身 ----------------

def test_期間の成果は_引数を明示して送り_日本語の列と合計と注記を返す(env):
    rows = [ins(), ins(id="r2", campaign_id="cmpn_fake2", campaign_name="架空キャンペーン B", impressions=3000, clicks=60, spend=3000.0,
                   ctr=0.02, cpc=50.0, cpm=1000.0, conversions=6, cpa=500.0, order_created_attributed_sales=6000.0, order_created_roas=2.0)]
    c, fake = client({"/ad_account": account(), "/ad_account/insights": page(rows)})
    out = chatgpt.performance(A1, "2026-11-01", "2026-11-07", client=c)
    url = [u for u, _ in fake.calls if "/insights" in u][0]
    q = query(url)
    assert q["aggregation_level"] == ["campaign"] and q["time_granularity"] == ["none"] and q["limit"] == ["2000"]
    assert json.loads(q["time_ranges[]"][0]) == {"type": "date_range", "since": "2026-11-01", "until": "2026-11-07"}
    assert {"impressions", "clicks", "spend", "ctr", "conversions", "cpa", "campaign_name"} <= set(q["fields[]"])
    assert "readable_time" not in q["fields[]"]
    assert q["attribution_window_days"] == ["30"] and q["view_through_attribution_window_days"] == ["1"]
    assert q["attribution_time_basis"] == ["ad_event_time"]
    assert out["対象アカウント"] == f"ChatGPT の広告 {A1}" and "Asia/Tokyo" in out["期間"] and "キャンペーン" in out["単位"]
    r = out["行"][0]
    assert r["キャンペーン"] == "架空キャンペーン B"  # 費用の多い順
    assert r["表示"] == 3000 and r["クリック"] == 60 and r["CTR（%）"] == 2.0 and r["費用"] == 3000 and r["成果"] == 6
    assert r["成果の単価"] == 500 and r["ROAS（購入）"] == 2.0 and r["状態"] == "有効" and r["通貨"] == "JPY"
    assert out["行"][1]["クリック後 CVR（%）"] == 7.5
    t = out["合計"]
    assert t["表示"] == 4000 and t["クリック"] == 100 and t["費用"] == 5000 and t["CTR（%）"] == 2.5 and t["CPC"] == 50
    assert t["CPM"] == 1250 and t["成果"] == 10 and t["成果の単価"] == 500 and t["売上（購入）"] == 14000 and t["ROAS（購入）"] == 2.8
    for k in ("窓と基準", "成果", "Google との違い", "遅れ", "金額", "無いもの"):
        assert k in out["注記"]
    assert "全件の CSV" not in out
    assert out["呼び出しの上限"]["呼んだ回数"] == 2


def test_窓と基準と単位は引数で変えられ_誤りは呼ぶ前に断る(env):
    c, fake = client({"/ad_account": account(), "/ad_account/insights": page([ins(ad_group_name="架空グループ", ad_group_status="paused")])})
    out = chatgpt.performance(A1, "2026-11-01", "2026-11-07", level="ad_group", click_window_days=7, view_through_days=0,
                              time_basis="conversion_time", client=c)
    q = query([u for u, _ in fake.calls if "/insights" in u][0])
    assert q["aggregation_level"] == ["ad_group"] and q["view_through_attribution_window_days"] == ["0"]
    assert q["attribution_window_days"] == ["7"] and q["attribution_time_basis"] == ["conversion_time"]
    assert "ad_group_name" in q["fields[]"] and "ad_group_status" in q["fields[]"]
    assert out["行"][0]["広告グループ"] == "架空グループ" and out["行"][0]["状態"] == "停止"
    assert "ビューは入れない" in out["注記"]["窓と基準"]
    n = len(fake.calls)
    for kw, msg in ((dict(level="adset"), "level"), (dict(click_window_days=28), "click_window_days"),
                    (dict(view_through_days=7), "view_through_days"), (dict(time_basis="click_time"), "time_basis")):
        with pytest.raises(ValueError, match=msg):
            chatgpt.performance(A1, "2026-11-01", "2026-11-07", client=c, **kw)
    with pytest.raises(ValueError, match="開始日"):
        chatgpt.daily(A1, "2026-11-08", "2026-11-07", client=c)
    with pytest.raises(ValueError, match="365 日"):
        chatgpt.daily(A1, "2025-01-01", "2026-11-07", client=c)
    assert len(fake.calls) == n


def test_日別は_1日ごとの合計とCSVを返す(env):
    rows = [ins(id=f"d{i}", readable_time=d, campaign_name=n, spend=s, impressions=i_, clicks=k, conversions=cv)
            for i, (d, n, s, i_, k, cv) in enumerate([("2026-11-01", "架空 A", 100.0, 200, 10, 1), ("2026-11-01", "架空 B", 300.0, 600, 20, 0),
                                                      ("2026-11-02", "架空 A", 50.0, 100, 5, 2)])]
    c, fake = client({"/ad_account": account(), "/ad_account/insights": page(rows)})
    out = chatgpt.daily(A1, "2026-11-01", "2026-11-02", level="ad", client=c)
    q = query([u for u, _ in fake.calls if "/insights" in u][0])
    assert q["time_granularity"] == ["daily"] and q["aggregation_level"] == ["ad"] and "readable_time" in q["fields[]"]
    assert {"ad_name", "ad_status", "ad_group_name"} <= set(q["fields[]"])
    days = out["日別の合計"]
    assert [d["日付"] for d in days] == ["2026-11-01", "2026-11-02"]
    assert days[0]["費用"] == 400 and days[0]["表示"] == 800 and days[0]["クリック"] == 30 and days[0]["成果"] == 1
    assert days[0]["成果の単価"] == 400 and days[1]["成果"] == 2
    csv_text = open(out["全件の CSV"], encoding="utf-8-sig").read()
    head = csv_text.splitlines()[0]
    assert csv_text.count("\n") == 4 and "日付" in head and "広告" in head and "成果の単価" in head


def test_ページはhas_moreとlast_idで送る(env):
    p1 = page([ins(id="p1", campaign_name="架空 1")], has_more=True, last_id="CUR1")
    p2 = page([ins(id="p2", campaign_name="架空 2")])
    c, fake = client({"/ad_account": account(), "/ad_account/insights": {"_pages": {None: p1, "CUR1": p2}}})
    out = chatgpt.performance(A1, "2026-11-01", "2026-11-07", client=c)
    assert {r["キャンペーン"] for r in out["行"]} == {"架空 1", "架空 2"}
    urls = [u for u, _ in fake.calls if "/insights" in u]
    assert len(urls) == 2 and query(urls[1])["after"] == ["CUR1"]


def test_ページが多すぎれば止める(env, monkeypatch):
    monkeypatch.setattr(chatgpt, "MAX_PAGES", 3)
    loop = page([ins()], has_more=True, last_id="SAME")
    c, _ = client({"/ad_account": account(), "/ad_account/insights": {"_pages": {None: loop, "SAME": loop}}})
    with pytest.raises(chatgpt.ChatGPTError, match="3 ページで止めた"):
        chatgpt.performance(A1, "2026-11-01", "2026-11-07", client=c)


def test_売上やnullの混じる行は_足さないか空にする(env):
    rows = [ins(), ins(id="r2", campaign_name="架空 C", order_created_attributed_sales=None, order_created_roas=None, cpa=None,
                       conversions=0, post_click_cvr=None)]
    c, _ = client({"/ad_account": account(), "/ad_account/insights": page(rows)})
    out = chatgpt.performance(A1, "2026-11-01", "2026-11-07", client=c)
    r = [x for x in out["行"] if x["キャンペーン"] == "架空 C"][0]
    assert r["成果の単価"] is None and r["売上（購入）"] is None and r["クリック後 CVR（%）"] is None
    assert str(out["合計"]["売上（購入）"]).startswith("足さない")


def test_行が0件なら_配信が無いと返す(env):
    c, _ = client({"/ad_account": account(), "/ad_account/insights": page([])})
    out = chatgpt.performance(A1, "2026-11-01", "2026-11-07", client=c)
    assert out["合計"] == "この期間に配信が無い" and "JPY" in out["単位"]
    out = chatgpt.daily(A1, "2026-11-01", "2026-11-07", client=c)
    assert str(out["日別の合計"]).startswith("まだ無い") and "全件の CSV" not in out


def test_円以外のアカウントは注記する(env):
    c, _ = client({"/ad_account": account(currency_code="USD", timezone="America/New_York"),
                   "/ad_account/insights": page([ins(spend=12.345, order_created_attributed_sales_currency="USD")])})
    out = chatgpt.performance(A1, "2026-11-01", "2026-11-07", client=c)
    assert "USD" in out["注記"]["通貨"] and out["行"][0]["費用"] == 12.35 and "America/New_York" in out["期間"]


def test_上限のヘッダーは見えたら記録するだけで待たない(env):
    slept = []
    fake = Fake({"/ad_account": account(), "/ad_account/insights": page([ins()])},
                headers={"x-ratelimit-remaining-requests": "590", "retry-after": "abc", "content-type": "application/json"})
    c = chatgpt.make_client(fetch=fake, sleep=slept.append)
    out = chatgpt.performance(A1, "2026-11-01", "2026-11-07", client=c)
    lim = out["呼び出しの上限"]
    assert lim["見えた上限のヘッダー"] == {"x-ratelimit-remaining-requests": 590.0} and slept == []
    assert "600 回/分" in lim["公式の上限"]


def test_アカウントの一覧は_キーの広告アカウントを1回だけ読む(env):
    c, fake = client({"/ad_account": account(account_integrity_review={"review": {"status": "in_review"}})})
    out = chatgpt.list_accounts(client=c)
    rows = {r["ID"]: r for r in out["アカウント"]}
    assert rows[A1]["名前"] == "架空の広告アカウント" and rows[A1]["状態"] == "有効" and rows[A1]["ブランドの審査"] == "承認"
    assert rows[A1]["アカウントの審査"] == "審査中" and rows[A1]["タイムゾーン"] == "Asia/Tokyo"
    assert "別の広告アカウント" in rows[A2]["読めない理由"]
    assert len(fake.calls) == 1 and all("/ad_accounts" not in u for u, _ in fake.calls)  # 一覧の道具は /ad_accounts を呼ばない
    assert TEXT_HAS_NO_KEY(out)


def test_アカウントの一覧で_キーが許可リストの外なら注意を出す(env):
    c, _ = client({"/ad_account": account(OTHER, status="unknown_state")})
    out = chatgpt.list_accounts(client=c)
    assert OTHER not in json.dumps(out, ensure_ascii=False) and "許可リストに無い" in out["注意"]


# ---------------- 接続の確かめ ----------------

def test_登録簿に入り_確かめの度合いは本物で確かめたと書く():
    c = base.REGISTRY["chatgpt"]
    assert c.discover is chatgpt.discover and c.check is chatgpt.check
    assert c.verified.startswith("本物の広告アカウントで、読むだけの呼び出しが通ることを確かめた（")
    assert c.tools == ("chatgpt_list_accounts", "chatgpt_get_performance", "chatgpt_get_daily")


def test_checkは_用意が無ければ何が要るかを返し_APIを呼ばない(monkeypatch):
    monkeypatch.delenv(chatgpt.ENV_KEY_FILE, raising=False)
    monkeypatch.delenv(chatgpt.ENV_ALLOWED, raising=False)
    c, fake = client({})
    out = chatgpt.check(client=c)
    assert out["段"][0]["結果"] == "まだ" and "まだつないでいない" in out["結論"] and "API キー" in out["結論"]
    assert fake.calls == []


def test_checkは_鍵の広告アカウントが許可リストにあれば_つながったと返す(env):
    c, _ = client({"/ad_account": account()})
    out = chatgpt.check(client=c)
    assert out["結論"].startswith("ChatGPT の広告もつながった")
    assert [s["段"] for s in out["段"]] == ["1. 鍵のファイル", "2. 許可リスト", "3. キーの広告アカウント", "4. 許可リストのほかのアカウント"]
    assert out["段"][2]["アカウント"]["ID"] == A1 and out["段"][3]["結果"].startswith("注意")
    assert TEXT_HAS_NO_KEY(out)


def test_checkは_鍵と許可リストが合わなければ直すと返す(env):
    c, _ = client({"/ad_account": account(OTHER)})
    out = chatgpt.check(client=c)
    assert out["段"][2]["結果"] == "直す" and OTHER not in json.dumps(out, ensure_ascii=False)
    c, _ = client({"/ad_account": {"error": {"message": "bad key"}, "_status": 401}})
    out = chatgpt.check(client=c)
    assert out["段"][2]["結果"] == "直す" and "HTTP 401" in out["段"][2]["理由"]


def test_check_connectionにChatGPTの段が付く(monkeypatch):
    for c in base.REGISTRY.values():
        if c.secret:
            monkeypatch.delenv(c.secret.env, raising=False)
    monkeypatch.delenv("GOOGLE_ADS_CONFIGURATION_FILE_PATH", raising=False)
    out = tools.check_connection(run=lambda *a: [], accessible=lambda: [])
    part = out["ChatGPT の広告"]
    assert "結論" in part and part["確かめの度合い"].startswith("本物の広告アカウントで、読むだけの呼び出しが通ることを確かめた（")


def test_discoverは_共通の端末の一覧の形で返す(env):
    c, fake = client({"/ad_accounts": page([account(A1), account(OTHER, account_name="架空 2", currency_code="USD", status="paused")])})
    rows = chatgpt.discover(client=c)
    assert rows[0] == {"ID": A1, "表示 ID": A1, "名前": "架空の広告アカウント", "通貨": "JPY", "状態": "有効"}
    assert rows[1]["状態"] == "停止" and rows[1]["通貨"] == "USD"
    assert query(fake.calls[0][0])["limit"] == ["500"]


def test_端末のcheckで_許可リストの1行を作る(env, monkeypatch, capsys):
    c, _ = client({"/ad_accounts": page([account(A1), account(OTHER, account_name="架空 2", currency_code="USD")])})
    res = connect.cmd_check_media(argparse.Namespace(media="chatgpt", allow_pipe=True), client=c, ask=lambda _: "2")
    assert res["line"] == f"{chatgpt.ENV_ALLOWED}={OTHER}" and "USD" in res["notes"][0]
    shown = capsys.readouterr().out
    assert "AI に貼らない" in shown and KEY not in shown
    monkeypatch.delenv(chatgpt.ENV_KEY_FILE)
    assert connect.cmd_check_media(argparse.Namespace(media="chatgpt", allow_pipe=True), client=c, ask=lambda _: "1") is None
    assert "API キー" in capsys.readouterr().out
