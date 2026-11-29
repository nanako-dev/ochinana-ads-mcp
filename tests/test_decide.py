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
