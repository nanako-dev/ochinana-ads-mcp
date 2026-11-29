"""決める: 点検・外れ・判断の記録から「今やること（最大 3 つ）」と「今はやらないこと」を選ぶ（2026-11-30）。

API は呼ばない。run_checks・get_anomalies・list_decisions の返り値だけを材料にする（媒体を問わない）。
選び方（原則と運用の型の順序に合わせる）:
1. いま起きている外れ（配信の停止・使いすぎなど、重さ 大・中）を先に置く。
2. 点検の所見は、運用の型の段の順（計測 → 成果の定義 → 絞る → 素材 → 構成 → 入札・予算 → 広げる。運用の型 07）で並べ、
   同じ段の中は重い順。
3. 次のものは「今はやらないこと」に回し、理由を書く。
   - 検証中で変えないキャンペーン（config.FROZEN_CAMPAIGNS）。
   - 前の判断から評価の期間（既定 14 日。運用の型 04 の時間の法則）がたっていないキャンペーン。外れの 大 は「確かめる」だけ残す。
   - 入札・予算の段の所見で、同じキャンペーン（かアカウント全体）に、それより上流の段の所見があるもの（原則 1）。
出すものは全部「道具の提案（未承認）」。変えるのは運用者が決める（原則 2）。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

OPINION = "道具の提案（未承認）。点検・外れ・判断の記録と運用の型の順序から機械的に選んだもの。変えるかは運用者が決める"
STAGES = ("計測", "成果の定義", "絞る", "素材", "構成", "入札・予算", "広げる")
CHECK_STAGE = {"C01": "成果の定義", "C02": "素材", "C03": "素材", "C04": "構成", "C05": "構成", "C06": "絞る",
               "C07": "構成", "C08": "絞る", "C09": "素材", "C10": "入札・予算"}
WEIGHT = {"大": 0, "中": 1, "小": 2}
EVAL_DAYS = 14
MAX_ACTIONS = 3


def _stage(check_id: str) -> str:
    cid = str(check_id or "")
    if cid in CHECK_STAGE:
        return CHECK_STAGE[cid]
    if cid.startswith("M"):  # Meta の点検（meta_run_checks）は所見に段を持たせる。無ければ素材
        return "素材"
    return "構成"


def _target_campaign(target: str) -> str:
    """所見の「対象」から、キャンペーン名らしい部分を取る（「キャンペーン名 / 広告グループ名」の形が多い）。"""
    t = str(target or "")
    for sep in (" / ", "／", " > "):
        if sep in t:
            return t.split(sep, 1)[0].strip()
    return t.strip()


def _frozen_hit(target: str, frozen: Dict[str, Tuple[str, str]], today: date) -> Optional[str]:
    for name, (until, reason) in frozen.items():
        if name and name in str(target or ""):
            try:
                if date.fromisoformat(until) < today:
                    continue
            except ValueError:
                pass
            return f"検証中で変えない（{until} まで。{reason}）"
    return None


def _recent_decision(target: str, decisions: List[dict], today: date, days: int) -> Optional[dict]:
    camp = _target_campaign(target)
    for d in decisions:
        if d.get("誰の判断") == "AI の提案":
            continue  # 提案だけの記録は、評価の期間を始めない
        try:
            when = datetime.fromisoformat(str(d.get("日時"))).date()
        except ValueError:
            continue
        if (today - when).days >= days:
            continue
        obj = str(d.get("対象") or "")
        if camp and (camp in obj or (obj and obj in str(target))):
            return d
    return None


def candidates(checks_out: Optional[dict], anomalies_out: Optional[dict]) -> List[dict]:
    rows: List[dict] = []
    for f in (anomalies_out or {}).get("所見", []) if isinstance((anomalies_out or {}).get("所見"), list) else []:
        rows.append({"種類": "外れ", "段": "いま起きていること", "点検": f.get("点検"), "対象": f.get("対象"),
                     "重さ": f.get("重さ", "小"), "所見": f.get("所見"), "根拠": f.get("根拠の数字"),
                     "次の手": f.get("確かめること"), "知識ベースの根拠": f.get("知識ベースの根拠")})
    for f in (checks_out or {}).get("所見", []) if isinstance((checks_out or {}).get("所見"), list) else []:
        rows.append({"種類": "点検", "段": f.get("段") or _stage(f.get("点検")), "点検": f.get("点検"), "対象": f.get("対象"),
                     "重さ": f.get("重さ", "小"), "所見": f.get("所見"), "根拠": f.get("根拠"),
                     "次の手": f.get("直し方の案"), "知識ベースの根拠": f.get("知識ベースの根拠")})
    return rows


def _order(r: dict) -> tuple:
    if r["種類"] == "外れ":
        return (0 if WEIGHT.get(r["重さ"], 2) <= 1 else 2, WEIGHT.get(r["重さ"], 2), str(r["点検"]))
    stage = STAGES.index(r["段"]) if r["段"] in STAGES else len(STAGES)
    return (1, stage, WEIGHT.get(r["重さ"], 2), str(r["点検"]))


def next_actions(checks_out: Optional[dict], anomalies_out: Optional[dict], decisions_out: Optional[dict] = None,
                 frozen: Optional[Dict[str, Tuple[str, str]]] = None, today: Optional[date] = None,
                 eval_days: int = EVAL_DAYS, max_actions: int = MAX_ACTIONS) -> dict:
    today = today or date.today()
    frozen = frozen or {}
    decisions = list((decisions_out or {}).get("行") or [])
    rows = sorted(candidates(checks_out, anomalies_out), key=_order)
    upstream: Dict[str, int] = {}
    for r in rows:
        if r["種類"] == "点検" and r["段"] in STAGES:
            key = _target_campaign(r["対象"]) or "アカウント全体"
            upstream[key] = min(upstream.get(key, 99), STAGES.index(r["段"]))
    do, hold, later = [], [], []
    for r in rows:
        why = _frozen_hit(r["対象"], frozen, today)
        if not why:
            d = _recent_decision(r["対象"], decisions, today, eval_days)
            if d and not (r["種類"] == "外れ" and r["重さ"] == "大"):
                why = f"前の判断（{str(d.get('日時'))[:10]}「{str(d.get('判断'))[:40]}」）から {eval_days} 日たっていない。評価の期間中（運用の型 04）"
        if not why and r["段"] == "入札・予算":
            key = _target_campaign(r["対象"]) or "アカウント全体"
            first = min(upstream.get(key, 99), upstream.get("アカウント全体", 99))
            if first < STAGES.index("入札・予算"):
                why = f"上流の段（{STAGES[first]}）の所見が先（原則 1: 品質が先、入札は後）"
        if why:
            hold.append({"対象": r["対象"], "点検": r["点検"], "所見": r["所見"], "今はやらない理由": why})
            continue
        item = {"段": r["段"], "対象": r["対象"], "点検": r["点検"], "重さ": r["重さ"], "なぜ": r["所見"],
                "次の手": r["次の手"], "根拠": r["根拠"], "知識ベースの根拠": r["知識ベースの根拠"]}
        (do if len(do) < max_actions else later).append({k: v for k, v in item.items() if v not in (None, "", [])})
    return {
        "今やること": do or "無い（点検と外れに所見が無いか、全部「今はやらないこと」に回った）",
        "今はやらないこと": hold,
        "あとで": later,
        "選び方": ("外れ（大・中）→ 点検の所見を運用の型の段の順（" + " → ".join(STAGES) + "）→ 同じ段は重い順。"
                 f"検証中のキャンペーン・前の判断から {eval_days} 日以内・上流の所見がある入札と予算は、今はやらないことに回す"),
        "記録の仕方": "運用者が決めたら log_decision で「運用者の承認」か「運用者の却下」を残す。残すと、次からの評価の期間に入る",
        "誰の意見": OPINION,
    }
