"""Microsoft 広告を読む口（connectors/microsoft.py）。本物の API にはつながず、模擬の応答で確かめる。ID・名前は架空。"""
import inspect
import io
import json
import os
import stat
import urllib.parse
import zipfile

import pytest

from ochinana_ads import tools
from ochinana_ads.connectors import base, microsoft as ms

CLIENT_ID = "00001111-aaaa-2222-bbbb-3333cccc4444"
REFRESH = "fake-ms-refresh-token-should-not-appear-8888"
NEW_REFRESH = "fake-ms-new-refresh-token-should-not-appear-6666"
DEV = "fake-ms-developer-token-should-not-appear-5555"
ACCESS = "fake-ms-access-token-should-not-appear-7777"
CUSTOMER = "1234567"
A1, A2, OTHER = "11111111", "22222222", "99999999"
DL_URL = "https://download.example-storage.net/reports/abc.zip?sig=fake-signature-should-not-appear-4444"


@pytest.fixture()
def env(tmp_path, monkeypatch):
    f = tmp_path / "ms_token.json"
    f.write_text(json.dumps({"client_id": CLIENT_ID, "refresh_token": REFRESH, "developer_token": DEV,
                             "customer_id": CUSTOMER}), encoding="utf-8")
    os.chmod(f, 0o600)
    monkeypatch.setenv(ms.ENV_TOKEN_FILE, str(f))
    monkeypatch.setenv(ms.ENV_ALLOWED, f"{A1}, {A2}")
    monkeypatch.setenv("OCHINANA_ADS_OUT_DIR", str(tmp_path / "out"))
    return tmp_path


def zipped(text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("report.csv", "﻿" + text)
    return buf.getvalue()


class Fake:
    """POST と GET の記録と、URL ごとに決めた応答を返す。値が list なら、呼ぶたびに先頭から順に返す。"""

    def __init__(self, routes, files=None):
        self.routes, self.files, self.calls, self.gets = routes, files or {}, [], []

    def send(self, method, url, headers, body):
        self.calls.append((method, url, dict(headers), body))
        key = "token" if url == ms.TOKEN_URL else url.rsplit("/", 2)[-2] + "/" + url.rsplit("/", 1)[-1]
        resp = self.routes.get(key, {"access_token": ACCESS, "expires_in": 3600} if key == "token" else None)
        if isinstance(resp, list):
            resp = resp.pop(0) if len(resp) > 1 else resp[0]
        if resp is None:
            return 404, {}, b'{"OperationErrors":[{"Code":0,"ErrorCode":"InternalError","Message":"x"}]}'
        resp = dict(resp)
        status = resp.pop("_status", 200)
        return status, {}, json.dumps(resp).encode()

    def fetch(self, url, headers):
        self.gets.append((url, dict(headers)))
        return 200, {}, self.files.get(url, b"")

    def api_calls(self):
        return [c for c in self.calls if c[1] != ms.TOKEN_URL]


def client(routes, files=None, slept=None):
    fake = Fake(routes, files)
    t = [0.0]

    def sleep(s):
        t[0] += s
        if slept is not None:
            slept.append(s)

    return ms.Client(send=fake.send, fetch=fake.fetch, sleep=sleep, clock=lambda: t[0]), fake


HEAD = '"AccountId","CampaignId","CampaignName","CurrencyCode","Impressions","Clicks","Spend","ConversionsQualified",' \
       '"AllConversionsQualified","Revenue","AllRevenue"\n'
CSV = HEAD + '"11111111","31","架空キャンペーン A","JPY","1000","50","5000.00","5.00","6.00","20000.00","21000.00"\n' \
             '"11111111","32","架空キャンペーン B","JPY","3000","100","20000.00","10.00","10.00","0.00","0.00"\n'


def report_routes(statuses=("Pending", "Success"), url=DL_URL):
    return {"GenerateReport/Submit": {"ReportRequestId": "RID-1"},
            "GenerateReport/Poll": [{"ReportRequestStatus": {"Status": s, "ReportDownloadUrl": url if s == "Success" else None}}
                                    for s in statuses]}


# ---------------- 守り ----------------

def test_POSTは決まった3つの操作とトークンの発行だけで_ほかは送らずに断る(env):
    c, fake = client({})
    for bad in ("https://campaign.api.bingads.microsoft.com/CampaignManagement/v13/Campaigns",
                "https://clientcenter.api.bingads.microsoft.com/CustomerManagement/v13/Account",
                "https://reporting.api.bingads.microsoft.com/Reporting/v13/GenerateReport/Submit?x=1",
                "https://bulk.api.bingads.microsoft.com/Bulk/v13/Campaigns/DownloadByAccountIds",
                ms.TOKEN_URL + "?grant_type=refresh_token"):
        with pytest.raises(ValueError):
            c.guard("POST", bad)
    for m in ("GET", "PUT", "DELETE", "PATCH"):
        with pytest.raises(ValueError, match="送らない"):
            c.guard(m, ms.SUBMIT_URL)
    for u in ms.POST_ROUTES + (ms.TOKEN_URL,):
        c.guard("POST", u)
    assert fake.calls == []


def test_書き込みの操作の名前がコードに無い():
    src = inspect.getsource(ms)
    for word in ("CampaignManagement", "Bulk/", "Update", "Delete", "AddCampaigns", "/Add", "SetUser",
                 "requests.", "anthropic", "openai"):
        assert word not in src, word
    assert len(ms.POST_ROUTES) == 3 and all(u.startswith("https://") for u in ms.POST_ROUTES)


def test_許可リストに無いIDは_APIを呼ぶ前に断る(env):
    c, fake = client({})
    with pytest.raises(ValueError, match="許可リストに無い"):
        ms.performance(OTHER, "2026-11-01", "2026-11-07", client=c)
    with pytest.raises(ValueError, match="アカウント番号"):
        ms.performance("F12345AB", "2026-11-01", "2026-11-07", client=c)
    assert fake.calls == [] and fake.gets == []


def test_許可リストが空なら_用意の仕方を返す(env, monkeypatch):
    monkeypatch.setenv(ms.ENV_ALLOWED, "")
    with pytest.raises(ValueError, match="connect check --media microsoft"):
        ms.list_accounts(client=client({})[0])


def test_鍵はヘッダーと本文だけで送り_ダウンロードには何も付けず_どこにも出さない(env):
    c, fake = client(report_routes(), files={DL_URL: zipped(CSV)})
    out = ms.performance(A1, "2026-11-01", "2026-11-07", client=c)
    tok = fake.calls[0]
    assert tok[1] == ms.TOKEN_URL and tok[2]["Content-Type"] == "application/x-www-form-urlencoded"
    form = dict(urllib.parse.parse_qsl(tok[3].decode()))
    assert form["grant_type"] == "refresh_token" and form["refresh_token"] == REFRESH and form["client_id"] == CLIENT_ID
    assert form["scope"] == "https://ads.microsoft.com/msads.manage offline_access" and "client_secret" not in form
    for method, url, headers, body in fake.api_calls():
        assert method == "POST" and headers["Authorization"] == f"Bearer {ACCESS}" and headers["DeveloperToken"] == DEV
        assert headers["CustomerId"] == CUSTOMER and headers["CustomerAccountId"] == A1
        assert all(s not in url and s.encode() not in body for s in (ACCESS, REFRESH, DEV))
    (gurl, gheaders), = fake.gets
    assert gurl == DL_URL and not any(k.lower() in ("authorization", "developertoken") for k in gheaders)
    text = json.dumps(out, ensure_ascii=False)
    assert all(s not in text for s in (ACCESS, REFRESH, DEV, "fake-signature", "example-storage"))


def test_APIのエラーの文に鍵が混じっても_出さない(env):
    err = {"_status": 400, "TrackingId": "trk-1", "Type": "ApiFaultDetail",
           "OperationErrors": [{"Code": 106, "ErrorCode": "UserIsNotAuthorized", "Message": f"denied {ACCESS} {DEV}"}]}
    c, _ = client({"GenerateReport/Submit": err})
    with pytest.raises(ms.MicrosoftError) as ei:
        ms.performance(A1, "2026-11-01", "2026-11-07", client=c)
    t = str(ei.value)
    assert ACCESS not in t and DEV not in t and "[鍵]" in t and "106" in t and "trk-1" in t and "権限" in t


def test_トークンを作れないときは直し方を返し_鍵は出さない(env):
    c, _ = client({"token": {"_status": 400, "error": "invalid_grant", "error_description": f"AADSTS70000: bad {REFRESH}"}})
    with pytest.raises(ms.MicrosoftError) as ei:
        ms.performance(A1, "2026-11-01", "2026-11-07", client=c)
    assert REFRESH not in str(ei.value) and "invalid_grant" in str(ei.value) and "同意し直" in str(ei.value)


def test_新しい更新トークンが返ったら_同じファイルのrefresh_tokenだけを書き換える(env):
    c, _ = client({"token": {"access_token": ACCESS, "expires_in": 3600, "refresh_token": NEW_REFRESH},
                   **report_routes(statuses=("Success",))}, files={DL_URL: zipped(CSV)})
    out = ms.performance(A1, "2026-11-01", "2026-11-07", client=c)
    p = os.environ[ms.ENV_TOKEN_FILE]
    saved = json.load(open(p))
    assert saved == {"client_id": CLIENT_ID, "refresh_token": NEW_REFRESH, "developer_token": DEV, "customer_id": CUSTOMER}
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    assert NEW_REFRESH not in json.dumps(out, ensure_ascii=False)


def test_通信の失敗の文にも鍵を出さない(env):
    def boom(method, url, headers, body):
        raise OSError(f"failed {body!r}")

    with pytest.raises(ms.MicrosoftError) as ei:
        ms.performance(A1, "2026-11-01", "2026-11-07", client=ms.Client(send=boom))
    assert REFRESH not in str(ei.value) and ei.value.__cause__ is None


def test_ダウンロードのURLは_httpsだけで_IPの直書きは断る(env):
    for bad in ("http://download.example.net/a.zip", "https://127.0.0.1/a.zip", "https://user:pw@download.example.net/a.zip",
                "https://localhost/a.zip", "file:///etc/passwd"):
        c, fake = client(report_routes(statuses=("Success",), url=bad))
        with pytest.raises(ms.MicrosoftError, match="落とさなかった") as ei:
            ms.performance(A1, "2026-11-01", "2026-11-07", client=c)
        assert fake.gets == [] and "pw" not in str(ei.value)


# ---------------- 中身 ----------------

def test_期間の成果は_依頼して待って落とし_指標を全部返す(env):
    c, fake = client(report_routes(), files={DL_URL: zipped(CSV)})
    out = ms.performance(A1, "2026-11-01", "2026-11-07", client=c)
    calls = fake.api_calls()
    assert [u for _, u, _, _ in calls] == [ms.SUBMIT_URL, ms.POLL_URL, ms.POLL_URL]
    req = json.loads(calls[0][3])["ReportRequest"]
    assert req["Type"] == "CampaignPerformanceReportRequest" and req["Aggregation"] == "Summary"
    assert "TimePeriod" not in req["Columns"] and "ConversionsQualified" in req["Columns"] and "Conversions" not in req["Columns"]
    assert req["Scope"] == {"AccountIds": [int(A1)]} and req["Format"] == "Csv" and req["ExcludeReportHeader"] is True
    assert req["Time"]["CustomDateRangeStart"] == {"Year": 2026, "Month": 11, "Day": 1}
    assert req["Time"]["ReportTimeZone"] == "OsakaSapporoTokyo" and "PredefinedTime" not in req["Time"]
    assert json.loads(calls[1][3]) == {"ReportRequestId": "RID-1"}
    r = out["行"][0]
    assert r["キャンペーン"] == "架空キャンペーン B" and r["通貨"] == "JPY"
    for k in ("表示", "クリック", "CTR（%）", "CPC", "費用", "コンバージョン", "CVR（%）", "CPA"):
        assert k in r and k in out["合計"], k
    t = out["合計"]
    assert t["表示"] == 4000 and t["クリック"] == 150 and t["費用"] == 25000 and t["コンバージョン"] == 15.0
    assert t["CTR（%）"] == 3.75 and t["CPC"] == 167 and t["CVR（%）"] == 10.0 and t["CPA"] == 1667 and t["収益"] == 20000
    assert "コンバージョン" in out["注記"] and "通貨" not in out["注記"]


def test_日別は_TimePeriodで1日ごとの合計とCSVを返す(env):
    head = '"TimePeriod","AccountId","CampaignId","CampaignName","AdGroupId","AdGroupName",' + HEAD.split(",", 3)[3]
    rows = ('"2026-11-01","11111111","31","架空 A","41","架空グループ","USD","100","10","10.50","1.00","1.00","0","0"\n'
            '"2026-11-01","11111111","32","架空 B","42","架空グループ 2","USD","300","20","30.25","2.00","2.00","0","0"\n'
            '"2026-11-02","11111111","31","架空 A","41","架空グループ","USD","50","5","5.00","0.00","0.00","0","0"\n')
    c, fake = client(report_routes(statuses=("Success",)), files={DL_URL: zipped(head + rows)})
    out = ms.daily(A1, "2026-11-01", "2026-11-02", level="adgroup", client=c)
    req = json.loads(fake.api_calls()[0][3])["ReportRequest"]
    assert req["Type"] == "AdGroupPerformanceReportRequest" and req["Aggregation"] == "Daily" and req["Columns"][0] == "TimePeriod"
    days = out["日別の合計"]
    assert [d["日付"] for d in days] == ["2026-11-01", "2026-11-02"]
    assert days[0]["費用"] == 40.75 and days[0]["表示"] == 400 and days[1]["CPA"] is None
    assert "USD" in out["注記"]["通貨"] and "USD" in out["単位"]
    csv_text = open(out["全件の CSV"], encoding="utf-8-sig").read()
    assert csv_text.count("\n") == 4 and "広告グループ" in csv_text.splitlines()[0]


def test_データが無ければURLは空で_空の結果を返す(env):
    c, fake = client({"GenerateReport/Submit": {"ReportRequestId": "RID-2"},
                      "GenerateReport/Poll": {"ReportRequestStatus": {"Status": "Success", "ReportDownloadUrl": None}}})
    out = ms.performance(A1, "2026-11-01", "2026-11-07", client=c)
    assert out["合計"] == "この期間に配信が無い" and fake.gets == []


def test_失敗か時間切れなら止めて直し方を返す(env):
    c, _ = client(report_routes(statuses=("Error",)))
    with pytest.raises(ms.MicrosoftError, match="Error"):
        ms.performance(A1, "2026-11-01", "2026-11-07", client=c)
    c, fake = client(report_routes(statuses=("Pending",)))
    with pytest.raises(ms.MicrosoftError, match="120 秒"):
        ms.performance(A1, "2026-11-01", "2026-11-07", client=c)
    assert fake.gets == []


def test_117は60秒待って1回だけ呼び直す(env):
    slept = []
    routes = report_routes(statuses=("Success",))
    routes["GenerateReport/Submit"] = [{"_status": 400, "OperationErrors": [{"Code": 117, "ErrorCode": "CallRateExceeded"}]},
                                       {"ReportRequestId": "RID-3"}]
    c, _ = client(routes, files={DL_URL: zipped(CSV)}, slept=slept)
    out = ms.performance(A1, "2026-11-01", "2026-11-07", client=c)
    assert slept[0] == 60.0 and out["呼び出しの上限"]["待った秒数"] == 60.0


def test_列の見出しが頼んだ列と違えば止める(env):
    c, _ = client(report_routes(statuses=("Success",)), files={DL_URL: zipped('"Foo","Bar"\n"1","2"\n')})
    with pytest.raises(ms.MicrosoftError, match="見出し"):
        ms.performance(A1, "2026-11-01", "2026-11-07", client=c)


def test_levelと期間の誤りを断る(env):
    with pytest.raises(ValueError, match="level"):
        ms.performance(A1, "2026-11-01", "2026-11-07", level="keyword", client=client({})[0])
    with pytest.raises(ValueError, match="開始日"):
        ms.daily(A1, "2026-11-08", "2026-11-07", client=client({})[0])


def test_アカウントの一覧は許可リストの分だけ出す(env):
    info = {"AccountsInfo": [{"Id": int(A1), "Name": "架空の広告アカウント", "Number": "F111AAAA", "AccountLifeCycleStatus": "Active"},
                             {"Id": int(OTHER), "Name": "許可リストの外", "Number": "F999ZZZZ", "AccountLifeCycleStatus": "Active"}]}
    c, fake = client({"AccountsInfo/Query": info})
    out = ms.list_accounts(client=c)
    rows = {r["ID"]: r for r in out["アカウント"]}
    assert set(rows) == {A1, A2} and rows[A1]["名前"] == "架空の広告アカウント" and "見えるアカウントに無い" in rows[A2]["読めない理由"]
    assert "許可リストの外" not in json.dumps(out, ensure_ascii=False)
    (_, url, headers, body), = fake.api_calls()
    assert url == ms.ACCOUNTS_URL and json.loads(body) == {"OnlyParentAccounts": False, "CustomerId": int(CUSTOMER)}
    assert "CustomerAccountId" not in headers


# ---------------- 接続の確かめ ----------------

def test_check_connectionにMicrosoftの段が付き_用意が無ければ何が要るかを返す(monkeypatch):
    monkeypatch.delenv(ms.ENV_TOKEN_FILE, raising=False)
    monkeypatch.delenv(ms.ENV_ALLOWED, raising=False)
    monkeypatch.delenv("GOOGLE_ADS_CONFIGURATION_FILE_PATH", raising=False)
    assert base.REGISTRY["microsoft"] is ms.CONNECTOR
    out = tools.check_connection(run=lambda *a: [], accessible=lambda: [])
    part = out["Microsoft 広告"]
    assert part["段"][0]["結果"] == "まだ" and "Viewer" in part["結論"] and "Super Admin" in part["結論"]
    assert part["確かめの度合い"].startswith("本物のアカウントでは未確認")


def test_checkは鍵の形を見て_customer_idが無ければ直させる(env):
    info = {"AccountsInfo": [{"Id": int(A1), "Name": "架空 1"}, {"Id": int(A2), "Name": "架空 2"}]}
    c, _ = client({"AccountsInfo/Query": info})
    out = ms.check(client=c)
    assert out["結論"].startswith("Microsoft 広告もつながった") and "Viewer" in out["段"][1]["注記"]
    assert all(s not in json.dumps(out, ensure_ascii=False) for s in (ACCESS, REFRESH, DEV))
    p = os.environ[ms.ENV_TOKEN_FILE]
    open(p, "w").write(json.dumps({"client_id": CLIENT_ID, "refresh_token": REFRESH, "developer_token": DEV}))
    out = ms.check(client=client({})[0])
    assert out["段"][1]["結果"] == "直す" and "customer_id" in out["段"][1]["理由"]


def test_端末のdiscoverは_IDと番号を並べる(env):
    info = {"AccountsInfo": [{"Id": int(A1), "Name": "架空 1", "Number": "F111AAAA", "AccountLifeCycleStatus": "Active"},
                             {"Id": int(A2), "Name": "架空 2", "Number": "F222BBBB", "AccountLifeCycleStatus": "Pause"}]}
    rows = ms.discover(client=client({"AccountsInfo/Query": info})[0])
    assert [r["ID"] for r in rows] == [A1, A2] and "F111AAAA" in rows[0]["表示 ID"] and rows[1]["状態"] == "Pause"


def test_書き換えは_知らない項目も残し_広い権限も600にし_途中のファイルを残さない(env):
    p = os.environ[ms.ENV_TOKEN_FILE]
    base = json.load(open(p))
    json.dump({**base, "memo": "本人のメモ", "nested": {"a": 1}}, open(p, "w"))
    os.chmod(p, 0o644)
    ms.save_refresh_token(NEW_REFRESH)
    saved = json.load(open(p))
    assert saved == {**base, "refresh_token": NEW_REFRESH, "memo": "本人のメモ", "nested": {"a": 1}}
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    assert sorted(x.name for x in env.iterdir() if x.is_file()) == ["ms_token.json"]
