"""変える道具（F 群）: 下書き → 検査 → 承認して実行 → 取り消し。本物のアカウントは変えない（にせの部品だけ）。ID は架空。"""
import argparse
import json
from datetime import datetime
from types import SimpleNamespace as NS

import pytest

from ochinana_ads import drafts
from ochinana_ads_change import cli

CID = "1112223333"


class Obj:
    """何でも生やせる入れ物（google-ads の型のにせ）。"""

    def __init__(self):
        self.__dict__["_d"] = {}
        self.__dict__["operations"] = []

    def __getattr__(self, k):
        if k not in self._d:
            self._d[k] = Obj()
        return self._d[k]

    def __setattr__(self, k, v):
        self._d[k] = v

    def CopyFrom(self, other):
        self._d["mask"] = other


class FakeClient:
    def __init__(self, campaigns=((24, "検索A"),), budget_yen=1000):
        self.sent = []  # (メソッド, validate_only, 操作の数)
        self.campaigns, self.budget_yen = campaigns, budget_yen
        self.enums = NS(KeywordMatchTypeEnum=NS(EXACT=2, PHRASE=3, BROAD=4),
                        AdGroupCriterionStatusEnum=NS(PAUSED=3, ENABLED=2), AdGroupAdStatusEnum=NS(PAUSED=3, ENABLED=2))

    def get_type(self, name):
        return Obj()

    def get_service(self, name):
        me = self
        if name == "GoogleAdsService":
            def search_stream(customer_id, query):
                if "campaign_budget.amount_micros" in query:
                    return [NS(results=[NS(campaign_budget=NS(id=7, amount_micros=me.budget_yen * 1_000_000))])]
                return [NS(results=[NS(campaign=NS(id=i, name=n)) for i, n in me.campaigns])]
            return NS(search_stream=search_stream)

        def mutate(request):
            me.sent.append((name, request.validate_only, len(request.operations)))
            return NS(results=[NS(resource_name=f"customers/{CID}/x/{i}") for i in range(len(request.operations))])

        return NS(mutate_campaign_criteria=mutate, mutate_ad_group_criteria=mutate, mutate_ad_group_ads=mutate,
                  mutate_campaign_budgets=mutate,
                  campaign_path=lambda c, i: f"customers/{c}/campaigns/{i}",
                  ad_group_criterion_path=lambda c, a, i: f"customers/{c}/adGroupCriteria/{a}~{i}",
                  ad_group_ad_path=lambda c, a, i: f"customers/{c}/adGroupAds/{a}~{i}",
                  campaign_budget_path=lambda c, i: f"customers/{c}/campaignBudgets/{i}")


@pytest.fixture()
def place(tmp_path, monkeypatch):
    monkeypatch.setenv(drafts.ENV_DIR, str(tmp_path / "changes"))
    monkeypatch.setenv(cli.ENV_ENABLE, "1")
    monkeypatch.delenv(cli.ENV_LIMITS, raising=False)
    return tmp_path


def neg(**kw):
    p = {"campaign_id": "24", "keywords": ["無料", "求人"], "match_type": "PHRASE"}
    p.update(kw)
    return drafts.propose(CID, "negative_keywords", p, "検索語句の点検 C06 で、クリック 0 のまま表示が積もった語")["下書き"]


def args(i, pipe=True):
    return argparse.Namespace(id=i, allow_pipe=pipe)


# ---------------- 下書き（MCP の道具の側） ----------------

def test_下書きは状態が下書きで_AIの提案と書き_APIを呼ばない(place):
    d = neg()
    assert d["状態"] == "下書き" and d["誰の提案"].startswith("AI の提案（未承認）") and d["段"] == "下書き"
    saved = json.loads((drafts.changes_dir() / "drafts" / f"{d['id']}.json").read_text(encoding="utf-8"))
    assert saved["中身"]["keywords"] == ["無料", "求人"]
    assert drafts.list_drafts()["下書き"][0]["id"] == d["id"]


def test_下書きの段階で断るもの(place, monkeypatch):
    with pytest.raises(ValueError, match="許可リスト"):
        drafts.propose("9999999999", "pause_ads", {"ad_group_id": "1", "ad_ids": ["2"]}, "理由を書いた")
    with pytest.raises(ValueError, match="下書きを作らない"):
        drafts.propose(CID, "bid", {}, "入札を上げたい理由")
    with pytest.raises(ValueError, match="理由"):
        drafts.propose(CID, "pause_ads", {"ad_group_id": "1", "ad_ids": ["2"]}, "")
    with pytest.raises(ValueError, match="20"):
        drafts.propose(CID, "pause_ads", {"ad_group_id": "1", "ad_ids": [str(i) for i in range(21)]}, "多すぎる理由")
    monkeypatch.setattr(drafts, "FROZEN_CAMPAIGNS", {"24": ("2099-12-31", "LP の検証中")})
    with pytest.raises(ValueError, match="検証中"):
        neg()


# ---------------- 検査と実行（本人の端末） ----------------

def test_reviewは検査だけで_アカウントを変えない(place, capsys):
    d = neg()
    fc = FakeClient()
    cli.cmd_review(args(d["id"]), client=fc)
    assert fc.sent == [("CampaignCriterionService", True, 2)]
    assert "検査（validate_only）は通った" in capsys.readouterr().out


def test_applyは検査を通してから送り_記録と取り消しが残る(place):
    d = neg()
    fc = FakeClient()
    word = {}

    def ask(prompt):
        word["w"] = prompt.split("確認の語 ")[1].split(" ")[0]
        return word["w"]

    rec = cli.cmd_apply(args(d["id"]), client=fc, ask=ask, now=datetime(2026, 11, 30, 9, 0))
    assert fc.sent == [("CampaignCriterionService", True, 2), ("CampaignCriterionService", False, 2)]
    assert rec["操作"] == "実行" and len(rec["実行"]["結果"]) == 2
    assert json.loads((drafts.changes_dir() / "drafts" / f"{d['id']}.json").read_text(encoding="utf-8"))["状態"] == "実行済み"
    with pytest.raises(cli.ChangeError, match="もう実行できない"):
        cli.cmd_apply(args(d["id"]), client=fc, ask=ask)
    u = cli.cmd_undo(args(rec["id"]), client=fc, ask=ask, now=datetime(2026, 11, 30, 9, 5))
    assert fc.sent[-2:] == [("CampaignCriterionService", True, 2), ("CampaignCriterionService", False, 2)]
    assert u["操作"] == "取り消し"
    with pytest.raises(cli.ChangeError, match="もう取り消してある"):
        cli.cmd_undo(args(rec["id"]), client=fc, ask=ask)


def test_実行は_スイッチと端末と確認の語が全部そろわないと動かない(place, monkeypatch):
    d = neg()
    fc = FakeClient()
    with pytest.raises(cli.ChangeError, match="端末"):
        cli.cmd_apply(args(d["id"], pipe=False), client=fc, ask=lambda p: "x")  # テストの入力は端末ではない
    with pytest.raises(cli.ChangeError, match="確認の語が違う"):
        cli.cmd_apply(args(d["id"]), client=fc, ask=lambda p: "違う")
    monkeypatch.delenv(cli.ENV_ENABLE)
    with pytest.raises(cli.ChangeError, match="ADS_ENABLE_CHANGES=1"):
        cli.cmd_apply(args(d["id"]), client=fc, ask=lambda p: "x")
    assert all(v for _, v, _ in fc.sent)  # 本当に送った（validate_only=False）ものは無い


def test_検証中のキャンペーンは_APIで名前を読んで止める(place, monkeypatch):
    d = drafts.propose(CID, "pause_ads", {"ad_group_id": "5", "ad_ids": ["9"]}, "低評価の広告を止める")["下書き"]
    monkeypatch.setattr(drafts, "FROZEN_CAMPAIGNS", {"検証キャンペーン": ("2099-12-31", "LP の検証中")})
    fc = FakeClient(campaigns=((24, "検証キャンペーン_東京"),))
    with pytest.raises(cli.ChangeError, match="検証中"):
        cli.cmd_apply(args(d["id"]), client=fc, ask=lambda p: "x")
    with pytest.raises(cli.ChangeError, match="読めなかった"):
        cli.cmd_apply(args(d["id"]), client=FakeClient(campaigns=()), ask=lambda p: "x")
    assert fc.sent == []


def test_上限_1回と1日の件数と_予算の増額(place, monkeypatch):
    monkeypatch.setenv(cli.ENV_LIMITS, json.dumps({"1 回の件数": 1}))
    with pytest.raises(cli.ChangeError, match="1 回の件数"):
        cli.cmd_apply(args(neg()["id"]), client=FakeClient(), ask=lambda p: "x")
    monkeypatch.setenv(cli.ENV_LIMITS, json.dumps({"1 日の件数": 3}))
    fc = FakeClient()
    ok = lambda p: p.split("確認の語 ")[1].split(" ")[0]  # noqa: E731
    cli.cmd_apply(args(neg()["id"]), client=fc, ask=ok)
    with pytest.raises(cli.ChangeError, match="1 日の件数"):
        cli.cmd_apply(args(neg()["id"]), client=fc, ask=ok)
    # 予算: 既定では増額 0 円まで（増やせない）。減らすのは通る
    monkeypatch.delenv(cli.ENV_LIMITS)
    up = drafts.propose(CID, "budget", {"budget_id": "7", "new_amount_yen": 1100}, "予算で失った表示が多い")["下書き"]
    cli.cmd_review(args(up["id"]), client=fc)  # いまの額（1000 円）を読む
    with pytest.raises(cli.ChangeError, match="増額の上限 0 円"):
        cli.cmd_apply(args(up["id"]), client=fc, ask=ok)
    monkeypatch.setenv(cli.ENV_LIMITS, json.dumps({"1 回の予算の増額（円）": 500, "1 日の予算の増額（円）": 500, "予算の増額の率（%）": 5}))
    with pytest.raises(cli.ChangeError, match="率の上限 5%"):
        cli.cmd_apply(args(up["id"]), client=fc, ask=ok)
    down = drafts.propose(CID, "budget", {"budget_id": "7", "new_amount_yen": 800}, "使い切れていない")["下書き"]
    cli.cmd_review(args(down["id"]), client=fc)
    rec = cli.cmd_apply(args(down["id"]), client=fc, ask=ok)
    assert rec["下書き"]["中身"]["old_amount_yen"] == 1000


def test_予算は元の額が無いと実行も取り消しもしない(place):
    d = drafts.propose(CID, "budget", {"budget_id": "7", "new_amount_yen": 800}, "使い切れていない")["下書き"]
    with pytest.raises(cli.ChangeError, match="いまの予算の額が分からない"):
        cli.cmd_apply(args(d["id"]), client=FakeClient(), ask=lambda p: "x")
