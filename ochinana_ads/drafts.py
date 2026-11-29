"""変える案の下書き（F 群の 1 段目。2026-11-30）。AI の道具はここまでで、API は呼ばない。

流れ: 下書き（この道具。AI が作れる）→ 検査（本人が端末で `ochinana-ads-change review`）→ 承認して実行
（本人が端末で `ochinana-ads-change apply`。環境変数 ADS_ENABLE_CHANGES=1 と、端末で確認の語を打つことが要る）→ 取り消し（`undo`）。
この道具（MCP のサーバー）は、下書きのファイルを書くだけで、状態を「承認」にすることはできない。
実行の部品は別のパッケージ ochinana_ads_change にあり、MCP のサーバーはそれを読み込まない（テストで確かめる）。

段（09 の 4 節）: 除外キーワードの追加・一時停止は「下書き」、予算は「必ず承認」。入札・入札戦略・公開・再開は、
この版では下書きも作らない（提案の文だけにする）。
"""
from __future__ import annotations

import json
import os
import re
import secrets
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from . import gaql
from .config import FROZEN_CAMPAIGNS, ROOT

ENV_DIR = "ADS_CHANGES_DIR"
OPINION = "AI の提案（未承認）。実行するかは運用者が端末で決める"
MATCH = ("EXACT", "PHRASE", "BROAD")
KINDS: Dict[str, dict] = {
    "negative_keywords": {"名前": "キャンペーンの除外キーワードを足す", "段": "下書き",
                          "中身": "campaign_id（数字）、keywords（語の配列、1 回 20 語まで）、match_type（EXACT / PHRASE / BROAD）"},
    "pause_keywords": {"名前": "キーワードを一時停止する", "段": "下書き",
                       "中身": "ad_group_id（数字）、criterion_ids（キーワードの ID の配列）"},
    "pause_ads": {"名前": "広告を一時停止する", "段": "下書き", "中身": "ad_group_id（数字）、ad_ids（広告の ID の配列）"},
    "budget": {"名前": "キャンペーンの日予算を変える", "段": "必ず承認",
               "中身": "budget_id（数字）、new_amount_yen（円、整数）。増額は上限（ADS_CHANGE_LIMITS）の中だけ"},
}
NOT_DRAFTED = ("入札戦略・入札額", "公開", "停止していたものの再開")
MAX_ITEMS = 20


def changes_dir() -> Path:
    p = Path(os.environ.get(ENV_DIR) or ROOT / "changes")
    (p / "drafts").mkdir(parents=True, exist_ok=True)
    return p


def _digits(label: str, v) -> str:
    s = str(v or "").strip()
    if not re.fullmatch(r"\d{1,20}", s):
        raise ValueError(f"{label} は数字（受け取った値: {v!r}）")
    return s


def _ids(label: str, v) -> List[str]:
    items = v if isinstance(v, list) else re.split(r"[,\s、]+", str(v or ""))
    out = [_digits(label, x) for x in items if str(x).strip()]
    if not out:
        raise ValueError(f"{label} を 1 つ以上渡す")
    if len(out) > MAX_ITEMS:
        raise ValueError(f"{label} は 1 回に {MAX_ITEMS} 個まで（受け取った数: {len(out)}）")
    return list(dict.fromkeys(out))


def frozen_reason(campaign_id: str = "", campaign_name: str = "") -> Optional[str]:
    """検証中で変えないキャンペーン（ADS_FROZEN_CAMPAIGNS の鍵は、名前でも ID でもよい）。"""
    for key, (until, reason) in FROZEN_CAMPAIGNS.items():
        if key and (key == str(campaign_id) or (campaign_name and key in campaign_name)):
            return f"検証中で変えないキャンペーン（{until} まで。{reason}）"
    return None


def _normalize(kind: str, params: dict) -> dict:
    if kind not in KINDS:
        bad = f"。{'・'.join(NOT_DRAFTED)}は、この版では下書きを作らない（提案の文だけにする）"
        raise ValueError(f"種類は {' / '.join(KINDS)} のどれか（受け取った値: {kind!r}）{bad}")
    p = dict(params or {})
    if kind == "negative_keywords":
        words = p.get("keywords") or []
        words = words if isinstance(words, list) else [w for w in re.split(r"[\n,、]+", str(words))]
        words = list(dict.fromkeys(w.strip() for w in words if str(w).strip()))
        if not words or len(words) > MAX_ITEMS:
            raise ValueError(f"keywords は 1〜{MAX_ITEMS} 語")
        if any(len(w) > 80 for w in words):
            raise ValueError("除外キーワードは 1 語 80 文字まで")
        mt = str(p.get("match_type") or "EXACT").upper()
        if mt not in MATCH:
            raise ValueError(f"match_type は {' / '.join(MATCH)} のどれか")
        return {"campaign_id": _digits("campaign_id", p.get("campaign_id")), "keywords": words, "match_type": mt,
                "campaign_name": str(p.get("campaign_name") or "")}
    if kind == "pause_keywords":
        return {"ad_group_id": _digits("ad_group_id", p.get("ad_group_id")), "criterion_ids": _ids("criterion_ids", p.get("criterion_ids")),
                "campaign_id": str(p.get("campaign_id") or ""), "campaign_name": str(p.get("campaign_name") or "")}
    if kind == "pause_ads":
        return {"ad_group_id": _digits("ad_group_id", p.get("ad_group_id")), "ad_ids": _ids("ad_ids", p.get("ad_ids")),
                "campaign_id": str(p.get("campaign_id") or ""), "campaign_name": str(p.get("campaign_name") or "")}
    amount = p.get("new_amount_yen")
    if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
        raise ValueError("new_amount_yen は 1 以上の整数（円）")
    return {"budget_id": _digits("budget_id", p.get("budget_id")), "new_amount_yen": amount,
            "campaign_id": str(p.get("campaign_id") or ""), "campaign_name": str(p.get("campaign_name") or "")}


def propose(customer_id: str, kind: str, params: dict, reason: str, now: Optional[datetime] = None) -> dict:
    """下書きを 1 件作って保存する。API は呼ばない。状態は必ず「下書き」。"""
    cid = gaql.normalize_customer_id(customer_id)  # 許可リストに無い ID はここで断る
    reason = str(reason or "").strip()
    if len(reason) < 5:
        raise ValueError("理由（なぜ変えるか、根拠の点検や数字）を 5 文字以上で書く")
    body = _normalize(kind, params)
    why = frozen_reason(body.get("campaign_id", ""), body.get("campaign_name", ""))
    if why:
        raise ValueError(f"{why}なので、下書きも作らない")
    now = now or datetime.now()
    did = f"C-{now:%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"
    draft = {"id": did, "作成": now.isoformat(timespec="seconds"), "アカウント": cid, "種類": kind,
             "種類の名前": KINDS[kind]["名前"], "段": KINDS[kind]["段"], "中身": body, "理由": reason[:500],
             "誰の提案": OPINION, "状態": "下書き"}
    path = changes_dir() / "drafts" / f"{did}.json"
    path.write_text(json.dumps(draft, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"対象アカウント": cid, "期間": "指定なし", "単位": "下書き 1 件", "下書き": draft, "保存先": str(path),
            "次に本人がすること": [f"端末で `uv run ochinana-ads-change review {did}` を動かし、中身と検査の結果を見る",
                              f"よければ、端末で `ADS_ENABLE_CHANGES=1 uv run ochinana-ads-change apply {did}` を動かし、出た確認の語を打つ"],
            "注意": "AI はこの下書きを承認も実行もできない。実行は本人の端末だけ（原則 2）"}


def list_drafts(limit: int = 20) -> dict:
    folder = changes_dir() / "drafts"
    rows = []
    for f in sorted(folder.glob("C-*.json"), reverse=True)[: max(1, min(int(limit), 100))]:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        rows.append({k: d.get(k) for k in ("id", "作成", "アカウント", "種類の名前", "段", "状態", "理由")})
    log = changes_dir() / "log.jsonl"
    done = sum(1 for _ in log.open(encoding="utf-8")) if log.exists() else 0
    return {"対象アカウント": "すべて", "期間": "記録の全期間", "単位": "下書き 1 件ごと（新しい順）", "下書き": rows,
            "実行の記録の件数": done, "保存先": str(folder)}
