"""Google 広告の変更の操作を組み立てて送る（下書き 1 件 → 操作）。送る前に必ず validate_only=True で検査する。

client は google-ads の GoogleAdsClient（テストでは差し替える）。返すのは、実行した内容と、取り消しに要る元の値。
"""
from __future__ import annotations

from typing import List, Tuple

FIELD_STATUS = "status"


def _field_mask(paths: List[str]):
    from google.protobuf import field_mask_pb2

    return field_mask_pb2.FieldMask(paths=paths)


def _send(client, service: str, method: str, request_type: str, cid: str, ops: list, validate_only: bool):
    req = client.get_type(request_type)
    req.customer_id = cid
    req.operations.extend(ops)
    req.validate_only = validate_only
    return getattr(client.get_service(service), method)(request=req)


def build(client, draft: dict) -> Tuple[str, str, str, list, dict]:
    """下書きから（サービス名、メソッド名、要求の型、操作の配列、取り消しの材料）を作る。"""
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
        return "CampaignCriterionService", "mutate_campaign_criteria", "MutateCampaignCriteriaRequest", ops, {"作ったもの": "結果の resource_name"}
    if kind in ("pause_keywords", "pause_ads"):
        ops = []
        svc = "AdGroupCriterionService" if kind == "pause_keywords" else "AdGroupAdService"
        path_fn = client.get_service(svc).ad_group_criterion_path if kind == "pause_keywords" else client.get_service(svc).ad_group_ad_path
        ids = b["criterion_ids"] if kind == "pause_keywords" else b["ad_ids"]
        op_type = "AdGroupCriterionOperation" if kind == "pause_keywords" else "AdGroupAdOperation"
        enum = client.enums.AdGroupCriterionStatusEnum if kind == "pause_keywords" else client.enums.AdGroupAdStatusEnum
        for i in ids:
            op = client.get_type(op_type)
            op.update.resource_name = path_fn(cid, b["ad_group_id"], i)
            op.update.status = enum.PAUSED
            op.update_mask.CopyFrom(_field_mask([FIELD_STATUS]))
            ops.append(op)
        method = "mutate_ad_group_criteria" if kind == "pause_keywords" else "mutate_ad_group_ads"
        req = "MutateAdGroupCriteriaRequest" if kind == "pause_keywords" else "MutateAdGroupAdsRequest"
        return svc, method, req, ops, {"元の状態": "ENABLED に戻す"}
    if kind == "budget":
        op = client.get_type("CampaignBudgetOperation")
        op.update.resource_name = client.get_service("CampaignBudgetService").campaign_budget_path(cid, b["budget_id"])
        op.update.amount_micros = int(b["new_amount_yen"]) * 1_000_000
        op.update_mask.CopyFrom(_field_mask(["amount_micros"]))
        return "CampaignBudgetService", "mutate_campaign_budgets", "MutateCampaignBudgetsRequest", [op], {"元の額（円）": b.get("old_amount_yen")}
    raise ValueError(f"この種類は実行できない: {kind}")


def check_only(client, draft: dict):
    """検査だけ（validate_only=True）。アカウントは変わらない。"""
    svc, method, req, ops, _ = build(client, draft)
    return _send(client, svc, method, req, draft["アカウント"], ops, validate_only=True)


def apply(client, draft: dict) -> dict:
    """先に検査し、通ったら本当に送る。取り消しの材料（作ったものの resource_name・元の状態や額）を返す。"""
    check_only(client, draft)
    svc, method, req, ops, undo = build(client, draft)
    res = _send(client, svc, method, req, draft["アカウント"], ops, validate_only=False)
    names = [r.resource_name for r in getattr(res, "results", [])]
    return {"送った操作の数": len(ops), "結果": names, "取り消しの材料": {**undo, "resource_names": names}}


def build_undo(client, record: dict) -> Tuple[str, str, str, list]:
    """実行の記録 1 件から、取り消しの操作を作る。"""
    d = record["下書き"]
    cid, kind, names = d["アカウント"], d["種類"], record["実行"]["結果"]
    if kind == "negative_keywords":
        ops = []
        for n in names:
            op = client.get_type("CampaignCriterionOperation")
            op.remove = n
            ops.append(op)
        return "CampaignCriterionService", "mutate_campaign_criteria", "MutateCampaignCriteriaRequest", ops
    if kind in ("pause_keywords", "pause_ads"):
        op_type = "AdGroupCriterionOperation" if kind == "pause_keywords" else "AdGroupAdOperation"
        enum = client.enums.AdGroupCriterionStatusEnum if kind == "pause_keywords" else client.enums.AdGroupAdStatusEnum
        ops = []
        for n in names:
            op = client.get_type(op_type)
            op.update.resource_name = n
            op.update.status = enum.ENABLED
            op.update_mask.CopyFrom(_field_mask([FIELD_STATUS]))
            ops.append(op)
        svc = "AdGroupCriterionService" if kind == "pause_keywords" else "AdGroupAdService"
        method = "mutate_ad_group_criteria" if kind == "pause_keywords" else "mutate_ad_group_ads"
        req = "MutateAdGroupCriteriaRequest" if kind == "pause_keywords" else "MutateAdGroupAdsRequest"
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
    svc, method, req, ops = build_undo(client, record)
    cid = record["下書き"]["アカウント"]
    _send(client, svc, method, req, cid, ops, validate_only=True)
    res = _send(client, svc, method, req, cid, ops, validate_only=False)
    return {"送った操作の数": len(ops), "結果": [r.resource_name for r in getattr(res, "results", [])]}
