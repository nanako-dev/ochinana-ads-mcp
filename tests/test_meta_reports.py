"""Meta の数字を、束・外れ・変更の前後・点検に流す部品（meta_reports）。本物の API にはつながず、模擬の応答で確かめる。ID・名前は架空。"""
import inspect
import json
import os
import urllib.parse
from datetime import date, timedelta

import pytest

from ochinana_ads import meta, meta_reports as mr, numcheck, tools

TOKEN = "EAAfakeTokenValueShouldNeverAppear0123456789"
A1, A2, OTHER = "1111111111", "2222222222", "9999999999"
TODAY = date(2026, 11, 30)
LINK = "actions:link_click"
BUY = "actions:offsite_conversion.fb_pixel_purchase"


@pytest.fixture()
def env(tmp_path, monkeypatch):
    f = tmp_path / "meta_token.txt"
    f.write_text(TOKEN + "\n", encoding="utf-8")
    os.chmod(f, 0o600)
    monkeypatch.setenv(meta.ENV_TOKEN_FILE, str(f))
    monkeypatch.setenv(meta.ENV_ALLOWED, f"act_{A1}, {A2}")
    monkeypatch.setenv("OCHINANA_ADS_OUT_DIR", str(tmp_path / "out"))
    return tmp_path


def res(kind, n):
    return [{"indicator": kind, "values": [{"value": str(n)}]}]


def day(d, camp="c1", name="架空キャンペーン A", imp=1000, link=40, spend=1000, results=5, kind=BUY, **kw):
    r = {"account_currency": "JPY", "campaign_id": camp, "campaign_name": name, "adset_id": f"{camp}s", "adset_name": f"{name} の広告セット",
         "objective": "OUTCOME_SALES", "optimization_goal": "OFFSITE_CONVERSIONS", "date_start": d, "date_stop": d,
         "impressions": str(imp), "reach": str(imp // 2), "clicks": str(link * 2), "inline_link_clicks": str(link),
         "spend": str(spend)}
    if results is not None:
        r["results"] = res(kind, results)
    r.update(kw)
    return r


class FakeMeta:
    """GET の記録と、決めた応答を返す。insights は level と time_range で行を選ぶ（日別の行は日付で絞る）。"""

    def __init__(self, daily=(), period=None, account=None, campaigns=None):
        self.daily, self.period = list(daily), period or {}
        self.account = account if account is not None else {"name": "架空の広告アカウント", "currency": "JPY", "timezone_name": "Asia/Tokyo"}
        self.campaigns = campaigns
        self.calls = []

    def __call__(self, url, headers):
        self.calls.append((url, dict(headers)))
        u = urllib.parse.urlparse(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        body = None
        if u.path.endswith("/insights"):
            tr = json.loads(q["time_range"])
            if q.get("time_increment") == "1":
                rows = [r for r in self.daily if tr["since"] <= r["date_start"] <= tr["until"]]
            else:
                rows = self.period.get(q["level"], [])
            body = {"data": rows}
        elif u.path.endswith("/campaigns"):
            body = self.campaigns if self.campaigns is not None else {"error": {"message": "no", "code": 200}}
        elif u.path.endswith(f"/act_{A1}"):
            body = self.account
        if body is None:
            return 404, {}, json.dumps({"error": {"message": "not found", "code": 100}}).encode()
        status = 403 if "error" in body else 200
        return status, {}, json.dumps(body).encode()


def client(**kw):
    fake = FakeMeta(**kw)
    return meta.Client(fetch=fake, sleep=lambda s: None), fake


def dates(start, n):
    s = date.fromisoformat(start)
    return [(s + timedelta(days=i)).isoformat() for i in range(n)]


# ---------------- 守り ----------------

def test_呼ぶのはmetaのClientのGETだけで_書き込みの呼び方が無い():
    src = inspect.getsource(mr)
    for word in ("urlopen(", "requests.", "http_get(", ".post(", "method=\"POST\"", "anthropic", "openai"):
        assert word not in src
    assert "meta.require_allowed" in src


@pytest.mark.parametrize("call", [
    lambda c: mr.report_numbers_meta(OTHER, "2026-11-01", "2026-11-07", client=c, today=TODAY),
    lambda c: mr.meta_get_anomalies(OTHER, client=c, today=TODAY),
    lambda c: mr.meta_measure_effect(OTHER, "2026-11-10", client=c, today=TODAY),
    lambda c: mr.meta_run_checks(OTHER, "2026-11-01", "2026-11-07", client=c, today=TODAY),
])
def test_許可リストに無いIDは_APIを呼ぶ前に断る(env, call):
    c, fake = client()
    with pytest.raises(ValueError, match="許可リストに無い"):
        call(c)
    assert fake.calls == []


def test_鍵は返り値にも保存した束にも出ない(env):
    rows = [day(d) for d in dates("2026-10-25", 14)]
    c, fake = client(daily=rows)
    out = mr.report_numbers_meta(A1, "2026-11-01", "2026-11-07", client=c, today=TODAY)
    assert TOKEN not in json.dumps(out, ensure_ascii=False)
    assert TOKEN not in open(out["保存先"], encoding="utf-8").read()
    assert all(TOKEN not in u and "access_token" not in u for u, _ in fake.calls)


def test_円以外のアカウントは断る(env):
    c, _ = client(daily=[day("2026-11-01", account_currency="USD")], account={"currency": "USD"})
    with pytest.raises(ValueError, match="USD"):
        mr.report_numbers_meta(A1, "2026-11-01", "2026-11-07", client=c, today=TODAY)


# ---------------- 1. 行の変換と、CV に当てる結果 ----------------

def test_生の行は共通の形になり_クリックはリンククリックで_結果を数える():
    rows = mr.to_report_rows([day("2026-11-01", link=40, results=3), day("2026-11-01", camp="c2", name="架空 B", results=None)])
    a = next(r for r in rows if r["key"] == "c1")
    assert (a["impressions"], a["clicks"], a["cost"], a["conversions"], a["value"]) == (1000, 40, 1000.0, 3.0, 0.0)
    assert a["media"] == "Meta" and a["result_kind"] == BUY
    b = next(r for r in rows if r["key"] == "c2")
    assert b["conversions"] == 0 and b["result_kind"] == ""
    assert set(mr.strip_rows(rows)[0]) == {"date", "key", "name", "media", "impressions", "clicks", "cost", "conversions", "value"}
    ad = mr.to_report_rows([day("2026-11-01")], level="adset")[0]
    assert ad["key"] == "c1s" and " / " in ad["name"]


def test_結果の種類が混ざると足さずに断り_種類を選べばその対象だけで作る():
    rows = mr.to_report_rows([day("2026-11-01", results=3), day("2026-11-01", camp="c2", name="架空 B", kind=LINK, results=40, spend=500),
                              day("2026-11-01", camp="c3", name="架空 C", results=None, spend=50)])
    with pytest.raises(ValueError, match="足さない") as ei:
        mr.pick_result_kind(rows)
    assert BUY in str(ei.value) and LINK in str(ei.value) and "result_kind" in str(ei.value)
    kept, info = mr.pick_result_kind(rows, BUY)
    assert {r["key"] for r in kept} == {"c1", "c3"}  # 種類の分からない c3 は残す
    assert info["外した費用（円）"] == 500 and info["外した対象（費用の多い順）"][0]["結果の種類"] == LINK
    with pytest.raises(ValueError, match="無い"):
        mr.pick_result_kind(rows, "actions:lead")


def test_1つの行の中で種類が混ざる結果も_足さない():
    mixed = [{"indicator": BUY, "values": [{"value": "1"}]}, {"indicator": LINK, "values": [{"value": "9"}]}]
    r = day("2026-11-01", results=None)
    r["results"] = mixed
    rows = mr.to_report_rows([r])
    assert rows[0]["result_mixed"] and rows[0]["conversions"] == 0
    with pytest.raises(ValueError, match="足さない"):
        mr.pick_result_kind(rows)


# ---------------- 1. レポートの数字の束 ----------------

def test_束はCSVの束と同じ形で_保存され_文章の突き合わせに使える(env):
    cur = [day(d, spend=1000, results=5) for d in dates("2026-11-01", 7)]
    prev = [day(d, spend=800, results=4) for d in dates("2026-10-25", 7)]
    c, fake = client(daily=cur + prev)
    b = mr.report_numbers_meta(A1, "2026-11-01", "2026-11-07", client=c, today=TODAY)
    for k in ("束ID", "合計", "要因の分解", "内訳", "日別", "表", "成果の遅れ", "条件", "指標の定義", "保存先"):
        assert k in b
    t = {r["指標"]: r for r in b["合計"]}
    assert t["費用"]["今"] == 7000 and t["費用"]["前"] == 5600 and t["コンバージョン"]["今"] == 35
    assert t["クリック数"]["今"] == 280 and t["コンバージョン単価"]["今"] == 200
    assert "ROAS" not in t  # 値が無いので出さない
    assert b["CV に当てた結果"]["CV に当てた結果の種類"] == BUY
    assert "結果" in b["Meta の注記"] and "計上日" in b["Meta の注記"]
    assert any("リンククリック" in n for n in b["注意"]) and any("mixed" in n for n in b["注意"])
    defs = {d["指標"]: d["定義"] for d in b["指標の定義"]}
    assert "inline_link_clicks" in defs["クリック数"] and "結果" in defs["コンバージョン"]
    assert b["条件"]["入口"].startswith("Meta 広告の Insights API")
    q = [dict(urllib.parse.parse_qsl(urllib.parse.urlparse(u).query)) for u, _ in fake.calls if "/insights" in u]
    assert len(q) == 2 and all(x["time_increment"] == "1" and x["level"] == "campaign" for x in q)
    saved = numcheck.load_file(b["束ID"])
    assert saved["元の行"] and set(saved["元の行"][0]) == {"date", "key", "name", "media", "impressions", "clicks", "cost",
                                                         "conversions", "value"}
    ok = tools.report_number_check("費用は 7,000 円で、前の 5,600 円から増えた。コンバージョンは 35 件。", b["束ID"])
    assert ok["直すもの"] == [] and len(ok["一致"]) >= 3
    bad = tools.report_number_check("費用は 7,100 円だった。", b["束ID"])
    assert [x["結果"] for x in bad["直すもの"]] == ["束に無い"]


def test_束は結果の種類が混ざると作らず_result_kindで選べる(env):
    rows = [day(d) for d in dates("2026-11-01", 7)] + [day(d, camp="c2", name="架空 B", kind=LINK, results=30) for d in dates("2026-11-01", 7)]
    c, _ = client(daily=rows)
    with pytest.raises(ValueError, match="足さない"):
        mr.report_numbers_meta(A1, "2026-11-01", "2026-11-07", client=c, today=TODAY)
    b = mr.report_numbers_meta(A1, "2026-11-01", "2026-11-07", result_kind=LINK, client=c, today=TODAY)
    assert {r["対象"] for r in b["内訳"]} == {"架空 B"} and b["CV に当てた結果"]["外した対象の数"] == 1
    assert b["絞り込み（結果の種類）"] == LINK


def test_束はキャンペーンIDで絞れて_広告セットの内訳も作れる(env):
    rows = [day(d, camp="101") for d in dates("2026-11-01", 7)] + [day(d, camp="202", name="架空 B", kind=LINK, results=30) for d in dates("2026-11-01", 7)]
    c, _ = client(daily=rows)
    b = mr.report_numbers_meta(A1, "2026-11-01", "2026-11-07", campaign_id="202", level="adset", client=c, today=TODAY)
    assert b["絞り込み"] == "キャンペーン ID 202" and len(b["内訳"]) == 1 and " / " in b["内訳"][0]["対象"]
    assert any("比較期間" in n and "行が無い" in n for n in b["注意"])
    with pytest.raises(ValueError, match="level"):
        mr.report_numbers_meta(A1, "2026-11-01", "2026-11-07", level="ad", client=c, today=TODAY)


def test_束の期間の誤りを断る(env):
    c, fake = client()
    with pytest.raises(ValueError, match="昨日"):
        mr.report_numbers_meta(A1, "2026-11-25", "2026-11-30", client=c, today=TODAY)
    with pytest.raises(ValueError, match="重なっている"):
        mr.report_numbers_meta(A1, "2026-11-01", "2026-11-07", compare_start="2026-11-05", compare_end="2026-11-10",
                               client=c, today=TODAY)
    assert not [u for u, _ in fake.calls if "/insights" in u]


# ---------------- 2. 外れ ----------------

def _steady(n_days=40, end="2026-11-29", camp="c1", name="架空キャンペーン A", **kw):
    e = date.fromisoformat(end)
    return [day((e - timedelta(days=i)).isoformat(), camp=camp, name=name, **kw) for i in range(n_days)]


def test_外れは成果を2日前で見て_直近の結果の少なさを0件と言わない(env):
    rows = _steady(results=3)
    for r in rows:
        if r["date_start"] >= "2026-11-28":  # 直近 2 日は遅れで 0 件
            r["results"] = res(BUY, 0)
    c, fake = client(daily=rows, campaigns={"data": [{"id": "c1", "name": "架空キャンペーン A", "effective_status": "ACTIVE"}]})
    out = mr.meta_get_anomalies(A1, client=c, today=TODAY)
    assert out["まとめ"]["所見"] == {"大": 0, "中": 0, "小": 0}
    conv = [r for r in out["所見"] + out["判定できなかったもの"]]
    assert not [r for r in conv if r["点検"].startswith("成果")]
    assert "成果は 2026-11-27" in out["期間"] and any("2 日前" in n for n in out["注記"])
    q = [dict(urllib.parse.parse_qsl(urllib.parse.urlparse(u).query)) for u, _ in fake.calls if "/insights" in u][0]
    assert json.loads(q["time_range"]) == {"since": "2026-10-30", "until": "2026-11-29"}
    assert all("/campaigns" not in u or "effective_status" in u for u, _ in fake.calls)


def test_外れは結果0件が続けば大で_確かめることはMetaの点検表から(env):
    rows = _steady(results=3)
    for r in rows:
        if r["date_start"] >= "2026-11-24":
            r["results"] = res(BUY, 0)
    c, _ = client(daily=rows, campaigns={"data": [{"id": "c1", "effective_status": "ACTIVE"}]})
    out = mr.meta_get_anomalies(A1, client=c, today=TODAY)
    f = [r for r in out["所見"] if r["点検"].startswith("成果")]
    assert f and f[0]["重さ"] == "大" and f[0]["成果を見た日"] == "2026-11-27"
    assert "イベントマネージャ" in f[0]["確かめること"] and "media='meta'" in f[0]["原因を切り分けるには"]
    assert f[0]["誰の意見"] == "AI の提案（未承認）"


def test_外れは表示0なら配信の停止で_止めたキャンペーンは対象外(env):
    rows = _steady(results=3) + _steady(camp="c2", name="架空 B", results=3)
    for r in rows:
        if r["date_start"] == "2026-11-29":
            r["impressions"], r["inline_link_clicks"], r["spend"] = "0", "0", "0"
    camps = {"data": [{"id": "c1", "effective_status": "ACTIVE"}, {"id": "c2", "effective_status": "PAUSED"}]}
    c, _ = client(daily=rows, campaigns=camps)
    out = mr.meta_get_anomalies(A1, client=c, today=TODAY)
    stop = [r for r in out["所見"] if r["点検"] == "配信の停止（表示 0）"]
    assert [r["対象"] for r in stop] == ["架空キャンペーン A"] and stop[0]["重さ"] == "大"
    assert "effective_status" in stop[0]["確かめること"]
    assert any("架空 B（PAUSED）" in n for n in out["注記"])
    assert not [r for r in out["所見"] if r["点検"].startswith("D")]  # Google の番号は出さない


def test_外れは配信の状態が読めなくても止めず_注記する(env):
    c, _ = client(daily=_steady(results=3))
    out = mr.meta_get_anomalies(A1, client=c, today=TODAY)
    assert any("effective_status" in n and "読めなかった" in n for n in out["注記"])


def test_外れは結果の種類が混ざるアカウント全体の成果を判定しない(env):
    rows = _steady(results=3) + _steady(camp="c2", name="架空 B", kind=LINK, results=30)
    c, _ = client(daily=rows)
    out = mr.meta_get_anomalies(A1, level="account", client=c, today=TODAY)
    u = [r for r in out["判定できなかったもの"] if r["点検"].startswith("成果")]
    assert u and "混ざる" in u[0]["理由"]


def test_外れの遅れは2日より短くできない(env):
    with pytest.raises(ValueError, match="conv_lag_days"):
        mr.meta_get_anomalies(A1, conv_lag_days=1, client=client()[0], today=TODAY)


# ---------------- 2. 変更の前後 ----------------

def test_変更の前後は因果と言わず_Metaの名前で返す(env):
    rows = [day(d, link=40, results=5) for d in dates("2026-10-27", 14)] + \
           [day(d, link=80, results=10) for d in dates("2026-11-11", 14)]
    c, _ = client(daily=rows)
    out = mr.meta_measure_effect(A1, "2026-11-10", lag_days=0, client=c, today=TODAY)
    assert "因果の判定ではない" in out["これは何か"] and "原因だとは言えない" in out["注記"][0]
    names = [r["指標"] for r in out["合計"]]
    assert "リンククリック" in names and "結果の件数" in names and "結果の単価（円）" in names
    assert "クリック数" not in names and "コンバージョン数" not in names
    link = next(r for r in out["合計"] if r["指標"] == "リンククリック")
    assert link["前（合計）"] == 560 and link["後（合計）"] == 1120 and "偶然の範囲を超える差（上）" in link["判定"]
    assert out["キャンペーンごと"][0]["結果の種類"] == BUY
    assert "アクティビティ履歴" in out["注記"][0]


def test_変更の前後はアカウント全体で結果の種類が混ざると成果を判定しない(env):
    rows = [day(d) for d in dates("2026-10-27", 28)] + [day(d, camp="c2", name="架空 B", kind=LINK, results=30) for d in dates("2026-10-27", 28)]
    c, _ = client(daily=rows)
    out = mr.meta_measure_effect(A1, "2026-11-10", level="account", lag_days=0, client=c, today=TODAY)
    r = next(x for x in out["合計"] if x["指標"] == "結果の件数")
    assert r["判定"] == "判定できない" and "混ざる" in r["理由"]
    assert "キャンペーンごと" not in out
    assert any("混ざる" in n for n in out["注記"])


def test_変更の前後は成果の遅れの日を外す(env):
    rows = [day(d) for d in dates("2026-11-01", 29)]
    c, _ = client(daily=rows)
    out = mr.meta_measure_effect(A1, "2026-11-20", days_before=7, days_after=7, client=c, today=TODAY)
    assert out["条件"]["成果を確定とみなした最後の日"] == "2026-11-22"
    assert any("未確定" in n for n in out["注記"])
    with pytest.raises(ValueError, match="今日"):
        mr.meta_measure_effect(A1, "2026-11-30", client=c, today=TODAY)


# ---------------- 3. 点検 ----------------

def ps(name, camp="c1", imp=10000, link=200, spend=10000, results=20, kind=BUY, goal="OFFSITE_CONVERSIONS",
       objective="OUTCOME_SALES", frequency="1.5", **kw):
    r = {"account_currency": "JPY", "campaign_id": camp, "campaign_name": f"架空キャンペーン {camp}", "adset_id": name, "adset_name": name,
         "ad_id": name, "ad_name": name, "objective": objective, "optimization_goal": goal, "impressions": str(imp),
         "inline_link_clicks": str(link), "spend": str(spend), "frequency": frequency}
    if results is not None:
        r["results"] = res(kind, results)
    r.update(kw)
    return r


def run_checks(env_adsets, env_ads, start="2026-11-16", end="2026-11-22", **kw):
    c, fake = client(period={"adset": env_adsets, "ad": env_ads})
    return mr.meta_run_checks(A1, start, end, client=c, today=TODAY, **kw), fake


def found(out, prefix):
    return [r for r in out["所見"] if r["点検"].startswith(prefix)]


def names(items):
    """対象の名前は「キャンペーン / 広告セット（/ 広告）」。末尾の名前で比べる。"""
    return [x["対象"].split(" / ")[-1] for x in items]


def test_点検は5つで_しきい値と出どころを並べる(env):
    out, fake = run_checks([ps("架空セット 1", results=60)], [ps("架空広告 1")])
    assert [x["点検"][:4] for x in out["点検の一覧"]] == ["MC01", "MC02", "MC03", "MC04", "MC05"]
    for x in out["点検の一覧"]:
        assert x["しきい値"] and x["知識ベース"] and x["rules の id"]
    assert sum("公式の数字ではない" in x["しきい値"] for x in out["点検の一覧"]) >= 3
    levels = [dict(urllib.parse.parse_qsl(urllib.parse.urlparse(u).query)).get("level") for u, _ in fake.calls if "/insights" in u]
    assert levels == ["adset", "ad"]
    assert all("time_increment" not in u for u, _ in fake.calls)
    assert "frequency" in dict(urllib.parse.parse_qsl(urllib.parse.urlparse(fake.calls[1][0]).query))["fields"]


def test_MC01_消化があるのに結果が0なら_同じ最適化の単価の3倍で所見(env):
    adsets = [ps("架空セット 1", spend=10000, results=20), ps("架空セット 2", spend=2000, results=0),
              ps("架空セット 3", spend=1000, results=0)]
    out, _ = run_checks(adsets, [])
    f = found(out, "MC01")
    assert names(f) == ["架空セット 2"]  # 単価 500 円 × 3 = 1,500 円を超えたものだけ
    x = f[0]
    assert x["重さ"] == "中" and x["根拠の数字"]["比べた単価（円）"] == 500 and x["誰の意見"] == "AI の提案（未承認）"
    assert "イベントマネージャ" in x["直し方の案"][0]
    src = x["知識ベースの出どころ"]
    assert any("35_" in m for m in src["メモ"]) and "公式の数字ではない" in src["しきい値"] and "引いた行" in src


def test_MC01_比べる単価が無ければ判定できないと言い_target_cpaで判定する(env):
    out, _ = run_checks([ps("架空セット 1", spend=5000, results=0)], [])
    assert [r for r in out["判定できなかったもの"] if r["点検"].startswith("MC01")]
    out, _ = run_checks([ps("架空セット 1", spend=5000, results=0)], [], target_cpa_yen=1000)
    assert found(out, "MC01")[0]["根拠の数字"]["比べた単価の出どころ"] == "target_cpa_yen"


def test_MC02_週50件に届かない広告セット(env):
    out, _ = run_checks([ps("架空セット 1", results=20), ps("架空セット 2", results=140)], [], start="2026-11-09", end="2026-11-22")
    f = found(out, "MC02")
    assert names(f) == ["架空セット 1"] and f[0]["根拠の数字"]["1 週間あたり"] == 10.0
    assert "M-学習-002" in f[0]["知識ベースの出どころ"]["rules の id"]
    assert "公式の数字" in f[0]["知識ベースの出どころ"]["しきい値"]
    out, _ = run_checks([ps("架空セット 1", results=20)], [], start="2026-11-20", end="2026-11-22")
    assert [r for r in out["判定できなかったもの"] if r["点検"].startswith("MC02")]


def test_MC03_リンクのCTRの低い広告を_同じ目的の中で比べる(env):
    ads = [ps("架空広告 低", imp=10000, link=30), ps("架空広告 並 1", imp=10000, link=200), ps("架空広告 並 2", imp=10000, link=220),
           ps("架空広告 少", imp=300, link=0), ps("架空広告 認知", imp=10000, link=5, objective="OUTCOME_AWARENESS")]
    out, _ = run_checks([], ads)
    f = found(out, "MC03")
    assert names(f) == ["架空広告 低"]
    assert f[0]["根拠の数字"]["リンクの CTR（%）"] == 0.3 and f[0]["根拠の数字"]["ほかの広告のリンクの CTR（%）"] == 2.07  # 表示の少ない広告も、比べる相手には入る
    assert "関連度診断" in f[0]["直し方の案"][1]
    assert not [r for r in out["所見"] + out["判定できなかったもの"] if r["対象"].endswith("架空広告 少")]  # 表示 500 回未満は見ない
    assert [r for r in out["判定できなかったもの"] if r["対象"].endswith("架空広告 認知")]  # 比べる相手が無い


def test_MC04_頻度の高い広告セットと_長い期間では判定しない(env):
    out, _ = run_checks([ps("架空セット 1", frequency="3.4", results=60), ps("架空セット 2", frequency="1.8", results=60)], [])
    f = found(out, "MC04")
    assert names(f) == ["架空セット 1"] and f[0]["根拠の数字"]["フリークエンシー"] == 3.4
    assert "M-計測-259" in f[0]["知識ベースの出どころ"]["rules の id"]
    out, _ = run_checks([ps("架空セット 1", frequency="6.0", results=200)], [], start="2026-10-23", end="2026-11-22")
    assert not found(out, "MC04") and [r for r in out["判定できなかったもの"] if r["点検"].startswith("MC04")]


def test_MC05_結果の種類が混ざったキャンペーン(env):
    adsets = [ps("架空セット 1", camp="c1", results=60), ps("架空セット 2", camp="c1", kind=LINK, results=300),
              ps("架空セット 3", camp="c2", results=60)]
    out, _ = run_checks(adsets, [])
    f = found(out, "MC05")
    assert [x["対象"] for x in f] == ["架空キャンペーン c1"] and set(f[0]["根拠の数字"]["結果の種類"]) == {BUY, LINK}
    assert f[0]["監査の重大度（35 §2-6）"] == "整"


def test_点検の期間の誤りと_配信の無い期間(env):
    with pytest.raises(ValueError, match="昨日"):
        run_checks([], [], start="2026-11-24", end="2026-11-30")
    out, _ = run_checks([], [])
    assert out["まとめ"]["所見"] == {"大": 0, "中": 0, "小": 0} and any("配信のある広告セットが無い" in n for n in out["注記"])


def test_Insightsのfieldsにfrequencyがある():
    assert "frequency" in meta.INSIGHT_FIELDS
