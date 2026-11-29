"""変える道具（F 群）: 下書き → 検査（review）→ 承認して実行（apply）→ 取り消し（undo）。
本物のアカウントは変えない（にせの部品だけ）。ID は架空。"""
import argparse
import json
from datetime import datetime, timedelta
from types import SimpleNamespace as NS

import pytest

from ochinana_ads import drafts
from ochinana_ads_change import cli

CID = "1112223333"
T0 = datetime(2026, 11, 30, 9, 0)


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
    def __init__(self, campaigns=((24, "検索A"),), budget_yen=1000, statuses=None):
        self.sent = []  # (サービス, validate_only, 操作の数, 操作)
        self.campaigns, self.budget_yen = campaigns, budget_yen
        self.statuses = statuses or {}  # ID → 状態の名前
        self.enums = NS(KeywordMatchTypeEnum=NS(EXACT=2, PHRASE=3, BROAD=4),
                        AdGroupCriterionStatusEnum=NS(PAUSED="PAUSED", ENABLED="ENABLED"),
                        AdGroupAdStatusEnum=NS(PAUSED="PAUSED", ENABLED="ENABLED"))

    def get_type(self, name):
        return Obj()

    def get_service(self, name):
        me = self
        if name == "GoogleAdsService":
            def search_stream(customer_id, query):
                if "campaign_budget.amount_micros" in query:
                    return [NS(results=[NS(campaign_budget=NS(id=7, amount_micros=me.budget_yen * 1_000_000))])]
                if "FROM ad_group_criterion" in query:
                    return [NS(results=[NS(ad_group_criterion=NS(criterion_id=int(i), status=NS(name=st)))
                                        for i, st in me.statuses.items()])]
                if "FROM ad_group_ad" in query:
                    return [NS(results=[NS(ad_group_ad=NS(ad=NS(id=int(i)), status=NS(name=st))) for i, st in me.statuses.items()])]
                return [NS(results=[NS(campaign=NS(id=i, name=n)) for i, n in me.campaigns])]
            return NS(search_stream=search_stream)

        def mutate(request):
            me.sent.append((name, request.validate_only, len(request.operations), list(request.operations)))
            return NS(results=[NS(resource_name=getattr(getattr(op, "update", None), "resource_name", None) if isinstance(
                getattr(getattr(op, "update", None), "resource_name", None), str) else f"customers/{CID}/x/{i}")
                for i, op in enumerate(request.operations)])

        return NS(mutate_campaign_criteria=mutate, mutate_ad_group_criteria=mutate, mutate_ad_group_ads=mutate,
                  mutate_campaign_budgets=mutate,
                  campaign_path=lambda c, i: f"customers/{c}/campaigns/{i}",
                  ad_group_criterion_path=lambda c, a, i: f"customers/{c}/adGroupCriteria/{a}~{i}",
                  ad_group_ad_path=lambda c, a, i: f"customers/{c}/adGroupAds/{a}~{i}",
                  campaign_budget_path=lambda c, i: f"customers/{c}/campaignBudgets/{i}")

    def real(self):
        return [x for x in self.sent if not x[1]]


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


def ok(prompt):
    return prompt.split("確認の語 ")[1].split(" ")[0]


def review_apply(d, fc, now=T0):
    cli.cmd_review(args(d["id"]), client=fc, now=now)
    return cli.cmd_apply(args(d["id"]), client=fc, ask=ok, now=now)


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


# ---------------- review ----------------

def test_reviewは検査だけで_アカウントを変えず_本人の端末だけ(place, capsys):
    d = neg()
    fc = FakeClient()
    cli.cmd_review(args(d["id"]), client=fc, now=T0)
    assert [(s, v, n) for s, v, n, _ in fc.sent] == [("CampaignCriterionService", True, 2)]
    assert "検査（validate_only）は通った" in capsys.readouterr().out
    with pytest.raises(cli.ChangeError, match="端末"):
        cli.cmd_review(args(d["id"], pipe=False), client=fc)


def test_reviewしていない_reviewのあとに書き換えた_時間を過ぎた_下書きは実行しない(place):
    d = neg()
    fc = FakeClient()
    with pytest.raises(cli.ChangeError, match="まだ review していない"):
        cli.cmd_apply(args(d["id"]), client=fc, ask=ok, now=T0)
    cli.cmd_review(args(d["id"]), client=fc, now=T0)
    path = drafts.changes_dir() / "drafts" / f"{d['id']}.json"
    edited = json.loads(path.read_text(encoding="utf-8"))
    edited["中身"]["keywords"] = ["別の語"]  # 手で書き換えた
    path.write_text(json.dumps(edited, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(cli.ChangeError, match="中身が変わっている"):
        cli.cmd_apply(args(d["id"]), client=fc, ask=ok, now=T0)
    cli.cmd_review(args(d["id"]), client=fc, now=T0)
    with pytest.raises(cli.ChangeError, match="24 時間を過ぎた"):
        cli.cmd_apply(args(d["id"]), client=fc, ask=ok, now=T0 + timedelta(hours=25))
    assert fc.real() == []


# ---------------- apply と undo ----------------

def test_applyは検査を通してから送り_記録と取り消しが残る(place):
    d = neg()
    fc = FakeClient()
    rec = review_apply(d, fc)
    assert [(s, v, n) for s, v, n, _ in fc.sent] == [("CampaignCriterionService", True, 2), ("CampaignCriterionService", True, 2),
                                                     ("CampaignCriterionService", False, 2)]
    assert rec["操作"] == "実行" and len(rec["実行"]["結果"]) == 2
    assert json.loads((drafts.changes_dir() / "drafts" / f"{d['id']}.json").read_text(encoding="utf-8"))["状態"] == "実行済み"
    with pytest.raises(cli.ChangeError, match="もう実行できない"):
        cli.cmd_apply(args(d["id"]), client=fc, ask=ok)
    u = cli.cmd_undo(args(rec["id"]), client=fc, ask=ok, now=T0 + timedelta(minutes=5))
    assert [(s, v, n) for s, v, n, _ in fc.sent[-2:]] == [("CampaignCriterionService", True, 2), ("CampaignCriterionService", False, 2)]
    assert u["操作"] == "取り消し"
    with pytest.raises(cli.ChangeError, match="もう取り消してある"):
        cli.cmd_undo(args(rec["id"]), client=fc, ask=ok)


def test_一時停止は有効なものだけを止め_取り消しは元の状態のものだけを戻す(place):
    d = drafts.propose(CID, "pause_ads", {"ad_group_id": "5", "ad_ids": ["1", "2", "3"]}, "低評価の広告を止める")["下書き"]
    fc = FakeClient(statuses={"1": "ENABLED", "2": "PAUSED", "3": "REMOVED"})
    rec = review_apply(d, fc)
    real = fc.real()
    assert len(real) == 1 and real[0][2] == 1  # 送ったのは ENABLED だった 1 件だけ
    assert rec["実行"]["取り消しの材料"]["変更なし"] == {"2": "PAUSED", "3": "REMOVED"}
    assert rec["実行"]["取り消しの材料"]["元の状態"] == {f"customers/{CID}/adGroupAds/5~1": "ENABLED"}
    cli.cmd_undo(args(rec["id"]), client=fc, ask=ok, now=T0 + timedelta(minutes=5))
    back = fc.real()[-1]
    assert back[2] == 1 and back[3][0].update.resource_name.endswith("5~1") and back[3][0].update.status == "ENABLED"


def test_全部もとから止まっていれば_何も送らない(place):
    d = drafts.propose(CID, "pause_keywords", {"ad_group_id": "5", "criterion_ids": ["8"]}, "止めたいキーワード")["下書き"]
    fc = FakeClient(statuses={"8": "PAUSED"})
    rec = review_apply(d, fc)
    assert fc.sent == [] and rec["実行"]["送った操作の数"] == 0
    u = cli.cmd_undo(args(rec["id"]), client=fc, ask=ok, now=T0 + timedelta(minutes=5))
    assert fc.sent == [] and u["実行"]["送った操作の数"] == 0


def test_実行は_スイッチと端末と確認の語が全部そろわないと動かない(place, monkeypatch):
    d = neg()
    fc = FakeClient()
    cli.cmd_review(args(d["id"]), client=fc, now=T0)
    with pytest.raises(cli.ChangeError, match="端末"):
        cli.cmd_apply(args(d["id"], pipe=False), client=fc, ask=lambda p: "x")
    with pytest.raises(cli.ChangeError, match="確認の語が違う"):
        cli.cmd_apply(args(d["id"]), client=fc, ask=lambda p: "違う", now=T0)
    monkeypatch.delenv(cli.ENV_ENABLE)
    with pytest.raises(cli.ChangeError, match="ADS_ENABLE_CHANGES=1"):
        cli.cmd_apply(args(d["id"]), client=fc, ask=lambda p: "x")
    assert fc.real() == []


def test_検証中のキャンペーンは_APIで名前を読んで止める_取り消しでも(place, monkeypatch):
    d = drafts.propose(CID, "pause_ads", {"ad_group_id": "5", "ad_ids": ["9"]}, "低評価の広告を止める")["下書き"]
    fc = FakeClient(statuses={"9": "ENABLED"})
    rec = review_apply(d, fc)
    monkeypatch.setattr(drafts, "FROZEN_CAMPAIGNS", {"検索A": ("2099-12-31", "LP の検証中")})
    with pytest.raises(cli.ChangeError, match="検証中"):
        cli.cmd_undo(args(rec["id"]), client=fc, ask=ok)
    d2 = drafts.propose(CID, "pause_ads", {"ad_group_id": "5", "ad_ids": ["9"]}, "低評価の広告を止める")["下書き"]
    with pytest.raises(cli.ChangeError, match="検証中"):
        cli.cmd_review(args(d2["id"]), client=fc)
    with pytest.raises(cli.ChangeError, match="読めなかった"):
        cli.cmd_review(args(d2["id"]), client=FakeClient(campaigns=()))


def test_取り消しも許可リストの外は断る(place, monkeypatch):
    d = drafts.propose(CID, "pause_ads", {"ad_group_id": "5", "ad_ids": ["9"]}, "低評価の広告を止める")["下書き"]
    fc = FakeClient(statuses={"9": "ENABLED"})
    rec = review_apply(d, fc)
    from ochinana_ads import gaql
    monkeypatch.setattr(gaql, "ALLOWED_CUSTOMER_IDS", ("4445556666",))
    with pytest.raises(ValueError, match="許可リスト"):
        cli.cmd_undo(args(rec["id"]), client=fc, ask=ok)


def test_上限_1回と1日の件数(place, monkeypatch):
    monkeypatch.setenv(cli.ENV_LIMITS, json.dumps({"1 回の件数": 1}))
    d = neg()
    fc = FakeClient()
    cli.cmd_review(args(d["id"]), client=fc, now=T0)
    with pytest.raises(cli.ChangeError, match="1 回の件数"):
        cli.cmd_apply(args(d["id"]), client=fc, ask=ok, now=T0)
    monkeypatch.setenv(cli.ENV_LIMITS, json.dumps({"1 日の件数": 3}))
    review_apply(neg(), fc)
    d2 = neg()
    cli.cmd_review(args(d2["id"]), client=fc, now=T0)
    with pytest.raises(cli.ChangeError, match="1 日の件数"):
        cli.cmd_apply(args(d2["id"]), client=fc, ask=ok, now=T0)


def budget(new):
    return drafts.propose(CID, "budget", {"budget_id": "7", "new_amount_yen": new}, "予算の見直しの理由")["下書き"]


def test_予算は_増額0円が既定_増額の率_減額の率_下限(place, monkeypatch):
    fc = FakeClient(budget_yen=1000)
    up = budget(1100)
    cli.cmd_review(args(up["id"]), client=fc, now=T0)
    with pytest.raises(cli.ChangeError, match="増額の上限 0 円"):
        cli.cmd_apply(args(up["id"]), client=fc, ask=ok, now=T0)
    monkeypatch.setenv(cli.ENV_LIMITS, json.dumps({"1 回の予算の増額（円）": 500, "1 日の予算の増額（円）": 500, "予算の増額の率（%）": 5}))
    with pytest.raises(cli.ChangeError, match="増額の率の上限 5%"):
        cli.cmd_apply(args(up["id"]), client=fc, ask=ok, now=T0)
    monkeypatch.delenv(cli.ENV_LIMITS)
    for new, limits, msg in ((400, None, "下限 500 円"), (600, {"予算の減額の率（%）": 30}, "減額の率の上限 30%")):
        if limits:
            monkeypatch.setenv(cli.ENV_LIMITS, json.dumps(limits))
        d = budget(new)
        cli.cmd_review(args(d["id"]), client=fc, now=T0)
        with pytest.raises(cli.ChangeError, match=msg):
            cli.cmd_apply(args(d["id"]), client=fc, ask=ok, now=T0)
    assert fc.real() == []


def test_予算は_applyの直前にいまの額を読み直し_reviewのときと違えば止める(place):
    fc = FakeClient(budget_yen=1000)
    d = budget(800)
    cli.cmd_review(args(d["id"]), client=fc, now=T0)
    fc.budget_yen = 1200  # review のあとに、ほかで変わった
    with pytest.raises(cli.ChangeError, match="review で読んだ額"):
        cli.cmd_apply(args(d["id"]), client=fc, ask=ok, now=T0)
    assert fc.real() == []


def test_予算を下げた取り消しは_増額として上限を通す(place, monkeypatch):
    fc = FakeClient(budget_yen=1000)
    rec = review_apply(budget(800), fc)
    assert rec["下書き"]["中身"]["old_amount_yen"] == 1000
    fc.budget_yen = 800
    with pytest.raises(cli.ChangeError, match="増額の上限 0 円"):  # 800 → 1000 は増額。既定の上限 0 円で止まる
        cli.cmd_undo(args(rec["id"]), client=fc, ask=ok, now=T0 + timedelta(minutes=5))
    monkeypatch.setenv(cli.ENV_LIMITS, json.dumps({"1 回の予算の増額（円）": 300, "1 日の予算の増額（円）": 300, "予算の増額の率（%）": 30}))
    fc.budget_yen = 900  # ほかで変わっていたら、取り消しで上書きしない
    with pytest.raises(cli.ChangeError, match="実行したときの額"):
        cli.cmd_undo(args(rec["id"]), client=fc, ask=ok, now=T0 + timedelta(minutes=5))
    fc.budget_yen = 800
    u = cli.cmd_undo(args(rec["id"]), client=fc, ask=ok, now=T0 + timedelta(minutes=5))
    assert u["実行"]["送った操作の数"] == 1


def test_予算は元の額が無いと実行しない(place):
    d = budget(800)
    with pytest.raises(cli.ChangeError, match="まだ review していない"):
        cli.cmd_apply(args(d["id"]), client=FakeClient(), ask=ok)
