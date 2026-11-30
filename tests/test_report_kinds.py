"""レポートの型: 月次（report_monthly）と社外に出す用（report_external）。本物の API は呼ばない（模擬の行）。見本は架空。"""
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from ochinana_ads import config, decisions, numcheck, report, report_kinds as rk, templates, tools

TODAY = date(2026, 11, 19)   # 木曜。先月は 2026-10、先週は 11/09〜11/15
JST = timezone(timedelta(hours=9))
CID = "1112223333"
CUSTOMER = NS(customer=NS(id=1112223333, descriptive_name="架空の店", currency_code="JPY", time_zone="Asia/Tokyo", manager=False))


def E(name):
    return NS(name=name)


def api_row(cid, name, d, imp, clicks, yen, conv):
    return NS(campaign=NS(id=cid, name=name, status=E("ENABLED"), advertising_channel_type=E("SEARCH")),
              campaign_budget=NS(amount_micros=3000 * 1_000_000), segments=NS(date=d.isoformat()),
              metrics=NS(impressions=imp, clicks=clicks, cost_micros=yen * 1_000_000, conversions=conv,
                         conversions_value=0.0))


def _days(lo, hi):
    return [lo + timedelta(days=i) for i in range((hi - lo).days + 1)]


ROWS = []
for _d in _days(date(2025, 10, 1), date(2025, 10, 31)) + _days(date(2026, 9, 1), date(2026, 11, 18)):
    _i = _d.toordinal()
    ROWS.append(api_row(1, "架空_検索_A", _d, 900 + _i % 7 * 20, 40 + _i % 5, 1400 + _i % 3 * 50, float(_i % 3 == 0)))
    ROWS.append(api_row(2, "架空_検索_B", _d, 300 + _i % 4 * 10, 12 + _i % 3, 500 + _i % 2 * 40, float(_i % 4 == 0)))


def fake_run(seen):
    def run(customer_id, query):
        assert query.startswith("SELECT ")
        seen.append(query)
        resource = query.split(" FROM ")[1].split()[0]
        if resource == "customer":
            return [CUSTOMER]
        if resource != "campaign":
            return []
        if "BETWEEN '" not in query:
            return ROWS[:1]
        lo = query.split("BETWEEN '")[1][:10]
        hi = query.split("AND '")[1][:10]
        return [r for r in ROWS if lo <= r.segments.date <= hi]
    return run


CHECKS = {"まとめ": {"所見": {"大": 0, "中": 1, "小": 0}, "判定できない": 0, "問題なし": 5},
          "所見": [{"点検": "C06", "対象": "架空_検索_A", "重さ": "中", "所見": "クリックが無い検索語句が 4 個。",
                  "根拠": {"検索語句の数": 4},
                  "直し方の案": [{"順": 1, "種類": "品質", "案": "合わない語を除外語句にする案を作る。"}]}],
          "判定できなかったもの": []}


@pytest.fixture(autouse=True)
def _fresh(tmp_path, monkeypatch):
    tools._accounts.clear()
    monkeypatch.setenv(config.ENV_OUT_DIR, str(tmp_path / "out"))
    monkeypatch.setenv(decisions.ENV_LOG_DIR, str(tmp_path / "log"))
    monkeypatch.setattr(tools, "run_checks", lambda *a, **k: CHECKS)
    yield
    tools._accounts.clear()


def monthly(**kw):
    seen = []
    return rk.report_monthly(CID, run=fake_run(seen), today=TODAY, **kw), seen


def external(**kw):
    return rk.report_external(CID, run=fake_run([]), today=TODAY, **kw)


def write_csv(tmp_path):
    lines = ["日,キャンペーン,表示回数,クリック数,費用,コンバージョン"]
    for r in ROWS:
        m = r.metrics
        lines.append(f"{r.segments.date},{r.campaign.name},{m.impressions},{m.clicks},{m.cost_micros // 1_000_000},{m.conversions}")
    p = tmp_path / "架空の書き出し.csv"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(p)


# ---------------- 期間 ----------------

def test_期間_先月と前の月と前年同月と_月曜始まりの週():
    assert rk.month_range("", TODAY) == (date(2026, 10, 1), date(2026, 10, 31))
    assert rk.prev_month(date(2026, 10, 1)) == (date(2026, 9, 1), date(2026, 9, 30))
    assert rk.yoy_month(date(2024, 2, 1)) == (date(2023, 2, 1), date(2023, 2, 28))
    assert rk.month_range("2026-1", date(2026, 3, 1)) == (date(2026, 1, 1), date(2026, 1, 31))
    assert rk.last_week(TODAY) == (date(2026, 11, 9), date(2026, 11, 15))
    assert rk.last_week(date(2026, 11, 16)) == (date(2026, 11, 9), date(2026, 11, 15))   # 月曜は前の日曜まで
    spans = rk.week_spans(date(2026, 10, 1), date(2026, 10, 31))
    assert spans[0] == (date(2026, 10, 1), date(2026, 10, 4)) and spans[-1] == (date(2026, 10, 26), date(2026, 10, 31))
    assert sum((b - a).days + 1 for a, b in spans) == 31


def test_月次_終わっていない月と形の違う月は断る():
    with pytest.raises(ValueError, match="まだ終わっていない"):
        rk.month_range("2026-11", TODAY)
    with pytest.raises(ValueError, match="YYYY-MM"):
        rk.month_range("2026/10", TODAY)


def test_許可していないアカウントとどちらも無い入口はAPIの前に断る():
    def run(customer_id, query):
        raise AssertionError("API を呼んではいけない")

    with pytest.raises(ValueError, match="許可リスト"):
        rk.report_monthly("1234567890", run=run, today=TODAY)
    with pytest.raises(ValueError, match="許可リスト"):
        rk.report_external("1234567890", run=run, today=TODAY)
    with pytest.raises(ValueError, match="どちらか 1 つ"):
        rk.report_monthly("", run=run, today=TODAY)
    with pytest.raises(ValueError, match="どちらか 1 つ"):
        rk.report_external(CID, csv_path="x.csv", run=run, today=TODAY)


# ---------------- 月次 ----------------

def test_月次_既定は先月で_前の月と前年同月と比べ_節と表がそろう():
    out, seen = monthly(target_cpa_yen=1200)
    assert list(out)[:3] == ["対象アカウント", "期間", "単位"]
    assert out["期間"].startswith("対象の月: 2026-10-01〜2026-10-31／前の月: 2026-09-01〜2026-09-30／前年同月: 2025-10-01〜2025-10-31")
    md = out["骨組み"]
    heads = re.findall(r"(?m)^## \d+\. (.+)$", md)
    assert heads == [x["名前"] for x in templates.MONTHLY["節"]]
    assert heads[:3] == ["要約", "結論", "次にやること"]   # 1 枚目は要約・結論・次にやること
    assert "| 指標 | 対象の月（2026-10） | 前の月（2026-09） | 増減 | 前年同月（2025-10） | 前年同月比 |" in md
    assert "目標 1,200 円 に対して" in md
    assert Path(out["骨組みの保存先"]).read_text(encoding="utf-8") == md
    assert any("2025-10-01" in q for q in seen) and all(q.startswith("SELECT ") for q in seen)
    # 変更の履歴は過去 30 日まで（11/19 から見て 10/21 以降だけ読む）
    assert any("2026-10-21〜2026-10-31 だけ" in n for n in out["注意"])


def test_月次_表は合計と週ごととキャンペーン別に指標を全部並べる():
    out, _ = monthly()
    md = out["骨組み"]
    data = numcheck.load_file(out["束ID"])
    b = data["束"]
    for key in ("合計", "前年同月", "週別", "内訳", "日別"):
        table = b["表"][key]
        for m in ("表示回数", "クリック数", "クリック率", "クリック単価", "費用", "コンバージョン", "コンバージョン率", "コンバージョン単価"):
            assert m in table, (key, m)
        assert table in md
    assert [w["期間"] for w in b["週別"]][0] == "2026-10-01〜2026-10-04" and len(b["週別"]) == 5
    assert b["型"] == {"名前": "月次の運用レポート", "社外": False, "期間の呼び名": ["対象の月", "前の月", "前の月"]}
    assert b["前年同月との比べ"]["行の数"] == 62 and data["前年同月の行"]
    # 週ごとの合計は月の合計と同じ（数字の定義がそろっている）
    total = next(r for r in b["合計"] if r["指標"] == "費用")["今"]
    assert sum(w["費用"] for w in b["週別"]) == total


def test_月次_骨組みの数字は全部束と突き合う():
    decisions.log_decision(CID, "見出しを 3 本足す", "所見から", "運用者の承認", now=datetime(2026, 10, 10, 10, 0, tzinfo=JST))
    out, _ = monthly(target_cpa_yen=1200, plan_cost_yen=70000, plan_conversions=40)
    r = tools.report_number_check(out["骨組み"], out["束ID"])
    assert r["結果"] == "全部一致", r["直すもの"]
    assert out["材料の数"]["月の中の判断の記録"] == 1 and out["材料の数"]["束に足した数字"] > 0
    assert "2026-10-10 見出しを 3 本足す（運用者の承認）。評価の時期: 来ている" in out["骨組み"]
    assert out["次にやることの候補"][0]["段"] == "絞る"


def test_月次_前年同月の差と増減率も束に入る_書き間違いは捕まる():
    out, _ = monthly()
    b = numcheck.load_file(out["束ID"])["束"]
    cost = next(r for r in b["前年同月との比べ"]["合計"] if r["指標"] == "費用")
    ok = f"費用は前年同月の {cost['前']:,} 円から {cost['増減率（%）']:+.1f}%。"
    assert tools.report_number_check(ok, out["束ID"])["結果"] == "全部一致"
    bad = f"費用は前年同月の {cost['前'] + 1000:,} 円から。"
    assert tools.report_number_check(bad, out["束ID"])["件数"]["束に無い"] == 1


def test_月次_呼び出しは差し替えられる():
    calls = []

    def numbers(*a, **k):
        calls.append(("束", a, k["compare_start"], k["compare_end"]))
        return tools.report_numbers(*a, **k)

    def fetch_rows(cid, lo, hi, run):
        calls.append(("前年", lo, hi))
        return []

    out = rk.report_monthly(CID, run=fake_run([]), today=TODAY, numbers=numbers, fetch_rows=fetch_rows, include_checks=False)
    assert calls[0][2:] == ("2026-09-01", "2026-09-30") and calls[1] == ("前年", "2025-10-01", "2025-10-31")
    assert "- 前年同月は実績なし（比べられない）" in out["骨組み"]
    assert tools.report_number_check(out["骨組み"], out["束ID"])["結果"] == "全部一致"


def test_月次_CSVの束でも同じ骨組みが作れる(tmp_path):
    out = rk.report_monthly(csv_path=write_csv(tmp_path), media="Google 広告", today=TODAY)
    md = out["骨組み"]
    assert "## 1. 要約" in md and "## 5. 週ごと" in md and "前年同月（2025-10）" in md
    assert "CSV の束なので、変更の履歴と判断の記録は見ていない" in md
    assert tools.report_number_check(md, out["束ID"])["結果"] == "全部一致"
    # API の束と同じ数字（同じ行を CSV で渡したので）
    api, _ = monthly()
    a = {r["指標"]: r["今"] for r in numcheck.load_file(api["束ID"])["束"]["合計"]}
    c = {r["指標"]: r["今"] for r in numcheck.load_file(out["束ID"])["束"]["合計"]}
    assert a == c


# ---------------- 社外に出す用 ----------------

def test_社外_週の既定は先週の月曜から日曜_本文に道具の言葉が無い():
    out = external(target_cpa_yen=1200)
    assert out["期間"].startswith("今: 2026-11-09〜2026-11-15（7 日）／比べる相手: 前の週 2026-11-02〜2026-11-08（7 日）")
    md = out["骨組み"]
    heads = re.findall(r"(?m)^## \d+\. (.+)$", md)
    assert heads == ["要約", "結論", "次にやること", "数字の合計", "日ごと", "キャンペーン別", "動きの読み方",
                     "付録: 数字の出どころ・期間・注記"]
    assert out["道具の言葉（骨組みの本文）"] == []
    body, appendix = md.split("## 8. 付録", 1)
    assert out["束ID"] not in body and out["束ID"] in appendix and "1112223333" not in body
    assert "- 対象: 架空の店" in body and "目標のコンバージョン単価 1,200 円に対して、実績は" in body
    assert "| 指標 | 今週（11/09〜11/15） | 前の週（11/02〜11/08） | 増減 |" in body
    assert tools.report_number_check(md, out["束ID"])["結果"] == "全部一致"


def test_社外_月は前の月と比べ_週ごとの表_前年同月も選べる():
    out = external(period="month")
    md = out["骨組み"]
    assert out["期間"].startswith("今: 2026-10-01〜2026-10-31（31 日）／比べる相手: 前の月 2026-09-01〜2026-09-30（30 日）")
    assert "## 5. 週ごと" in md and "| 10/01〜10/04 | 4 日 |" in md
    assert tools.report_number_check(md, out["束ID"])["結果"] == "全部一致"
    b = numcheck.load_file(out["束ID"])["束"]
    assert b["型"]["社外"] is True and b["型"]["期間の呼び名"] == ["対象の月", "前の月", "前の月"]
    yoy = external(period="month", compare="yoy")
    assert "比べる相手: 前年同月 2025-10-01〜2025-10-31" in yoy["骨組み"]
    assert tools.report_number_check(yoy["骨組み"], yoy["束ID"])["結果"] == "全部一致"
    custom = external(start="2026-11-01", end="2026-11-10")
    assert "比べる相手: 前の期間（同じ日数） 2026-10-22〜2026-10-31（10 日）" in custom["骨組み"]


def test_社外_次にやることの材料は運用者が承認した判断だけ():
    decisions.log_decision(CID, "除外語句を 2 つ足す", "所見から", "運用者の承認", now=datetime(2026, 11, 12, 9, 0, tzinfo=JST))
    decisions.log_decision(CID, "予算を上げる", "所見から", "AI の提案", now=datetime(2026, 11, 12, 9, 0, tzinfo=JST))
    out = external()
    got = list(out["材料"].values())[0]
    assert [x["判断"] for x in got] == ["除外語句を 2 つ足す"]
    assert "予算を上げる" not in out["骨組み"] and "除外語句" not in out["骨組み"]   # 材料は結果に返し、骨組みには入れない


def test_社外_書き上げた文の点検は本文の道具の言葉を拾い_付録は見ない():
    out = external()
    md = out["骨組み"].replace("【書く: 二〜三行。", "費用は束の通りで、点検 C06 の所見と AI の提案があります。【書く: 二〜三行。", 1)
    r = rk.external_check(md, out["束ID"])
    kinds = {w["種類"] for w in r["道具の言葉（本文）"]}
    assert {"束（道具の言葉）", "点検の番号", "「AI の提案」"} <= kinds
    assert r["結果"].startswith("直すもの")
    clean = rk.external_check(out["骨組み"], out["束ID"])
    assert clean["結果"] == "出してよい形", clean
    assert rk.tool_words("## 1. 要約\n約束の日\n## 8. 付録: 出どころ\n束ID R20261115-0123abcd と API") == []


def test_社外_CSVの束でも作れる(tmp_path):
    out = rk.report_external(csv_path=write_csv(tmp_path), media="Google 広告", display_name="架空の取引先", today=TODAY)
    assert "- 対象: 架空の取引先" in out["骨組み"] and out["道具の言葉（骨組みの本文）"] == []
    assert tools.report_number_check(out["骨組み"], out["束ID"])["結果"] == "全部一致"


# ---------------- HTML とシート ----------------

def test_HTML_月次はカードに前年が入り_日の多いグラフは目盛りを間引く():
    out, _ = monthly(target_cpa_yen=1200)
    r = tools.report_to_html(md_path=out["骨組みの保存先"])
    page = Path(r["保存先"]).read_text(encoding="utf-8")
    assert r["数字の突き合わせ"]["結果"] == "全部一致"
    assert "<small>前年 " in page and "<small>目標 1,200 円</small>" in page
    svg = page.split('<svg class="fig"', 2)[1]
    assert svg.count("text-anchor=\"middle\" font-family=\"Chivo Mono,monospace\" font-size=\"11\">") == 16  # 31 日を 2 日おきに
    assert page.count("<svg") == 2   # 日別とキャンペーン別


def test_HTML_社外用は付録より前に道具の言葉を出さない():
    out = external(target_cpa_yen=1200)
    text = re.sub(r"(?m)^【書く:[^】]*】\n", "", out["骨組み"])   # 書き手が消す指示の行（「束を書かない」などの言葉を含む）
    r = tools.report_to_html(text=text)
    page = Path(r["保存先"]).read_text(encoding="utf-8")
    before = page.split("付録", 1)[0]
    for w in ("束", out["束ID"], "AI の提案", "report_", "GAQL"):
        assert w not in before, w
    assert "数字の出どころ・期間・注記は付録にあります。" in page and out["束ID"] in page


def test_シート_月次と社外用は型の名前と期間の呼び名で_結論と次にやることも載る():
    out, _ = monthly()
    md = out["骨組み"].replace("【書く: 三行まで。", "- 【事実】費用は前の月より動いた。\n【書く: 三行まで。", 1)
    md = md.replace("【書く: 三〜五個。", "1. **除外語句を見直す**\n   - なぜ: 検索語句の所見\n   - 段: 絞る／誰の案: 運用者の承認／承認: 要る\n"
                    "   - いつ・何で評価: 2 週間後にクリック率\n【書く: 三〜五個。", 1)
    Path(out["骨組みの保存先"]).write_text(md, encoding="utf-8")
    p = tools.report_sheet_plan(out["束ID"], md_path=out["骨組みの保存先"], levels=False)
    sm = p["書く値"]["'サマリー'!A1"]
    flat = [c for row in sm for c in row if isinstance(c, str)]
    assert "架空の店　月次の運用レポート" in flat
    assert "費用は前の月より動いた。" in flat and "除外語句を見直す" in flat and "対象の月のまとめ" in flat
    ext = external()
    sm2 = tools.report_sheet_plan(ext["束ID"], levels=False)["書く値"]["'サマリー'!A1"]
    assert "架空の店　広告運用のご報告" in [c for row in sm2 for c in row if isinstance(c, str)]


def test_突き合わせは指標の名前の1件あたりを数字として見ない():
    r = numcheck.check("1件あたりの値は 500 円。", [{"項目": "合計の1件あたりの値（今）", "値": 500, "単位": "円"}])
    assert r["結果"] == "全部一致", r["直すもの"]


def test_型の一覧に月次と社外用がある():
    assert set(templates.TEMPLATES) == {"週次_自分用", "月次", "社外用"}
    rules = " ".join(templates.EXTERNAL["共通の決まり"])
    assert "道具の言葉" in rules and "付録" in rules and "1 枚目は要約" in rules
    assert "表示回数・クリック数・クリック率・クリック単価・費用・コンバージョン・コンバージョン率" in rules
    assert "月次の報告" in templates.NOT_YET and "report_monthly" in templates.NOT_YET["月次の報告"]


def test_同じ月の月次と社外用は束が分かれ_上書きし合わない():
    m, _ = monthly()
    x = external(period="month")
    assert m["束ID"] != x["束ID"] and re.fullmatch(r"R20261031-[0-9a-f]{8}", m["束ID"])
    assert numcheck.load_file(m["束ID"])["束"]["型"]["社外"] is False
    assert numcheck.load_file(x["束ID"])["束"]["型"]["社外"] is True
    assert tools.report_number_check(m["骨組み"], m["束ID"])["結果"] == "全部一致"
    again, _ = monthly()
    assert again["束ID"] == m["束ID"]   # 同じ型・同じ月なら同じ束ID（作り直すと同じ置き場）

