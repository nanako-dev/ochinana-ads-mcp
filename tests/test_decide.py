"""決める（next_actions）と朝の定例（morning_routine）。本物の API には触らない。"""
import json
from datetime import date

import pytest

from ochinana_ads import decide, tools


def chk(*rows):
    return {"所見": [dict(zip(("点検", "対象", "重さ", "所見"), r)) for r in rows], "まとめ": {"所見": {}}}


def anom(*rows):
    return {"所見": [dict(zip(("点検", "対象", "重さ", "所見"), r)) for r in rows], "まとめ": {}}


def test_外れが先で_点検は運用の型の段の順に並ぶ():
    out = decide.next_actions(
        chk(("C02", "検索A / ルール", "大", "見出しが少ない"), ("C01", "検索A", "中", "成果が 0"),
            ("C06", "検索A / ルール", "小", "除外候補")),
        anom(("D1", "検索B", "大", "配信が止まった")), today=date(2026, 11, 30))
    order = [(a["点検"], a["段"]) for a in out["今やること"]]
    assert order == [("D1", "いま起きていること"), ("C01", "成果の定義"), ("C06", "絞る")]
    assert [a["点検"] for a in out["あとで"]] == ["C02"]
    assert out["誰の意見"].startswith("道具の提案（未承認）")


def test_上流の所見があれば_入札と予算は今はやらない():
    out = decide.next_actions(chk(("C10", "検索A", "大", "予算で表示を失った"), ("C04", "検索A / ルール", "小", "ずれ")),
                              None, today=date(2026, 11, 30))
    assert [a["点検"] for a in out["今やること"]] == ["C04"]
    assert "原則 1" in out["今はやらないこと"][0]["今はやらない理由"]


def test_上流が片づいていれば_入札と予算も出す():
    out = decide.next_actions(chk(("C10", "検索A", "中", "予算で表示を失った")), None, today=date(2026, 11, 30))
    assert out["今やること"][0]["段"] == "入札・予算"


def test_検証中のキャンペーンは今はやらない():
    frozen = {"検索A": ("2026-12-18", "LP の検証中")}
    out = decide.next_actions(chk(("C02", "検索A / ルール", "大", "見出しが少ない")), None, frozen=frozen, today=date(2026, 11, 30))
    assert out["今やること"].startswith("無い") and "2026-12-18" in out["今はやらないこと"][0]["今はやらない理由"]
    out = decide.next_actions(chk(("C02", "検索A / ルール", "大", "見出しが少ない")), None, frozen=frozen, today=date(2026, 12, 19))
    assert out["今やること"][0]["点検"] == "C02"  # 期限が過ぎたら戻る


def test_前の判断から14日以内は評価の期間で_外れの大だけは残る():
    dec = {"行": [{"日時": "2026-11-25T09:00:00", "対象": "検索A", "判断": "見出しを足した", "誰の判断": "運用者の承認"},
                  {"日時": "2026-11-29T09:00:00", "対象": "検索C", "判断": "案", "誰の判断": "AI の提案"}]}
    out = decide.next_actions(chk(("C02", "検索A / ルール", "中", "見出しが少ない"), ("C03", "検索C", "小", "表示オプション")),
                              anom(("D1", "検索A", "大", "止まった")), dec, today=date(2026, 11, 30))
    assert [a["点検"] for a in out["今やること"]] == ["D1", "C03"]  # AI の提案だけの記録は評価の期間を始めない
    assert "評価の期間中" in out["今はやらないこと"][0]["今はやらない理由"]


def test_next_actionsの道具は_点検と外れと記録を合わせる(monkeypatch):
    monkeypatch.setattr(tools, "run_checks", lambda *a, **k: {"対象アカウント": "1112223333（架空）", "期間": "p",
                                                             **chk(("C06", "検索A", "小", "除外候補"))})
    monkeypatch.setattr(tools, "get_anomalies", lambda *a, **k: anom())
    out = tools.next_actions("1112223333", "2026-11-01", "2026-11-28")
    assert out["今やること"][0]["点検"] == "C06" and out["単位"].startswith("提案")


def test_朝の定例は_許可リストの全部を回して記録を残し_1つの失敗で止まらない(monkeypatch, tmp_path):
    monkeypatch.setenv("OCHINANA_ADS_OUT_DIR", str(tmp_path))
    calls = []

    def fake(cid, start, end, include_lp=False, run=None):
        calls.append((cid, start, end))
        if cid == "4445556666":
            raise RuntimeError("つながらない")
        return {"対象アカウント": f"{cid}（架空）", "今やること": [{"段": "絞る", "対象": "検索A", "なぜ": "除外候補"}],
                "今はやらないこと": [], "材料": {"外れのまとめ": {}, "点検のまとめ": {}}}

    monkeypatch.setattr(tools, "next_actions", fake)
    from datetime import datetime
    out = tools.morning_routine(now=datetime(2026, 11, 30, 8, 0))
    assert [c[0] for c in calls] == list(tools.ALLOWED_CUSTOMER_IDS)
    assert calls[0][2] == "2026-11-29" and calls[0][1] == "2026-11-02"
    assert "読めなかった理由" in out["アカウント"][1]
    md = open(out["記録"]["文"], encoding="utf-8").read()
    assert "〔絞る〕検索A" in md and "読むだけ" in md
    assert json.load(open(out["記録"]["データ"], encoding="utf-8"))["見た日"] == "2026-11-29"


# ---------------- 媒体をまたぐ（Meta・GA4・Search Console）。ID・名前は全部作りもの ----------------

from ochinana_ads import site_signals  # noqa: E402

MEDIA_ENVS = ("META_ADS_TOKEN_FILE", "ADS_ALLOWED_META_ACCOUNT_IDS", "ADS_GA4_CREDENTIALS_FILE", "ADS_ALLOWED_GA4_PROPERTY_IDS",
              "ADS_GSC_CREDENTIALS_FILE", "ADS_ALLOWED_GSC_SITES")


@pytest.fixture
def no_media(monkeypatch):
    """手元に本物の設定があっても、テストでは Meta・GA4・Search Console をつながっていない状態から始める。"""
    for k in MEDIA_ENVS:
        monkeypatch.delenv(k, raising=False)
    return monkeypatch


def _connect(monkeypatch, tmp_path, env_key, env_ids, ids):
    key = tmp_path / f"{env_key}.txt"
    key.write_text("作りものの鍵", encoding="utf-8")
    monkeypatch.setenv(env_key, str(key))
    monkeypatch.setenv(env_ids, ids)


def test_Metaの点検は段に当てはまり_名前の頭の記号で引ける():
    assert decide.check_id("MC01 消化があるのに結果が 0") == "MC01"
    out = decide.next_actions(
        {"所見": [{"点検": "MC03 リンクの CTR の低い広告", "対象": "広告A", "重さ": "小", "所見": "低い", "直し方の案": ["素材を足す"],
                   "知識ベースの出どころ": {"メモ": ["35"]}},
                  {"点検": "MC01 消化があるのに結果が 0", "対象": "広告セットA", "重さ": "中", "所見": "0 件", "根拠の数字": {"結果": 0}},
                  {"点検": "MC05 結果の種類が混ざったキャンペーン", "対象": "キャンペーンA", "重さ": "小", "所見": "混ざる"}]},
        None, today=date(2026, 11, 30))
    got = [(a["点検"][:4], a["段"]) for a in out["今やること"]]
    assert got == [("MC01", "計測"), ("MC05", "成果の定義"), ("MC03", "素材")]
    assert out["今やること"][0]["根拠"] == {"結果": 0} and out["今やること"][2]["知識ベースの根拠"] == {"メモ": ["35"]}
    assert set(decide.MC_STAGE) == {"MC01", "MC02", "MC03", "MC04", "MC05"}


def test_並べ直しは_全部の媒体で外れが先_段の順で最大3つ():
    entries = [
        {"媒体": "Google 広告", "アカウント": "G", "今やること": [{"段": "素材", "点検": "C02", "重さ": "大", "対象": "検索A"}],
         "あとで": [{"段": "入札・予算", "点検": "C10", "重さ": "中", "対象": "検索A"}]},
        {"媒体": "Meta 広告", "アカウント": "M", "今やること": [{"段": "計測", "点検": "MC01 x", "重さ": "中", "対象": "広告セットA"}]},
        {"媒体": "GA4", "アカウント": "P", "今やること": [{"段": "いま起きていること", "点検": "GA02 x", "重さ": "大", "対象": "合計"},
                                                    {"段": "いま起きていること", "点検": "SC01 x", "重さ": "小", "対象": "/a"}]},
        {"媒体": "Search Console", "アカウント": "S", "今やること": "無い（…）"},
    ]
    out = decide.merge(entries)
    assert [(a["媒体"], a["点検"][:4]) for a in out["今やること"]] == [("GA4", "GA02"), ("Meta 広告", "MC01"), ("Google 広告", "C02")]
    assert [a["点検"][:4] for a in out["あとで"]] == ["C10", "SC01"]
    assert decide.merge([])["今やること"].startswith("無い")


def _ga_rows(sessions, key_events, medium="google / cpc", page="/lp-a"):
    return [{"ランディングページ": page, "参照元/メディア": medium, "セッション": sessions, "キーイベント": key_events},
            {"ランディングページ": page, "参照元/メディア": "google / organic", "セッション": 999, "キーイベント": 99}]


def test_GA4_広告の着地ページのセッションの急な減りとキーイベントの0を見つける():
    periods = {}

    def read(pid, s, e):
        periods[s] = e
        return _ga_rows(30, 0) if s == "2026-11-21" else _ga_rows(200, 20)

    out = site_signals.ga4_signals("123456", "2026-11-29", read)
    assert periods == {"2026-11-21": "2026-11-27", "2026-11-14": "2026-11-20"}  # 2 日の遅れを見込み、7 日と前の 7 日
    codes = [(f["点検"][:4], f["重さ"], f["対象"]) for f in out["所見"]]
    assert codes == [("GA02", "大", "広告の流入の合計（全部の着地ページ）"), ("GA01", "中", "広告の流入の合計（全部の着地ページ）")]
    assert "公式の数字ではない" in out["しきい値"]["GA01"]  # 自然検索の行（organic）は数えない。合計と同じページの所見は重ねない
    calm = site_signals.ga4_signals("123456", "2026-11-29", lambda pid, s, e: _ga_rows(190, 19))
    assert calm["所見"] == [] and calm["まとめ"]["問題なし"] >= 2
    few = site_signals.ga4_signals("123456", "2026-11-29", lambda pid, s, e: _ga_rows(20, 1))
    assert few["所見"] == [] and few["判定できなかったもの"]


def test_GA4_有料の形のメディアだけを広告の流入にする():
    assert site_signals.is_paid("google / cpc") and site_signals.is_paid("sns / paid_social") and site_signals.is_paid("x / ppc")
    assert not site_signals.is_paid("google / organic") and not site_signals.is_paid("(direct) / (none)")


def test_SearchConsole_クリック率の急な低下とクリックの急な減りを見つける():
    prev = [{"ページ": "https://example.com/a", "クリック": 300, "表示": 6000}, {"ページ": "https://example.com/b", "クリック": 200, "表示": 4000},
            {"ページ": "https://example.com/c", "クリック": 5, "表示": 900}]
    cur = [{"ページ": "https://example.com/a", "クリック": 90, "表示": 6000}, {"ページ": "https://example.com/b", "クリック": 60, "表示": 1500}]

    def read(site, s, e):
        assert e in ("2026-11-26", "2026-11-19")  # 3 日の遅れ
        return cur if e == "2026-11-26" else prev

    out = site_signals.gsc_signals("sc-domain:example.com", "2026-11-29", read)
    got = sorted((f["点検"][:4], f["対象"][-1]) for f in out["所見"])
    assert got == [("SC01", "a"), ("SC02", "b")]  # c はクリックが少ないので見ない
    assert all(f["重さ"] == "小" for f in out["所見"])


def test_つながっているかは_鍵と許可リストの両方で決まる(no_media, tmp_path):
    assert tools.media_status("meta") == ((), "鍵のファイルが無い（META_ADS_TOKEN_FILE）・許可リストが空（ADS_ALLOWED_META_ACCOUNT_IDS）")
    no_media.setenv("ADS_ALLOWED_META_ACCOUNT_IDS", "act_1234567")
    assert tools.media_status("meta")[0] == () and "鍵のファイルが無い" in tools.media_status("meta")[1]
    _connect(no_media, tmp_path, "META_ADS_TOKEN_FILE", "ADS_ALLOWED_META_ACCOUNT_IDS", "act_1234567")
    assert tools.media_status("meta") == (("1234567",), "")
    assert tools.media_status("google")[0] == tuple(tools.ALLOWED_CUSTOMER_IDS)


def _fake_google(monkeypatch):
    def fake(cid, start, end, include_lp=False, run=None):
        if cid == "4445556666":
            raise RuntimeError("つながらない")
        return {"対象アカウント": f"{cid}（架空）", "期間": "p", "今やること": [{"段": "素材", "点検": "C02", "重さ": "中", "対象": "検索A", "なぜ": "見出しが少ない"}],
                "今はやらないこと": [], "あとで": [], "材料": {"外れのまとめ": {}, "点検のまとめ": {}}}
    monkeypatch.setattr(tools, "next_actions", fake)


def test_朝の定例は_つながっていない媒体を読まずに書き_全部の媒体の今やることを並べる(no_media, tmp_path):
    no_media.setenv("OCHINANA_ADS_OUT_DIR", str(tmp_path))
    _fake_google(no_media)
    _connect(no_media, tmp_path, "META_ADS_TOKEN_FILE", "ADS_ALLOWED_META_ACCOUNT_IDS", "act_1234567,act_7654321")
    _connect(no_media, tmp_path, "ADS_GA4_CREDENTIALS_FILE", "ADS_ALLOWED_GA4_PROPERTY_IDS", "123456")
    from ochinana_ads import meta_reports
    seen = []

    def checks(aid, start, end, client=None, **k):
        seen.append((aid, start, end))
        if aid == "7654321":
            raise RuntimeError("Meta の 1 つが読めない")
        return {"対象アカウント": f"Meta {aid}（架空）", "期間": f"{start}〜{end}", "まとめ": {},
                "所見": [{"点検": "MC01 消化があるのに結果が 0", "対象": "広告セットA", "重さ": "中", "所見": "0 件"}]}

    no_media.setattr(meta_reports, "meta_run_checks", checks)
    no_media.setattr(meta_reports, "meta_get_anomalies", lambda aid, end="", client=None, **k: {"期間": "q", "まとめ": {}, "所見": []})
    ga = lambda pid, s, e: _ga_rows(30, 0) if s == "2026-11-21" else _ga_rows(200, 20)  # noqa: E731
    from datetime import datetime
    out = tools.morning_routine(now=datetime(2026, 11, 30, 8, 0), clients={"ga4": ga})
    assert seen[0] == ("1234567", "2026-11-16", "2026-11-29")  # Meta の点検は終わりの 14 日
    state = {s["媒体"]: s["状態"] for s in out["つながり"]}
    assert state == {"Google 広告": "つながっている", "Meta 広告": "つながっている", "GA4": "つながっている",
                     "Search Console": "つながっていない（読んでいない）"}
    top = [(a["媒体"], a["点検"][:4]) for a in out["全部の媒体の今やること"]]
    assert top == [("GA4", "GA02"), ("GA4", "GA01"), ("Meta 広告", "MC01")]
    failed = [a for a in out["アカウント"] if "読めなかった理由" in a]
    assert [a["アカウント"] for a in failed] == ["4445556666", "7654321"]  # 1 つの失敗で止まらない
    md = open(out["記録"]["文"], encoding="utf-8").read()
    assert "Search Console: つながっていない（読んでいない）" in md and "## 全部の媒体の今やること" in md and "〔計測〕" in md
    rec = json.load(open(out["記録"]["データ"], encoding="utf-8"))
    assert rec["つながり"][3]["状態"].startswith("つながっていない")


def test_どの媒体もつながっていなければ_直し方を返す(no_media):
    no_media.setattr(tools, "ALLOWED_CUSTOMER_IDS", ())
    with pytest.raises(ValueError, match="許可リストが空"):
        tools.morning_routine(end="2026-11-29")
    with pytest.raises(ValueError, match="どの媒体もつながっていない"):
        tools.next_actions_all("2026-11-01", "2026-11-29")


def test_next_actions_allは_Googleだけでも動き_既存のnext_actionsを使う(no_media):
    _fake_google(no_media)
    out = tools.next_actions_all("2026-11-01", "2026-11-29")
    assert out["全部の媒体の今やること"][0]["媒体"] == "Google 広告" and out["誰の意見"].startswith("道具の提案（未承認）")
    assert [s["状態"] for s in out["つながり"]][1:] == ["つながっていない（読んでいない）"] * 3
