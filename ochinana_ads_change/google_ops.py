"""Google 広告の変更の操作を組み立てて送る（下書き 1 件 → 操作）。送る前に必ず validate_only=True で検査する。

client は google-ads の GoogleAdsClient（テストでは差し替える）。返すのは、実行した内容と、取り消しに要る元の値。

2026-12-01 の直し（指揮の点検）:
- 一時停止は、いまの状態を API で読み、ENABLED のものだけを止める。もとから止まっていたもの・削除済みのものは
  「変更なし」として触らず、取り消しでも触らない。取り消しは、記録した元の状態へ戻す（必ず ENABLED にはしない）。
- 予算は、送る直前にいまの額を API で読み、下書き（review で読んだ額）と違えば止める。
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

FIELD_STATUS = "status"


class StateChanged(RuntimeError):
    """review のあとにアカウントの状態が変わっていた。送らない。"""


def _field_mask(paths: List[str]):
    from google.protobuf import field_mask_pb2

    return field_mask_pb2.FieldMask(paths=paths)


def _send(client, service: str, method: str, request_type: str, cid: str, ops: list, validate_only: bool):
    req = client.get_type(request_type)
    req.customer_id = cid
    req.operations.extend(ops)
    req.validate_only = validate_only
    return getattr(client.get_service(service), method)(request=req)


def _search(client, cid: str, query: str):
    for batch in client.get_service("GoogleAdsService").search_stream(customer_id=cid, query=query):
        for row in batch.results:
            yield row


def _name(v) -> str:
    return getattr(v, "name", None) or str(v)


def current_statuses(client, draft: dict) -> Dict[str, str]:
    """一時停止の下書きの、いまの状態（ID → ENABLED / PAUSED / REMOVED …）を読む（読むだけの問い合わせ）。"""
    cid, kind, b = draft["アカウント"], draft["種類"], draft["中身"]
    ag = int(b["ad_group_id"])
    if kind == "pause_keywords":
        ids = ", ".join(str(int(x)) for x in b["criterion_ids"])
        q = (f"SELECT ad_group_criterion.criterion_id, ad_group_criterion.status FROM ad_group_criterion "
             f"WHERE ad_group.id = {ag} AND ad_group_criterion.criterion_id IN ({ids})")
        return {str(r.ad_group_criterion.criterion_id): _name(r.ad_group_criterion.status) for r in _search(client, cid, q)}
    ids = ", ".join(str(int(x)) for x in b["ad_ids"])
    q = (f"SELECT ad_group_ad.ad.id, ad_group_ad.status FROM ad_group_ad "
         f"WHERE ad_group.id = {ag} AND ad_group_ad.ad.id IN ({ids})")
    return {str(r.ad_group_ad.ad.id): _name(r.ad_group_ad.status) for r in _search(client, cid, q)}


def current_budget_yen(client, draft: dict) -> Optional[int]:
    q = (f"SELECT campaign_budget.id, campaign_budget.amount_micros FROM campaign_budget "
         f"WHERE campaign_budget.id = {int(draft['中身']['budget_id'])}")
    for r in _search(client, draft["アカウント"], q):
        return int(r.campaign_budget.amount_micros // 1_000_000)
    return None


def _pause_parts(client, draft: dict):
    kind = draft["種類"]
    svc = "AdGroupCriterionService" if kind == "pause_keywords" else "AdGroupAdService"
    path_fn = client.get_service(svc).ad_group_criterion_path if kind == "pause_keywords" else client.get_service(svc).ad_group_ad_path
    op_type = "AdGroupCriterionOperation" if kind == "pause_keywords" else "AdGroupAdOperation"
    enum = client.enums.AdGroupCriterionStatusEnum if kind == "pause_keywords" else client.enums.AdGroupAdStatusEnum
    method = "mutate_ad_group_criteria" if kind == "pause_keywords" else "mutate_ad_group_ads"
    req = "MutateAdGroupCriteriaRequest" if kind == "pause_keywords" else "MutateAdGroupAdsRequest"
    return svc, path_fn, op_type, enum, method, req


def _status_op(client, op_type, resource_name: str, status, ):
    op = client.get_type(op_type)
    op.update.resource_name = resource_name
    op.update.status = status
    op.update_mask.CopyFrom(_field_mask([FIELD_STATUS]))
    return op


def build(client, draft: dict, states: Optional[Dict[str, str]] = None) -> Tuple[str, str, str, list, dict]:
    """下書きから（サービス名、メソッド名、要求の型、操作の配列、記録の材料）を作る。

    一時停止は states（current_statuses の結果）を受け、ENABLED のものだけを操作にする。
    """
    cid, kind, b = draft["アカウント"], draft["種類"], draft["中身"]
    if kind == "negative_keywords":
        ops = []
        for w in b["keywords"]:
            op = client.get_type("CampaignCriterionOperation")
            c = op.create
            c.campaign = client.get_service("CampaignService").campaign_path(cid, b["campaign_id"])
            c.negative = True
            c.keyword.text = w
            c.keyword.match_type = getattr(client.enums.KeywordMatchTypeEnum, b["match_type"])
            ops.append(op)
        return "CampaignCriterionService", "mutate_campaign_criteria", "MutateCampaignCriteriaRequest", ops, {}
    if kind in ("pause_keywords", "pause_ads"):
        if states is None:
            states = current_statuses(client, draft)
        svc, path_fn, op_type, enum, method, req = _pause_parts(client, draft)
        ids = b["criterion_ids"] if kind == "pause_keywords" else b["ad_ids"]
        ops, before, unchanged = [], {}, {}
        for i in ids:
            st = states.get(str(i))
            if st == "ENABLED":
                name = path_fn(cid, b["ad_group_id"], i)
                ops.append(_status_op(client, op_type, name, enum.PAUSED))
                before[name] = st
            else:
                unchanged[str(i)] = st or "見つからない"
        return svc, method, req, ops, {"元の状態": before, "変更なし": unchanged}
    if kind == "budget":
        op = client.get_type("CampaignBudgetOperation")
        op.update.resource_name = client.get_service("CampaignBudgetService").campaign_budget_path(cid, b["budget_id"])
        op.update.amount_micros = int(b["new_amount_yen"]) * 1_000_000
        op.update_mask.CopyFrom(_field_mask(["amount_micros"]))
        return "CampaignBudgetService", "mutate_campaign_budgets", "MutateCampaignBudgetsRequest", [op], {"元の額（円）": b.get("old_amount_yen")}
    raise ValueError(f"この種類は実行できない: {kind}")


def check_only(client, draft: dict) -> dict:
    """検査だけ（validate_only=True）。アカウントは変わらない。送る操作が 0 件なら送らない。"""
    svc, method, req, ops, info = build(client, draft)
    if ops:
        _send(client, svc, method, req, draft["アカウント"], ops, validate_only=True)
    return {"操作の数": len(ops), **info}


def apply(client, draft: dict) -> dict:
    """いまの状態を読み直し、先に検査し、通ったら本当に送る。取り消しの材料を返す。"""
    if draft["種類"] == "budget":
        now = current_budget_yen(client, draft)
        if now is None or now != draft["中身"].get("old_amount_yen"):
            raise StateChanged(f"いまの予算の額（{now} 円）が、review で読んだ額（{draft['中身'].get('old_amount_yen')} 円）と違う。"
                               "もう一度 review してから apply する")
    svc, method, req, ops, info = build(client, draft)
    if not ops:
        return {"送った操作の数": 0, "結果": [], "取り消しの材料": info, "注記": "変える物が無かった（もとから止まっていたなど）"}
    _send(client, svc, method, req, draft["アカウント"], ops, validate_only=True)
    res = _send(client, svc, method, req, draft["アカウント"], ops, validate_only=False)
    names = [r.resource_name for r in getattr(res, "results", [])]
    return {"送った操作の数": len(ops), "結果": names, "取り消しの材料": {**info, "resource_names": names}}


def build_undo(client, record: dict) -> Tuple[str, str, str, list]:
    """実行の記録 1 件から、取り消しの操作を作る。一時停止は、記録した元の状態のものだけを、その状態へ戻す。"""
    d = record["下書き"]
    kind = d["種類"]
    ex = record["実行"]
    names = ex.get("結果") or []
    if kind == "negative_keywords":
        ops = []
        for n in names:
            op = client.get_type("CampaignCriterionOperation")
            op.remove = n
            ops.append(op)
        return "CampaignCriterionService", "mutate_campaign_criteria", "MutateCampaignCriteriaRequest", ops
    if kind in ("pause_keywords", "pause_ads"):
        svc, _, op_type, enum, method, req = _pause_parts(client, d)
        before = (ex.get("取り消しの材料") or {}).get("元の状態") or {}
        ops = [_status_op(client, op_type, n, getattr(enum, st)) for n, st in before.items() if n in names and st == "ENABLED"]
        return svc, method, req, ops
    if kind == "budget":
        old = d["中身"].get("old_amount_yen")
        if not old:
            raise ValueError("元の額の記録が無いので、予算は取り消せない")
        op = client.get_type("CampaignBudgetOperation")
        op.update.resource_name = names[0]
        op.update.amount_micros = int(old) * 1_000_000
        op.update_mask.CopyFrom(_field_mask(["amount_micros"]))
        return "CampaignBudgetService", "mutate_campaign_budgets", "MutateCampaignBudgetsRequest", [op]
    raise ValueError(f"この種類は取り消せない: {kind}")


def undo(client, record: dict) -> dict:
    d = record["下書き"]
    if d["種類"] == "budget":
        now = current_budget_yen(client, d)
        if now != d["中身"]["new_amount_yen"]:
            raise StateChanged(f"いまの予算の額（{now} 円）が、実行したときの額（{d['中身']['new_amount_yen']} 円）と違う。"
                               "ほかで変えられているので、取り消しで上書きしない")
    svc, method, req, ops = build_undo(client, record)
    if not ops:
        return {"送った操作の数": 0, "結果": [], "注記": "戻す物が無かった"}
    cid = d["アカウント"]
    _send(client, svc, method, req, cid, ops, validate_only=True)
    res = _send(client, svc, method, req, cid, ops, validate_only=False)
    return {"送った操作の数": len(ops), "結果": [r.resource_name for r in getattr(res, "results", [])]}
