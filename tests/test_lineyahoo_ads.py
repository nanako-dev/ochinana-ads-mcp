"""LINEヤフー広告を読む口（connectors/lineyahoo.py）。本物の API にはつながず、模擬の応答で確かめる。ID・名前は架空。"""
import argparse
import inspect
import json
import os
import re
import urllib.parse

import pytest

from ochinana_ads import connect, tools
from ochinana_ads.connectors import base, lineyahoo as ly

CLIENT_ID = "fake-ly-client-id-0001"
CLIENT_SECRET = "fake-ly-client-secret-should-not-appear-9999"
REFRESH = "fake-ly-refresh-token-should-not-appear-8888"
ACCESS = "fake-ly-access-token-should-not-appear-7777"
S1, D1, OTHER = "1111111", "2222222", "9999999"


@pytest.fixture()
def env(tmp_path, monkeypatch):
    f = tmp_path / "ly_token.json"
    f.write_text(json.dumps({"client_id": CLIENT_ID, "client_secret": CLIENT_SECRET, "refresh_token": REFRESH}), encoding="utf-8")
    os.chmod(f, 0o600)
    monkeypatch.setenv(ly.ENV_TOKEN_FILE, str(f))
    monkeypatch.setenv(ly.ENV_ALLOWED, f"search:{S1}, display:{D1}")
    monkeypatch.setenv("OCHINANA_ADS_OUT_DIR", str(tmp_path / "out"))
    for e in ly.ENV_BASE.values():
        monkeypatch.delenv(e, raising=False)
    monkeypatch.delenv(ly.ENV_API_VERSION, raising=False)
    return tmp_path


def ok(values, total=None):
    return {"errors": None, "rid": "r", "rval": {"totalNumEntries": len(values) if total is None else total, "values": values}}


def job(status="COMPLETED", job_id=55):
    return ok([{"operationSucceeded": True, "reportDefinition": {"reportJobId": job_id, "reportJobStatus": status}}])


class Fake:
    """POST の記録と、操作ごとに決めた応答を返す。値が list なら、呼ぶたびに先頭から順に返す。"""

    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, dict(headers), body))
        if url == ly.TOKEN_URL:
            resp = self.routes.get("token", {"access_token": ACCESS, "expires_in": 3600, "token_type": "Bearer"})
        else:
            key = re.sub(r"^https://ads-(search|display)\.yahooapis\.jp/api/v\d+/", r"\1:", url)
            resp = self.routes.get(key, self.routes.get(key.split(":", 1)[1]))
            if isinstance(resp, list):
                resp = resp.pop(0) if len(resp) > 1 else resp[0]
        if resp is None:
            return 404, {}, b'{"errors":[{"code":"9999","message":"not found"}]}'
        if isinstance(resp, bytes):
            return 200, {"content-type": "text/csv"}, resp
        resp = dict(resp)
        status = resp.pop("_status", 200)
        return status, {"content-type": "application/json"}, json.dumps(resp).encode()

    def api_calls(self):
        return [c for c in self.calls if c[1] != ly.TOKEN_URL]


def client(routes, slept=None):
    fake = Fake(routes)
    t = [0.0]

    def sleep(s):
        t[0] += s
        if slept is not None:
            slept.append(s)

    return ly.Client(send=fake, sleep=sleep, clock=lambda: t[0]), fake


SEARCH_CSV = ("Campaign ID,Campaign Name,Impressions,Clicks,Cost,Conversions,Conversions (all),Conv. value\n"
              "11,架空キャンペーン A,1000,50,5000,5.0,6.0,20000\n"
              "12,架空キャンペーン B,3000,100,20000,10.0,10.0,50000\n").encode("utf-8")


def report_routes(csv_bytes, media="search", statuses=("IN_PROGRESS", "COMPLETED")):
    return {f"{media}:ReportDefinitionService/add": job("WAIT"),
            f"{media}:ReportDefinitionService/get": [job(s) for s in statuses],
            f"{media}:ReportDefinitionService/download": csv_bytes,
            f"{media}:ReportDefinitionService/remove": {"rval": {"values": [{"operationSucceeded": True}]}}}


# ---------------- 守り ----------------

def test_POSTは決まった読み取りの操作とトークンの発行だけで_ほかは送らずに断る(env):
    c, fake = client({})
    for bad in ("https://ads-search.yahooapis.jp/api/v20/AccountService/set",
                "https://ads-search.yahooapis.jp/api/v20/CampaignService/mutate",
                "https://ads-display.yahooapis.jp/api/v20/CampaignService/remove",
                "https://ads-search.yahooapis.jp/api/v20/ReportDefinitionService/get?x=1",
                "https://evil.example.com/api/v20/AccountService/get",
                ly.TOKEN_URL + "?grant_type=refresh_token"):
        with pytest.raises(ValueError):
            c.guard("POST", bad)
    for m in ("GET", "PUT", "DELETE", "PATCH"):
        with pytest.raises(ValueError, match="送らない"):
            c.guard(m, "https://ads-search.yahooapis.jp/api/v20/AccountService/get")
    for op in ly.OPERATIONS:
        c.guard("POST", f"https://ads-display.yahooapis.jp/api/v20/{op}")
    c.guard("POST", ly.TOKEN_URL)
    with pytest.raises(ValueError):
        c.url("search", "AccountService/set")
    assert fake.calls == []


def test_書き込みの操作の名前がコードに無い():
    src = inspect.getsource(ly)
    for word in ("/set", "/mutate", "/update", "/delete", "CampaignService", "AdGroupService", "BiddingStrategy",
                 "requests.", "anthropic", "openai"):
        assert word not in src, word
    assert [x for x in re.findall(r"\w+Service/remove", src)] and set(re.findall(r"\w+Service/remove", src)) == {"ReportDefinitionService/remove"}
    assert set(ly.OPERATIONS) == {"BaseAccountService/get", "AccountService/get", "ReportDefinitionService/add",
                                  "ReportDefinitionService/get", "ReportDefinitionService/download", "ReportDefinitionService/remove"}
    assert len(ly.POST_ROUTES) == 1


def test_許可リストに無いIDは_APIを呼ぶ前に断る(env):
    c, fake = client({})
    with pytest.raises(ValueError, match="許可リストに無い"):
        ly.performance(f"search:{OTHER}", "2026-11-01", "2026-11-07", client=c)
    with pytest.raises(ValueError, match="許可リストに無い"):
        ly.performance(f"display:{S1}", "2026-11-01", "2026-11-07", client=c)  # 媒体が違えば別の ID
    with pytest.raises(ValueError, match="search:数字"):
        ly.performance(S1, "2026-11-01", "2026-11-07", client=c)  # 媒体を付けないと断る
    assert fake.calls == []
    assert ly.ALLOW.ids() == (f"search:{S1}", f"display:{D1}")


def test_許可リストが空なら_用意の仕方を返す(env, monkeypatch):
    monkeypatch.setenv(ly.ENV_ALLOWED, "")
    with pytest.raises(ValueError, match="connect check --media lineyahoo"):
        ly.list_accounts(client=client({})[0])


def test_トークンは本文のPOSTで作り_鍵はURLにも返り値にもCSVにも出ない(env):
    rows = "".join(f"{i},架空 {i},100,10,{1000 + i},1,1,0\n" for i in range(25))
    csv_bytes = ("Campaign ID,Campaign Name,Impressions,Clicks,Cost,Conversions,Conversions (all),Conv. value\n" + rows).encode()
    c, fake = client(report_routes(csv_bytes))
    out = ly.performance(f"search:{S1}", "2026-11-01", "2026-11-07", top_n=5, client=c)
    tok = fake.calls[0]
    assert tok[0] == "POST" and tok[1] == ly.TOKEN_URL and "?" not in tok[1]
    form = dict(urllib.parse.parse_qsl(tok[3].decode()))
    assert form == {"grant_type": "refresh_token", "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET, "refresh_token": REFRESH}
    assert tok[2]["Content-Type"] == "application/x-www-form-urlencoded"
    for method, url, headers, body in fake.api_calls():
        assert method == "POST" and headers["Authorization"] == f"Bearer {ACCESS}"
        assert headers["x-z-base-account-id"] == S1
        for s in (ACCESS, REFRESH, CLIENT_SECRET):
            assert s not in url and s.encode() not in body
    text = json.dumps(out, ensure_ascii=False)
    assert all(s not in text for s in (ACCESS, REFRESH, CLIENT_SECRET, CLIENT_ID))
    csv_text = open(out["全件の CSV"], encoding="utf-8-sig").read()
    assert all(s not in csv_text for s in (ACCESS, REFRESH, CLIENT_SECRET)) and "架空 24" in csv_text
    assert sum(1 for c_ in fake.calls if c_[1] == ly.TOKEN_URL) == 1  # 1 時間のトークンは使い回す


def test_エラーの文に鍵が混じっても_出さない(env):
    err = {"_status": 403, "errors": [{"code": "0098", "message": f"denied {ACCESS} {CLIENT_SECRET}"}], "rval": None}
    c, _ = client({"search:ReportDefinitionService/add": err})
    with pytest.raises(ly.LineYahooError) as ei:
        ly.performance(f"search:{S1}", "2026-11-01", "2026-11-07", client=c)
    text = str(ei.value)
    assert ACCESS not in text and CLIENT_SECRET not in text and "[鍵]" in text and "0098" in text and "権限" in text


def test_トークンを作れないときは直し方を返し_鍵は出さない(env):
    c, _ = client({"token": {"_status": 400, "error": "invalid_grant", "error_description": f"bad {REFRESH}"}})
    out = ly.list_accounts(client=c)  # 一覧は行ごとに理由を返すので、トークンの失敗も行の理由になる
    assert all("invalid_grant" in r["読めない理由"] for r in out["アカウント"])
    assert REFRESH not in json.dumps(out, ensure_ascii=False)
    c, _ = client({"token": {"_status": 400, "error": "invalid_grant", "error_description": f"bad {REFRESH}"}})
    with pytest.raises(ly.LineYahooError) as ei:
        ly.performance(f"search:{S1}", "2026-11-01", "2026-11-07", client=c)
    assert REFRESH not in str(ei.value) and "invalid_grant" in str(ei.value) and "作り直" in str(ei.value)


def test_通信の失敗の文にも鍵を出さない(env):
    def boom(method, url, headers, body):
        raise OSError(f"failed {body!r}")

    with pytest.raises(ly.LineYahooError) as ei:
        ly.performance(f"search:{S1}", "2026-11-01", "2026-11-07", client=ly.Client(send=boom))
    assert REFRESH not in str(ei.value) and ei.value.__cause__ is None


def test_鍵のファイルの形が違えば_中身を出さずに断る(env):
    p = os.environ[ly.ENV_TOKEN_FILE]
    open(p, "w").write(json.dumps({"client_id": CLIENT_ID, "refresh_token": REFRESH}))
    with pytest.raises(ly.LineYahooError, match="client_secret が無い") as ei:
        ly.load_credentials()
    assert REFRESH not in str(ei.value)
    st = ly.CONNECTOR.check()
    assert st["段"][1]["結果"] == "直す" and REFRESH not in json.dumps(st, ensure_ascii=False)


# ---------------- 中身 ----------------

def test_検索の期間の成果は_レポートのジョブを作って待って落とし_指標を全部返す(env):
    c, fake = client(report_routes(SEARCH_CSV))
    out = ly.performance(f"search:{S1}", "2026-11-01", "2026-11-07", client=c)
    calls = fake.api_calls()
    assert [u.rsplit("/", 2)[-2] + "/" + u.rsplit("/", 1)[-1] for _, u, _, _ in calls] == [
        "ReportDefinitionService/add", "ReportDefinitionService/get", "ReportDefinitionService/get",
        "ReportDefinitionService/download", "ReportDefinitionService/remove"]
    assert json.loads(calls[4][3]) == {"accountId": int(S1), "operand": [{"reportJobId": 55}]}  # 作ったジョブだけを消す
    assert all(u.startswith("https://ads-search.yahooapis.jp/api/v20/") for _, u, _, _ in calls)
    add = json.loads(calls[0][3])
    d = add["operand"][0]
    assert add["accountId"] == int(S1) and d["reportType"] == "CAMPAIGN" and d["reportDateRangeType"] == "CUSTOM_DATE"
    assert d["dateRange"] == {"startDate": "20261101", "endDate": "20261107"} and "DAY" not in d["fields"]
    assert d["reportDownloadFormat"] == "CSV" and d["reportDownloadEncode"] == "UTF8" and d["reportSkipReportSummary"] == "TRUE"
    assert json.loads(calls[1][3])["reportJobIds"] == [55] and json.loads(calls[3][3]) == {"accountId": int(S1), "reportJobId": 55}
    r = out["行"][0]
    assert r["キャンペーン"] == "架空キャンペーン B"  # 費用の多い順
    for k in ("表示", "クリック", "CTR（%）", "CPC", "費用", "コンバージョン", "CVR（%）", "CPA"):
        assert k in r and k in out["合計"], k
    t = out["合計"]
    assert t["表示"] == 4000 and t["クリック"] == 150 and t["費用"] == 25000 and t["コンバージョン"] == 15.0
    assert t["CTR（%）"] == 3.75 and t["CPC"] == 167 and t["CVR（%）"] == 10.0 and t["CPA"] == 1667
    assert "ディスプレイのコンバージョン" not in out["注記"] and "推定" in out["注記"]
    assert "全件の CSV" not in out


def test_ディスプレイは種類を指定せず_クリック経由のコンバージョンも返す(env):
    csv_bytes = ("Campaign ID,Campaign Name,Ad group ID,Ad group name,Impressions,Clicks,Cost,Conversions,"
                 "Conversions (via clicks),Conversions (all),Conv. value\n"
                 "21,架空 D,31,架空グループ,2000,40,3999.6,8,5,9,0\n").encode()
    c, fake = client(report_routes(csv_bytes, media="display", statuses=("COMPLETED",)))
    out = ly.performance(f"display:{D1}", "2026-11-01", "2026-11-07", level="adgroup", client=c)
    d = json.loads(fake.api_calls()[0][3])["operand"][0]
    assert "reportType" not in d and "CONVERSIONS_VIA_AD_CLICK" in d["fields"] and "ADGROUP_NAME" in d["fields"]
    assert all(u.startswith("https://ads-display.yahooapis.jp/") for _, u, _, _ in fake.api_calls())
    r = out["行"][0]
    assert r["広告グループ"] == "架空グループ" and r["費用"] == 4000 and r["コンバージョン（クリック経由）"] == 5.0
    assert "ディスプレイのコンバージョン" in out["注記"]


def test_日別は_DAYの形をそろえて1日ごとの合計とCSVを返す(env):
    csv_bytes = ("Day,Campaign ID,Campaign Name,Impressions,Clicks,Cost,Conversions,Conversions (all),Conv. value\n"
                 "20261101,11,架空 A,100,10,1000,1,1,0\n2026/11/01,12,架空 B,300,20,3000,2,2,0\n"
                 "2026-11-02,11,架空 A,50,5,500,0,0,0\n").encode()
    c, fake = client(report_routes(csv_bytes, statuses=("COMPLETED",)))
    out = ly.daily(f"search:{S1}", "2026-11-01", "2026-11-02", client=c)
    assert json.loads(fake.api_calls()[0][3])["operand"][0]["fields"][0] == "DAY"
    days = out["日別の合計"]
    assert [d["日付"] for d in days] == ["2026-11-01", "2026-11-02"]
    assert days[0]["費用"] == 4000 and days[0]["表示"] == 400 and days[0]["CPA"] == 1333 and days[1]["CPA"] is None
    csv_text = open(out["全件の CSV"], encoding="utf-8-sig").read()
    assert csv_text.count("\n") == 4 and "日付" in csv_text.splitlines()[0]


def test_ジョブが失敗か_時間切れなら止めて直し方を返す(env):
    routes = report_routes(SEARCH_CSV, statuses=("FAILED",))
    c, _ = client(routes)
    with pytest.raises(ly.LineYahooError, match="FAILED"):
        ly.performance(f"search:{S1}", "2026-11-01", "2026-11-07", client=c)
    c, fake = client(report_routes(SEARCH_CSV, statuses=("IN_PROGRESS",)))
    with pytest.raises(ly.LineYahooError, match="60 秒"):
        ly.performance(f"search:{S1}", "2026-11-01", "2026-11-07", client=c)
    assert not any(u.endswith("/download") for _, u, _, _ in fake.api_calls())
    assert fake.api_calls()[-1][1].endswith("ReportDefinitionService/remove")  # 失敗しても、作ったジョブは消す


def test_ジョブを消せなくても_読んだ結果は返し_注意に出す(env):
    routes = report_routes(SEARCH_CSV)
    routes["search:ReportDefinitionService/remove"] = {"errors": [{"code": "9999", "message": "x"}], "_status": 500}
    c, _ = client(routes)
    out = ly.performance(f"search:{S1}", "2026-11-01", "2026-11-07", client=c)
    assert out["行"] and "消せなかった" in out["注意"][0]


def test_上限の0003は30秒待って1回だけ呼び直す(env):
    slept = []
    routes = report_routes(SEARCH_CSV, statuses=("COMPLETED",))
    routes["search:ReportDefinitionService/add"] = [
        {"_status": 403, "errors": [{"code": "0003", "message": "Frequency limit exceeded."}]}, job("WAIT")]
    c, _ = client(routes, slept=slept)
    out = ly.performance(f"search:{S1}", "2026-11-01", "2026-11-07", client=c)
    assert slept[0] == 30.0 and out["呼び出しの上限"]["待った秒数"] == 30.0


def test_ベースアカウントは環境変数があればそれを送る(env, monkeypatch):
    monkeypatch.setenv(ly.ENV_BASE["search"], "5555555")
    c, fake = client(report_routes(SEARCH_CSV, statuses=("COMPLETED",)))
    ly.performance(f"search:{S1}", "2026-11-01", "2026-11-07", client=c)
    assert {h["x-z-base-account-id"] for _, _, h, _ in fake.api_calls()} == {"5555555"}


def test_levelと期間の誤りを断る(env):
    with pytest.raises(ValueError, match="level"):
        ly.performance(f"search:{S1}", "2026-11-01", "2026-11-07", level="keyword", client=client({})[0])
    with pytest.raises(ValueError, match="開始日"):
        ly.daily(f"search:{S1}", "2026-11-08", "2026-11-07", client=client({})[0])


def test_アカウントの一覧は許可リストのIDだけを指定して読む(env):
    c, fake = client({"search:AccountService/get": ok([{"operationSucceeded": True, "account": {
                          "accountId": int(S1), "accountName": "架空の検索アカウント", "accountStatus": "SERVING",
                          "deliveryStatus": "ACTIVE", "isTestAccount": "FALSE"}}]),
                      "display:AccountService/get": {"_status": 403, "errors": [{"code": "0098", "message": "no auth"}]}})
    out = ly.list_accounts(client=c)
    rows = {r["ID"]: r for r in out["アカウント"]}
    assert rows[f"search:{S1}"]["状態"] == "配信可能" and rows[f"search:{S1}"]["名前"] == "架空の検索アカウント"
    assert "0098" in rows[f"display:{D1}"]["読めない理由"]
    bodies = [json.loads(b) for _, _, _, b in fake.api_calls()]
    assert [b["accountIds"] for b in bodies] == [[int(S1)], [int(D1)]]
    assert not any("BaseAccountService" in u for _, u, _, _ in fake.api_calls())  # 一覧の道具は許可リストの外を探さない


# ---------------- 接続の確かめ ----------------

def test_check_connectionにLINEヤフーの段が付き_用意が無ければ何が要るかを返す(monkeypatch):
    monkeypatch.delenv(ly.ENV_TOKEN_FILE, raising=False)
    monkeypatch.delenv(ly.ENV_ALLOWED, raising=False)
    monkeypatch.delenv("GOOGLE_ADS_CONFIGURATION_FILE_PATH", raising=False)
    assert base.REGISTRY["lineyahoo"] is ly.CONNECTOR
    out = tools.check_connection(run=lambda *a: [], accessible=lambda: [])
    part = out["LINEヤフー広告"]
    assert part["段"][0]["結果"] == "まだ" and "参照権限" in part["結論"] and "README" in part["結論"]
    assert part["確かめの度合い"].startswith("本物のアカウントでは未確認")


def test_checkは鍵の形と許可リストのアカウントを確かめる(env):
    acc = {"operationSucceeded": True, "account": {"accountId": int(S1), "accountName": "架空", "accountStatus": "SERVING"}}
    accd = {"operationSucceeded": True, "account": {"accountId": int(D1), "accountName": "架空 D", "accountStatus": "SERVING"}}
    c, _ = client({"search:AccountService/get": ok([acc]), "display:AccountService/get": ok([accd])})
    out = ly.check(client=c)
    assert out["結論"].startswith("LINEヤフー広告もつながった") and out["段"][1]["結果"] == "よい"
    assert "参照権限" in out["段"][1]["注記"]
    text = json.dumps(out, ensure_ascii=False)
    assert all(s not in text for s in (ACCESS, REFRESH, CLIENT_SECRET))


def test_端末のdiscoverは_ベースアカウントの下の広告アカウントを並べる(env, monkeypatch, capsys):
    routes = {
        "search:BaseAccountService/get": ok([{"operationSucceeded": True, "account": {"accountId": 7000001, "isMccAccount": "TRUE"}}]),
        "search:AccountService/get": ok([
            {"operationSucceeded": True, "account": {"accountId": 7000001, "accountName": "架空 MCC", "isMccAccount": "TRUE"}},
            {"operationSucceeded": True, "account": {"accountId": int(S1), "accountName": "架空 検索", "accountStatus": "SERVING"}}]),
        "display:BaseAccountService/get": ok([{"operationSucceeded": True, "account": {"accountId": int(D1)}}]),
        "display:AccountService/get": ok([{"operationSucceeded": True, "account": {
            "accountId": int(D1), "accountName": "架空 ディスプレイ", "accountStatus": "SUSPENDED"}}]),
    }
    c, fake = client(routes)
    rows = ly.discover(client=c)
    assert [r["ID"] for r in rows] == [f"search:{S1}", f"display:{D1}"]
    assert "7000001" in rows[0]["名前"] and ly.ENV_BASE["search"] in rows[0]["名前"] and rows[1]["状態"] == "停止"
    base_call = next(c_ for c_ in fake.api_calls() if "BaseAccountService" in c_[1])
    assert "x-z-base-account-id" not in base_call[2]
    if hasattr(connect, "cmd_check_media"):
        try:
            res = connect.cmd_check_media(argparse.Namespace(media="lineyahoo", allow_pipe=True), client=c, ask=lambda _: "1")
        except ImportError:  # connectors.load_all がまだ無い版
            return
        assert res["line"] == f"{ly.ENV_ALLOWED}=search:{S1}"
        assert REFRESH not in capsys.readouterr().out


# ---------------- トークンの発行の送り方と、API の版（2026-11-30 の告知に合わせて） ----------------

def test_トークンの発行はGETでもURLに引数を付けたPOSTでも送らない(env):
    # 2027-03-31 から GET は 405、URL に引数のある POST は 400（announcement/261126.html）
    c, fake = client({})
    with pytest.raises(ValueError, match="送らない"):
        c.guard("GET", ly.TOKEN_URL)
    for bad in (ly.TOKEN_URL + "?grant_type=refresh_token&refresh_token=x", ly.TOKEN_URL + "?", ly.TOKEN_URL + "/",
                ly.TOKEN_URL + "#x", ly.TOKEN_URL.replace("https://", "http://")):
        with pytest.raises(ValueError):
            c.guard("POST", bad)
    assert fake.calls == []


def test_トークンの発行は_引数を全部本文に入れてクエリの無いPOSTで送る(env):
    c, fake = client({})
    assert c.access_token() == ACCESS
    method, url, headers, body = fake.calls[0]
    parts = urllib.parse.urlsplit(url)
    assert method == "POST" and url == ly.TOKEN_URL and parts.query == "" and parts.fragment == ""
    assert headers["Content-Type"] == "application/x-www-form-urlencoded"
    form = urllib.parse.parse_qs(body.decode(), strict_parsing=True)
    assert set(form) == {"grant_type", "client_id", "client_secret", "refresh_token"}
    assert all(len(v) == 1 for v in form.values())
    for s in (CLIENT_ID, CLIENT_SECRET, REFRESH, "grant_type"):
        assert s not in url


def test_APIの版は既定でv20_環境変数でv21に切り替えると_URLの版だけが変わる(env, monkeypatch):
    assert ly.api_version() == "v20"
    c20, f20 = client(report_routes(SEARCH_CSV, statuses=("COMPLETED",)))
    out20 = ly.performance(f"search:{S1}", "2026-11-01", "2026-11-07", client=c20)
    monkeypatch.setenv(ly.ENV_API_VERSION, "v21")
    assert ly.api_version() == "v21"
    c21, f21 = client(report_routes(SEARCH_CSV, statuses=("COMPLETED",)))
    out21 = ly.performance(f"search:{S1}", "2026-11-01", "2026-11-07", client=c21)
    calls20, calls21 = f20.api_calls(), f21.api_calls()
    assert all("/api/v21/" in u for _, u, _, _ in calls21) and not any("/api/v20/" in u for _, u, _, _ in calls21)
    assert [u.replace("/api/v21/", "/api/v20/") for _, u, _, _ in calls21] == [u for _, u, _, _ in calls20]
    assert [b for _, _, _, b in calls21] == [b for _, _, _, b in calls20]  # 本文・項目名は同じものを送る
    assert out21["合計"] == out20["合計"]
    assert f21.calls[0][1] == ly.TOKEN_URL  # トークンの発行の URL には版が無い


def test_v21でもディスプレイと一覧の操作が守りを通る(env, monkeypatch):
    monkeypatch.setenv(ly.ENV_API_VERSION, "v21")
    c, fake = client({"display:AccountService/get": ok([{"operationSucceeded": True, "account": {
        "accountId": int(D1), "accountName": "架空 D", "accountStatus": "SERVING"}}]),
        "search:AccountService/get": ok([])})
    ly.list_accounts(client=c)
    assert {u for _, u, _, _ in fake.api_calls()} == {"https://ads-search.yahooapis.jp/api/v21/AccountService/get",
                                                     "https://ads-display.yahooapis.jp/api/v21/AccountService/get"}
    for op in ly.OPERATIONS:
        c.guard("POST", c.url("display", op))
        c.guard("POST", c.url("search", op))


@pytest.mark.parametrize("bad", ["21", "v2", "v021", "V21", "v21?x=1", "v21/../v20", "latest"])
def test_APIの版の書き方が違えば_呼ぶ前に断る(env, monkeypatch, bad):
    monkeypatch.setenv(ly.ENV_API_VERSION, bad)
    with pytest.raises(ValueError, match=ly.ENV_API_VERSION):
        ly.api_version()
