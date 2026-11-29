"""Meta 広告の数字を、Google 用の 4 つの仕組み（レポートの数字の束・外れ・変更の前後・点検）に流す。

守り（meta.py と同じ）:
- 呼ぶのは meta.Client の GET だけ。許可リスト（meta.require_allowed）を、API を呼ぶ前に必ず通す。
- AI を API で呼ばない。外へ送るのは Meta の GET だけ。

数え方の決めごと（束・外れ・前後で同じ）:
- 「クリック数」はリンククリック（inline_link_clicks）。クリック(すべて) にはいいね！なども入り、Google のクリックと比べられない（65 §4-1・§4-3）。
- 「コンバージョン」は Meta の「結果」（results）。結果は目的と設定ごとに数える物が違うので、**種類が 1 つのときだけ**数える。
  種類が混ざるときは足さない（束は result_kind で 1 つ選ぶまで作らない。外れ・前後は、その対象の成果の判定をしない）。
- 「コンバージョン値」は入れない（results に値は無い。購入の値は action_values で、ここでは読まない）。
- 金額は円だけ（Google の道具と同じく、円以外は換算しないで断る）。

列の意味・窓・計上日は 媒体仕様メモ/Meta広告の基礎/65_APIとレポートの取り出し.md（§3・§4・§6-2）。
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from typing import Dict, Iterable, List, Optional, Tuple

from . import convert, gaql, kb, meta, monitor, numcheck, report, stats
from .tools import _int_in, _opt_num  # 引数の確かめは Google の道具と同じものを使う

MEDIA = "Meta"
OPINION = monitor.OPINION
LEVEL_JA = {"campaign": "キャンペーン", "adset": "広告セット", "ad": "広告", "account": "アカウント全体"}

# ---- 外れ（get_anomalies の Meta 版） ----
CONV_LAG_DAYS = 2      # 65 §6-2 の案: 計上日が mixed なので、成果の 0 件の判定は 2 日以上の遅れを見込む〔推測〕
CONV_SPIKE = 2         # 36 §3-1 D4: イベントの受信が「急に 2 倍」〔当てはめ〕（Google は 3 倍）
ACTIVE_STATUSES = ("ACTIVE", "IN_PROCESS", "WITH_ISSUES")  # 配信するはずの状態。WITH_ISSUES は外れを見たい側に入れる

# ---- 点検（run_checks の Meta 版）。しきい値の出どころは CHECKS_BASIS ----
WEEKLY_RESULTS = 50          # 公式: 最後の大幅な編集から 1 週間で約 50 件（M-学習-002）
ZERO_RESULT_MULT = 3         # 3 の法則: 単価の 3 倍を使って 0 件なら偶然とは言いにくい（35 §4-1）〔推測。統計の一般則〕
CTR_MIN_IMPRESSIONS = 500    # 公式: 関連度診断はインプレッション 500 未満の広告では出ない（M-オークション-009）。同じ線を借りた
CTR_RATIO = 0.5              # 目安〔推論〕: 同じ目的のほかの広告のリンクの CTR の半分未満
CTR_ALPHA = 0.01             # 目安〔推論〕: 誤報を減らすため厳しめ（monitor.CTR_ALPHA と同じ）
FREQ_HIGH = 3.0              # 目安〔推論〕: 公式の記述は「広告セットあたり平均 1〜2 になる」（M-計測-259）だけで、上限の数字は無い
FREQ_MAX_DAYS = 14           # 期間が長いと頻度は自然に上がる。14 日より長い期間では判定しない〔推論〕
MIN_DAYS_WEEKLY = 7          # 週 50 件の点検は 7 日以上の期間で


# =====================================================================
# 共通の部品
# =====================================================================

def _client(client: Optional[meta.Client]) -> meta.Client:
    return client or meta.Client()


def _mcite(file: str, key: str, section: str = "") -> dict:
    """Meta の知識ベースの表の行を引く（読めなくても落とさない）。"""
    with kb.use_media("meta"):
        return kb.cite(file, key, section)


def _mcite_line(file: str, needle: str, section: str = "") -> dict:
    with kb.use_media("meta"):
        return kb.cite_line(file, needle, section)


def _account(c: meta.Client, aid: str) -> dict:
    """広告アカウントの名前・通貨・タイムゾーン。読めなければ空（行の通貨で代える）。"""
    try:
        return c.get(f"/act_{aid}", {"fields": "name,currency,timezone_name"}) or {}
    except meta.MetaError:
        return {}


def _today(info: dict) -> date:
    try:
        from zoneinfo import ZoneInfo

        return datetime.now(ZoneInfo(info["timezone_name"])).date()
    except Exception:
        return date.today()


def _require_jpy(info: dict, raw: Iterable[dict]) -> str:
    cur = info.get("currency") or next((r.get("account_currency") for r in raw if r.get("account_currency")), "")
    if cur:
        convert.require_jpy(cur)
    return cur or "不明"


def _label(aid: str, info: dict) -> str:
    return f"Meta 広告 {aid}" + (f"（{info['name']}）" if info.get("name") else "")


def _tz(info: dict) -> str:
    return info.get("timezone_name") or "広告アカウントのタイムゾーン"


def _check_level(level: str, allowed: Tuple[str, ...]) -> str:
    if level not in allowed:
        raise ValueError(f"level は {' / '.join(allowed)} のどれか（受け取った値: {level!r}）")
    return level


def _campaign_id(v: str) -> str:
    s = str(v or "").strip()
    if s and not s.isdigit():
        raise ValueError(f"campaign_id は数字（受け取った値: {v!r}）")
    return s


def _target(r: dict, level: str) -> Tuple[str, str]:
    """（キー, 表示名）。広告セットは「キャンペーン / 広告セット」と出す。"""
    if level == "adset":
        return str(r.get("adset_id") or r.get("adset_name") or "（名前なし）"), \
            f"{r.get('campaign_name') or ''} / {r.get('adset_name') or ''}"
    if level == "ad":
        return str(r.get("ad_id") or r.get("ad_name") or "（名前なし）"), \
            f"{r.get('campaign_name') or ''} / {r.get('adset_name') or ''} / {r.get('ad_name') or ''}"
    return str(r.get("campaign_id") or r.get("campaign_name") or "（名前なし）"), r.get("campaign_name") or "（名前なし）"


def _result(r: dict) -> Tuple[float, str, bool]:
    """（結果の件数, 種類, 1 行の中で種類が混ざっているか）。空は 0 件・種類なし。"""
    v, kind = meta.result_value(r.get("results"))
    if v is None and "・" in kind:
        return 0.0, kind, True
    return float(v or 0), kind, False


# =====================================================================
# 1. Insights の日別の行 → report.py の共通の形
# =====================================================================

def to_report_rows(raw: List[dict], level: str = "campaign") -> List[dict]:
    """meta._insights(..., daily=True) の生の行を、report.py の共通の形に直す。

    返す行は共通の形（date・key・name・media・impressions・clicks・cost・conversions・value）に、
    「結果の種類」（result_kind）と「行の中で種類が混ざる」（result_mixed）を足したもの。種類の扱いは pick_result_kind で決める。
    """
    merged: Dict[Tuple[str, str], dict] = {}
    for r in raw:
        d = r.get("date_start")
        if not d:
            continue
        key, name = _target(r, level)
        res, kind, mixed = _result(r)
        row = merged.setdefault((d, key), {"date": d, "key": key, "name": name, "media": MEDIA, "impressions": 0,
                                           "clicks": 0, "cost": 0.0, "conversions": 0.0, "value": 0.0,
                                           "result_kind": "", "result_mixed": False, "campaign_id": str(r.get("campaign_id") or "")})
        row["impressions"] += int(meta.num(r.get("impressions")) or 0)
        row["clicks"] += int(meta.num(r.get("inline_link_clicks")) or 0)
        row["cost"] = round(row["cost"] + float(meta.num(r.get("spend")) or 0), 6)
        row["conversions"] = round(row["conversions"] + res, 6)
        if kind:
            if row["result_kind"] and row["result_kind"] != kind:
                row["result_mixed"] = True
                row["result_kind"] = "・".join(sorted({*row["result_kind"].split("・"), *kind.split("・")}))
            else:
                row["result_kind"] = kind
        row["result_mixed"] = row["result_mixed"] or mixed
    return sorted(merged.values(), key=lambda r: (r["date"], r["name"]))


def _kinds_by_key(rows: List[dict]) -> Dict[str, set]:
    out: Dict[str, set] = {}
    for r in rows:
        s = out.setdefault(r["key"], set())
        if r["result_kind"]:
            s.update(r["result_kind"].split("・") if r["result_mixed"] else [r["result_kind"]])
    return out


def strip_rows(rows: List[dict]) -> List[dict]:
    """共通の形の欄だけにする（束に保存する元の行に、Meta だけの欄を残さない）。"""
    keep = ("date", "key", "name", "media", *report.RAW)
    return [{k: r[k] for k in keep} for r in rows]


def pick_result_kind(rows: List[dict], result_kind: str = "") -> Tuple[List[dict], dict]:
    """CV（コンバージョン）に当てる「結果」の種類を決める。

    - 種類が 1 つだけ（か、結果が 1 件も無い）: そのまま。
    - 種類が 2 つ以上で result_kind が空: 足さない。どの種類があるかを並べて断る（ValueError）。
    - result_kind を渡した: その種類だけを数える対象（キャンペーン・広告セット）を残し、ほかの種類の対象は
      表示・クリック・費用ごと外す（費用だけ残すと、単価が別の種類の費用で膨らむため）。結果が 1 件も無く種類の分からない対象は残す。
    返すのは（残した行, 決めたことの説明）。
    """
    kinds = _kinds_by_key(rows)
    every = sorted(set().union(*kinds.values())) if kinds else []
    names = {r["key"]: r["name"] for r in rows}
    spend: Dict[str, float] = {}
    for r in rows:
        spend[r["key"]] = spend.get(r["key"], 0.0) + r["cost"]
    want = str(result_kind or "").strip()
    unknown = sorted(names[k] for k, s in kinds.items() if not s)
    if not want:
        if len(every) <= 1:
            info = {"CV に当てた結果の種類": every[0] if every else "なし（期間に結果が 1 件も無い）",
                    "決め方": "結果の種類が 1 つだけなので、その件数をコンバージョンとして数えた"}
            if unknown and every:
                info["結果が 0 件で種類の分からない対象"] = unknown[:20]
            return rows, info
        by_kind = []
        for k in every:
            ks = [key for key, s in kinds.items() if k in s]
            by_kind.append({"種類": k, "対象の数": len(ks), "費用（円）": convert.round_yen(sum(spend[x] for x in ks)),
                            "対象の例": [names[x] for x in ks[:3]]})
        raise ValueError(
            "Meta の「結果」の種類が 2 つ以上ある（" + "・".join(every) + "）。数えている物が違う結果は足さない。"
            "result_kind で 1 つ選ぶ（その種類の対象だけで束を作る）か、campaign_id で 1 つに絞る。種類ごとの内訳: "
            + "; ".join(f"{b['種類']}（{b['対象の数']} 件の対象、費用 {b['費用（円）']:,} 円、例: {'、'.join(b['対象の例'])}）" for b in by_kind))
    if want not in every:
        raise ValueError(f"result_kind {want!r} の結果が、この期間の行に無い。ある種類: {'・'.join(every) or 'なし'}")
    keep = {k for k, s in kinds.items() if s == {want} or not s}
    out = [r for r in rows if r["key"] in keep]
    dropped = sorted(((names[k], convert.round_yen(spend[k]), "・".join(sorted(s))) for k, s in kinds.items() if k not in keep),
                     key=lambda x: -x[1])
    info = {"CV に当てた結果の種類": want, "決め方": "result_kind で指定した種類だけを数え、ほかの種類の対象は数字ごと外した",
            "外した対象の数": len(dropped),
            "外した対象（費用の多い順）": [{"対象": n, "費用（円）": c, "結果の種類": k} for n, c, k in dropped[:20]],
            "外した費用（円）": sum(c for _, c, _ in dropped)}
    if unknown:
        info["結果が 0 件で種類の分からない対象（残した）"] = unknown[:20]
    return out, info


# =====================================================================
# 1. レポートの数字の束（report_numbers の Meta 版）
# =====================================================================

META_DEFS = {
    "クリック数": "リンククリック（inline_link_clicks）。クリック(すべて) ではない",
    "コンバージョン": "Meta の「結果」（results）の件数。種類は「CV に当てた結果」の欄。アトリビューションの窓は広告セットの設定のまま",
    "クリック率": "リンククリック ÷ 表示回数（管理画面の CTR(リンククリックスルー率) と同じ式）",
    "クリック単価": "費用 ÷ リンククリック（CPC(リンククリックの単価) と同じ式）",
    "コンバージョン率": "結果 ÷ リンククリック（Meta の管理画面には無い列。道具の定義）",
    "コンバージョン単価": "費用 ÷ 結果（結果の単価と同じ式）",
}


def report_numbers_meta(account_id: str, start: str, end: str, compare: str = "previous", compare_start: str = "",
                        compare_end: str = "", level: str = "campaign", campaign_id: str = "", result_kind: str = "",
                        target_cpa_yen=None, target_roas=None, lag_days: int = report.LAG_DAYS,
                        max_rows: int = report.MAX_BREAKDOWN, include_daily: bool = True,
                        client: Optional[meta.Client] = None, today: Optional[date] = None) -> dict:
    """Meta の Insights（日別）から、report_numbers・report_numbers_csv と同じ数字の束を作って保存する。"""
    aid = meta.require_allowed(account_id)
    gaql.validate_period(start, end)
    level = _check_level(level, ("campaign", "adset"))
    campaign_id = _campaign_id(campaign_id)
    lag = _int_in("lag_days（成果の遅れとして見る日数）", lag_days, 0, 30)
    max_rows = _int_in("max_rows（内訳の行数）", max_rows, 1, 100)
    t_cpa = _opt_num("target_cpa_yen（目標のコンバージョン単価）", target_cpa_yen)
    t_roas = _opt_num("target_roas（目標の ROAS、%）", target_roas)
    c = _client(client)
    info = _account(c, aid)
    today = today or _today(info)
    s, e = date.fromisoformat(start), date.fromisoformat(end)
    if e >= today:
        raise ValueError(f"終了日は昨日（{(today - timedelta(days=1)).isoformat()}）まで。今日の分はまだ途中")
    if report.period_days(s, e) > 366:
        raise ValueError("期間は 366 日まで")
    if compare_start or compare_end:
        gaql.validate_period(compare_start, compare_end)
        cs, ce = date.fromisoformat(compare_start), date.fromisoformat(compare_end)
        label = "日付で指定"
    else:
        cs, ce, label = report.compare_period(s, e, str(compare).strip())
    if ce >= s and cs <= e:
        raise ValueError("比較期間が今の期間と重なっている")
    raw_cur = meta._insights(c, aid, s.isoformat(), e.isoformat(), level, daily=True)
    raw_prev = meta._insights(c, aid, cs.isoformat(), ce.isoformat(), level, daily=True)
    _require_jpy(info, raw_cur + raw_prev)
    cur_all, prev_all = to_report_rows(raw_cur, level), to_report_rows(raw_prev, level)
    if campaign_id:
        cur_all = [r for r in cur_all if r["campaign_id"] == campaign_id]
        prev_all = [r for r in prev_all if r["campaign_id"] == campaign_id]
    kept, decision = pick_result_kind(cur_all + prev_all, result_kind)
    keys = {r["key"] for r in kept}
    cur = strip_rows([r for r in cur_all if r["key"] in keys])
    prev = strip_rows([r for r in prev_all if r["key"] in keys])
    head = {
        "対象アカウント": _label(aid, info),
        "期間": f"今: {s}〜{e}（{report.period_days(s, e)} 日）／比較: {cs}〜{ce}（{report.period_days(cs, ce)} 日、{label}）。"
              f"{_tz(info)} の日付",
        "単位": f"金額は円、率は %、率の差は pt。内訳は{LEVEL_JA[level]}ごと。クリックはリンククリック、コンバージョンは Meta の「結果」",
    }
    if campaign_id:
        head["絞り込み"] = f"キャンペーン ID {campaign_id}"
    if result_kind:
        head["絞り込み（結果の種類）"] = str(result_kind).strip()
    bundle, nums = report.build(cur, prev, start=s, end=e, cstart=cs, cend=ce, compare_label=label, today=today,
                                lag_days=lag, target_cpa=t_cpa, target_roas=t_roas, max_rows=max_rows,
                                source="Meta 広告の Insights API（GET だけ。読むだけ）", head=head, include_daily=include_daily)
    for d in bundle["指標の定義"]:
        if d["指標"] in META_DEFS:
            d["定義"] = META_DEFS[d["指標"]]
    notes = [
        f"コンバージョンは Meta の「結果」（{decision['CV に当てた結果の種類']}）。結果は目的と設定ごとに数える物が違うので、種類の違う結果は足していない。",
        "クリック数・クリック率・クリック単価はリンククリックの版。クリック(すべて) は使っていない（いいね！・コメントなども入るため）。",
        "コンバージョン値は入れていない（Meta の results に値は無い）。ROAS は出ない。",
        f"計上日は mixed: リンククリックなど Meta の中の操作は表示の日、ウェブの購入など Meta の外の成果は成果の日に付く。日ごとの単価は揺れやすいので、"
        f"日別の表は 7 日平均で読む（35 J07）。直近の {lag} 日は暫定（35 J08。Insights は計上から 28 日たつまで動く）。",
    ]
    if not prev:
        notes.append(f"比較期間（{cs}〜{ce}）に配信の行が無い。前の値は 0 で、差と増減率は比べられない。")
    if min(s, cs) < date(2026, 4, 1) and e >= date(2026, 3, 15):
        notes.append("2026-03（後半から広告主ごとに順次）にクリックスルーの定義が変わった。またぐ比較では結果の数え方が変わっている（35 J05）。")
    bundle["注意"] = notes + list(bundle["注意"])
    bundle["CV に当てた結果"] = decision
    bundle["Meta の注記"] = dict(meta.NOTES)
    bundle["呼び出しの上限"] = meta._limits(c)
    path = numcheck.save_bundle(bundle, nums, rows=sorted(prev + cur, key=lambda r: (r["date"], r["name"])))
    bundle["保存先"] = str(path)
    return bundle


# =====================================================================
# 2. 日別の行を対象ごとに束ねる（外れ・前後で共通）
# =====================================================================

def _days(rows: List[dict], level: str) -> Dict[str, dict]:
    """共通の形の行（to_report_rows）を、対象ごとに {日付: monitor の形} へ束ねる。"""
    out: Dict[str, dict] = {}
    for r in rows:
        key, label = ("account", "アカウント全体") if level == "account" else (r["key"], r["name"])
        g = out.setdefault(key, {"label": label, "campaign_id": r["campaign_id"], "days": {}, "kinds": set(), "mixed": False})
        day = g["days"].setdefault(r["date"], {k: 0 for k in convert.RAW_METRICS})
        day["impressions"] += r["impressions"]
        day["clicks"] += r["clicks"]
        day["cost_micros"] += round(r["cost"] * 1_000_000)
        day["conversions"] += r["conversions"]
        if r["result_kind"]:
            g["kinds"].update(r["result_kind"].split("・"))
        g["mixed"] = g["mixed"] or r["result_mixed"]
    for g in out.values():
        g["mixed"] = g["mixed"] or len(g["kinds"]) > 1
    return out


def _no_conv(days: Dict[str, dict]) -> Dict[str, dict]:
    return {d: {**m, "conversions": 0} for d, m in days.items()}


# =====================================================================
# 2-1. いつもの水準からの外れ（get_anomalies の Meta 版）
# =====================================================================

# monitor.detect の点検の名前 → Meta の名前・確かめること・知識ベースの行・ロジックツリー
_DELIVERY = {
    "D1 配信の停止": ("配信の停止（表示 0）", ("36", "D2", "3-1"),
                  "[配信] 列のエラー・審査中・不承認 → status と effective_status の差 → アカウント・キャンペーンの上限予算と支払い → 終了日・スケジュールの順に見る。止まっている 1 か所だけ直す",
                  "kb_logic_tree(metric='ZERO', media='meta')"),
    "表示回数の下振れ": ("表示回数の下振れ", ("36", "D2", "3-1"),
                  "[配信] 列のステータス、上限予算、オークションの重複・入札の制限の表示を見る",
                  "kb_logic_tree(metric='IMP', direction='下', media='meta')"),
    "クリック数の下振れ": ("リンククリックの下振れ", ("36", "D2", "3-1"),
                   "表示が減ったのか、リンクの CTR が落ちたのかを先に分ける。CTR なら下の点検と同じ",
                   "kb_logic_tree(metric='CTR', direction='下', media='meta')"),
    "クリック率の下振れ": ("リンクの CTR の下振れ", ("35", "G02", ""),
                   "[配信] 列の [過少クリエイティブ]・[広告疲れ]、関連度診断（成果の悪い広告だけ）、配置の内訳を見る",
                   "kb_logic_tree(metric='CTR', direction='下', media='meta')"),
}


def _relabel(r: dict) -> dict:
    name = r["点検"]
    if name not in _DELIVERY:
        return r
    new, (f, key, sec), step, tree = _DELIVERY[name]
    r = dict(r, 点検=new)
    if r["結果"] == "所見あり":
        r["確かめること"] = step
        r["原因を切り分けるには"] = tree
        r["知識ベースの根拠"] = _mcite(f, key, sec)
    return r


def _conv_check(label: str, g: dict, end: date, baseline: List[date]) -> List[dict]:
    """成果（結果）の急変。0 件が 3 ÷ λ 日続く（閾28）か、急に 2 倍（36 §3-1 D4）。end は遅れを見込んだ日。"""
    check = "成果（結果）の急変"
    get = lambda d: (g["days"].get(d.isoformat()) or {}).get("conversions", 0)  # noqa: E731
    imp = lambda d: (g["days"].get(d.isoformat()) or {}).get("impressions", 0)  # noqa: E731
    if g["mixed"]:
        return [monitor._unknown(check, label, f"結果の種類が混ざる（{'・'.join(sorted(g['kinds']))}）ので、足した件数で外れを見ない")]
    served = [d for d in baseline if imp(d) > 0]
    if len(served) < monitor.MIN_BASE_DAYS:
        return []  # 配信の点検の「いつもの水準」で、判定できない理由を出している
    baseline = [d for d in baseline if d >= served[0]]
    total = sum(get(d) for d in baseline)
    if total < monitor.MIN_EVENTS:
        return [monitor._unknown(check, label, f"比べる期間の結果が {total:,.1f} 件で、{monitor.MIN_EVENTS} 件に届かない")]
    lam = total / len(baseline)
    need = math.ceil(3 / lam)
    streak = monitor._zero_streak({d.isoformat(): {"conversions": get(d)} for d in baseline + [end]}, baseline + [end], "conversions")
    y = get(end)
    kind = next(iter(g["kinds"]), "不明")
    cite = _mcite("36", "D4", "3-1")
    base = {"対象": label, "結果": "所見あり", "成果を見た日": end.isoformat(), "結果の種類": kind}
    if streak >= need:
        return [{"点検": check, **base, "重さ": "大",
                 "所見": f"{end} までの結果 0 件が {streak} 日続いている（1 日の平均 {lam:.2f} 件なら、偶然で 5% 未満になるのは {need} 日）",
                 "根拠の数字": {"0 件の連続": streak, "1 日の平均": round(lam, 3), "偶然で 5% 未満になる日数": need,
                              "その間の表示回数": sum(imp(end - timedelta(days=i)) for i in range(streak))},
                 "確かめること": "表示も 0 なら配信の停止。表示があるなら、広告マネージャではなくイベントマネージャの受信を見る → ピクセル・CAPI の停止 → "
                              "カスタムコンバージョンの URL ルール → リンク先を実際に開く。入札・予算は触らない",
                 "原因を切り分けるには": "kb_logic_tree(metric='RES', direction='下', media='meta')",
                 "知識ベースの根拠": cite, "誰の意見": OPINION}]
    if y >= CONV_SPIKE * lam and y >= 3:
        return [{"点検": check, **base, "重さ": "中",
                 "所見": f"{end} の結果が {y:,.1f} 件で、いつもの {lam:.2f} 件の {CONV_SPIKE} 倍以上（二重計上の疑い）",
                 "根拠の数字": {"結果": round(y, 2), "1 日の平均": round(lam, 3), "倍率": round(y / lam, 2)},
                 "確かめること": "イベントマネージャで、ピクセルと CAPI の重複除外（同じ event_name＋event_id）を確かめる。CAPI を入れた日・設定を変えた日なら、まず二重計上を疑う",
                 "原因を切り分けるには": "kb_logic_tree(metric='RES', direction='上', media='meta')",
                 "知識ベースの根拠": cite, "誰の意見": OPINION}]
    return [monitor._ok(check, label)]


def _campaign_status(c: meta.Client, aid: str) -> Optional[Dict[str, dict]]:
    """キャンペーンの effective_status と終了日（GET だけ）。読めなければ None。"""
    try:
        rows = c.get_all(f"/act_{aid}/campaigns", {"fields": "id,name,effective_status,stop_time", "limit": "500"})
    except meta.MetaError:
        return None
    return {str(r.get("id")): r for r in rows if r.get("id")}


def _stopped(st: Optional[dict], end: date) -> str:
    """見る対象から外す理由（外さないなら空）。"""
    if not st:
        return ""
    es = str(st.get("effective_status") or "")
    if es and es not in ACTIVE_STATUSES:
        return es
    stop = str(st.get("stop_time") or "")[:10]
    if stop:
        try:
            if date.fromisoformat(stop) < end:
                return f"終了日 {stop} を過ぎた"
        except ValueError:
            pass
    return ""


def meta_get_anomalies(account_id: str, end: str = "", lookback_days: int = 28, level: str = "campaign",
                       conv_lag_days: int = CONV_LAG_DAYS, client: Optional[meta.Client] = None,
                       today: Optional[date] = None) -> dict:
    """Meta の日別の行で、get_anomalies と同じ計算（いつもの水準からの外れ）を回す。成果は遅れを見込んだ日で見る。"""
    aid = meta.require_allowed(account_id)
    if end:
        gaql.validate_period(end, end)
    level = _check_level(level, ("campaign", "account"))
    lookback = _int_in("lookback_days（比べる日数）", lookback_days, 7, 90)
    clag = _int_in("conv_lag_days（成果の遅れとして見込む日数）", conv_lag_days, CONV_LAG_DAYS, 28)
    c = _client(client)
    info = _account(c, aid)
    today = today or _today(info)
    end_d = date.fromisoformat(end) if end else today - timedelta(days=1)
    if end_d >= today:
        raise ValueError(f"見る日 {end_d.isoformat()} が今日以降。今日の分は途中なので、昨日（{(today - timedelta(days=1)).isoformat()}）までを指定する")
    conv_end = end_d - timedelta(days=clag)
    baseline = monitor.date_range(end_d - timedelta(days=lookback), end_d - timedelta(days=1))
    conv_base = monitor.date_range(conv_end - timedelta(days=lookback), conv_end - timedelta(days=1))
    raw = meta._insights(c, aid, conv_base[0].isoformat(), end_d.isoformat(), "campaign", daily=True)
    _require_jpy(info, raw)
    rows = to_report_rows(raw, "campaign")
    groups = _days(rows, level)
    status = _campaign_status(c, aid) if level == "campaign" else {}
    results: List[dict] = []
    skipped: List[str] = []
    table = []
    for key, g in sorted(groups.items(), key=lambda x: x[1]["label"]):
        why = _stopped((status or {}).get(g["campaign_id"]), end_d) if level == "campaign" else ""
        if why:
            skipped.append(f"{g['label']}（{why}）")
            continue
        found = monitor.detect(g["label"], {"status": "ENABLED"}, _no_conv(g["days"]), end_d, baseline, budget_checks=False)
        results.extend(_relabel(r) for r in found if not r["点検"].startswith("D4"))
        results.extend(_conv_check(g["label"], g, conv_end, conv_base))
        y = g["days"].get(end_d.isoformat()) or {k: 0 for k in convert.RAW_METRICS}
        yc = g["days"].get(conv_end.isoformat()) or {}
        table.append({"対象": g["label"], "表示回数": y["impressions"], "リンククリック": y["clicks"],
                      "費用（円）": convert.micros_to_yen(y["cost_micros"]),
                      f"結果（{conv_end.isoformat()}）": None if g["mixed"] else round(yc.get("conversions", 0), 2),
                      "結果の種類": "・".join(sorted(g["kinds"])) or None})
    summary = monitor.summarize(results)
    notes = [
        f"成果（結果）は、見た日 {end_d} ではなく {clag} 日前の {conv_end} で見た。計上日が mixed（ウェブの購入などは成果の日）で、"
        "Insights は 15 分ごとに更新され計上から 28 日動くので、直近の日の結果は少なく出る（65 §6-2 の案）。",
        "クリックはリンククリック。比べる相手は、同じ曜日が 3 日以上あれば同じ曜日の平均、無ければ前の日数ぶんの平均（Google の get_anomalies と同じ計算）。",
        "偶然の範囲はポアソン分布（いちばん単純なモデル）。実際の広告の数字はこれより大きく揺れるので、外れても誤報のことがある。",
        "予算に対する費用（Meta は 1 日に日予算の 175% まで、週で 7 倍まで。36 §3-1 D3）は、予算を Insights で読めないので見ていない。管理画面で見る。",
        "結果の種類が混ざる対象は、成果の外れを判定しない（数えている物が違う結果は足さない）。",
        "所見は「AI の提案（未承認）」。止める・戻すなどの変更は運用者が決める。日次では目標・予算・素材を変えない（36 §3-1）。",
    ]
    if status is None:
        notes.append("キャンペーンの配信の状態（effective_status）を読めなかった。止めたキャンペーンも「配信の停止」として出ることがある。")
    if skipped:
        notes.append(f"配信していない状態のキャンペーンは対象外にした: {'、'.join(skipped[:10])}{' ほか' if len(skipped) > 10 else ''}")
    if not groups:
        notes.append("比べる期間に配信の行が無いので、見る対象が無い。")
    return {
        "対象アカウント": _label(aid, info),
        "期間": (f"見た日: {end_d}（成果は {conv_end}）／比べた相手: {baseline[0]}〜{baseline[-1]}（{len(baseline)} 日。"
               f"成果は {conv_base[0]}〜{conv_base[-1]}）（{_tz(info)} の日付）"),
        "単位": f"{LEVEL_JA[level]}{'' if level == 'account' else 'ごと'}の、見た日の外れ。金額は円",
        **summary,
        "見た日の数字": table,
        "誰の意見": OPINION,
        "判定の範囲": [
            "配信の停止: 表示 0 回が、いつもの水準のポアソンの範囲の外なら所見（大）。",
            "表示・リンククリックの下振れ: いつもの水準のポアソンの範囲より下。2 日続けば中、1 日なら小。いつもの水準が 1 日 5 未満なら判定できない。",
            "リンクの CTR の下振れ: 2 つの率の検定で p 値 1% 未満かつ低いとき（小）。",
            f"成果（結果）の急変: 0 件が 3 ÷（1 日の平均）日以上続く（閾28、大）、または平均の {CONV_SPIKE} 倍以上（36 §3-1 D4、中）。"
            f"比べる期間の結果が {monitor.MIN_EVENTS} 件未満なら判定できない。",
            "件数の線（10 件・1 日 5 など）は道具の置き値で、公式の数字ではない。",
        ],
        "注記": notes,
        "根拠": [_mcite("36", "D2", "3-1"), _mcite("36", "D4", "3-1"), _mcite("35", "J07"), _mcite("35", "J08"),
               {"メモ": "65_APIとレポートの取り出し.md", "節": "6-2", "本文": "成果の 0 件の判定は 2 日以上の遅れを見込む（案）"}],
        "呼び出しの上限": meta._limits(c),
    }


# =====================================================================
# 2-2. 変更の前後（measure_effect の Meta 版）
# =====================================================================

EFFECT_MAX_DAYS = 90
EFFECT_MAX_TARGETS = 20
_CONV_ROWS = ("コンバージョン数", "コンバージョン率（%）", "コンバージョン単価（円）")
_RENAME = {"クリック数": "リンククリック", "クリック率（%）": "リンクの CTR（%）", "平均クリック単価（円）": "CPC(リンク)（円）",
           "コンバージョン数": "結果の件数", "コンバージョン率（%）": "結果 ÷ リンククリック（%）",
           "コンバージョン単価（円）": "結果の単価（円）"}


def _meta_rows(rows: List[dict], mixed: bool, kinds: set) -> List[dict]:
    out = []
    for r in rows:
        if mixed and r["指標"] in _CONV_ROWS:
            r = {"指標": r["指標"], **monitor._undecidable(f"結果の種類が混ざる（{'・'.join(sorted(kinds))}）ので足さない。"
                                                          "キャンペーンか広告セットの単位で見る")}
        out.append({**r, "指標": _RENAME.get(r["指標"], r["指標"])})
    return out


def meta_measure_effect(account_id: str, change_date: str, days_before: int = 14, days_after: int = 14,
                        level: str = "campaign", campaign_id: str = "", lag_days: int = monitor.LAG_DAYS,
                        skip_days: int = 0, client: Optional[meta.Client] = None, today: Optional[date] = None) -> dict:
    """Meta の日別の行で、measure_effect と同じ計算（変更の前後の差と偶然の範囲）を回す。因果とは言わない。"""
    aid = meta.require_allowed(account_id)
    gaql.validate_period(change_date, change_date)
    level = _check_level(level, ("campaign", "adset", "account"))
    campaign_id = _campaign_id(campaign_id)
    nb = _int_in("days_before（前の日数）", days_before, 1, EFFECT_MAX_DAYS)
    na = _int_in("days_after（後の日数）", days_after, 1, EFFECT_MAX_DAYS)
    lag = _int_in("lag_days（成果の遅れとして外す日数）", lag_days, 0, 30)
    skip = _int_in("skip_days（変更直後に外す日数）", skip_days, 0, 30)
    c = _client(client)
    info = _account(c, aid)
    today = today or _today(info)
    yesterday = today - timedelta(days=1)
    d0 = date.fromisoformat(change_date)
    if d0 >= today:
        raise ValueError(f"変更日 {change_date} が今日（{today.isoformat()}）以降。前後を比べられるのは過去の変更だけ")
    before = monitor.date_range(d0 - timedelta(days=nb), d0 - timedelta(days=1))
    after_start = d0 + timedelta(days=1 + skip)
    after_end = min(d0 + timedelta(days=skip + na), yesterday)
    if after_start > after_end:
        raise ValueError(f"変更日の翌日{f'から {skip} 日を外した日' if skip else ''}以降の実績がまだ無い"
                         f"（後の期間が {after_start.isoformat()} から始まり、昨日 {yesterday.isoformat()} を越える）")
    after = monitor.date_range(after_start, after_end)
    confirmed_until = today - timedelta(days=lag + 1) if lag else yesterday
    fetch_level = "adset" if level == "adset" else "campaign"
    raw = meta._insights(c, aid, before[0].isoformat(), after[-1].isoformat(), fetch_level, daily=True)
    _require_jpy(info, raw)
    rows = to_report_rows(raw, fetch_level)
    if campaign_id:
        rows = [r for r in rows if r["campaign_id"] == campaign_id]
    groups = _days(rows, level if level != "account" else "campaign")
    total_days: Dict[str, dict] = {}
    kinds: set = set()
    for g in groups.values():
        kinds |= g["kinds"]
        for d, m in g["days"].items():
            t = total_days.setdefault(d, {k: 0 for k in convert.RAW_METRICS})
            for k in convert.RAW_METRICS:
                t[k] += m[k]
    total_mixed = len(kinds) > 1 or any(g["mixed"] for g in groups.values())
    total = monitor.before_after(total_days, before, after, confirmed_until)
    total.pop("_cost")
    blocks = []
    if level != "account":
        for g in groups.values():
            b = monitor.before_after(g["days"], before, after, confirmed_until)
            cost = b.pop("_cost")
            blocks.append((cost, {"対象": g["label"], "結果の種類": "・".join(sorted(g["kinds"])) or None,
                                  "行": _meta_rows(b["行"], g["mixed"], g["kinds"])}))
        blocks.sort(key=lambda x: -x[0])
    mix, even = monitor.weekday_mix(before, after)
    notes = ["これは変更の「前後の差」で、変更が原因だとは言えない。同じ時期のほかの変更・季節・競合・需要の動きも入る。"
             "Meta の変更の履歴はこの道具では読めないので、管理画面の［アクティビティ履歴］でほかの変更を確かめる。"
             "比べる相手（変更しなかったキャンペーン）の同じ期間の変化も見る。",
             "クリックはリンククリック、成果は Meta の「結果」（種類が混ざる対象は足さない）。"]
    if len(after) < na:
        notes.append(f"後の期間は昨日までしか無いので、{na} 日のうち {len(after)} 日で比べた。")
    lagged = [d for d in after if d > confirmed_until]
    if lagged:
        notes.append(f"{confirmed_until.isoformat()} より後の {len(lagged)} 日は、結果を未確定とみなして結果の件数・率・単価から外した（lag_days={lag}）。"
                     "Meta の Insights は計上から 28 日たつまで動き、直近 7 日は暫定として読む（35 J08）。表示・クリック・費用は外していない。")
    if not skip:
        notes.append("ターゲット・素材・最適化イベント・入札戦略の変更、新しい広告の追加、7 日以上の停止は「大幅な編集」で、情報収集期間に戻る"
                     "（最後の大幅な編集から 1 週間で約 50 件の結果で抜ける。M-学習-002）。skip_days で変更直後の日を外せる。")
    if not even:
        notes.append("前と後で曜日の構成が違う（日数を 7 の倍数にすると、そろう）。曜日で数字が動く広告では、それだけで差が出る。")
    if total_mixed and level == "account":
        notes.append(f"アカウント全体では結果の種類が混ざる（{'・'.join(sorted(kinds))}）ので、結果の件数・率・単価は判定しない。")
    small = [r["指標"] for r in total["行"] if r.get("判定") == "判定できない"]
    if small and not total_mixed:
        notes.append(f"判定できない指標がある（{'、'.join(_RENAME.get(x, x) for x in small)}）。件数が足りないだけで、「効かなかった」という意味ではない。")
    notes.append("件数の幅は、前の期間の水準をそのまま正しいとみなして出している（前の期間自体の揺れは入れていない）。幅の外でも「確かな差」とは言い切らない。")
    out = {
        "対象アカウント": _label(aid, info),
        "期間": (f"前: {before[0]}〜{before[-1]}（{len(before)} 日）／後: {after[0]}〜{after[-1]}（{len(after)} 日）。"
               f"変更日 {change_date} は比べに入れない（{_tz(info)} の日付）"),
        "単位": f"{'アカウント全体' if level == 'account' else LEVEL_JA[level] + 'ごとと合計'}の前後の比べ。金額は円、率は %",
        "これは何か": "変更の前後の差を、偶然の範囲と並べたもの。因果の判定ではない。",
        "条件": {"変更日": change_date, "前の日数": nb, "後の日数": na, "変更直後に外した日数": skip,
               "成果の遅れとして外した日数": lag, "成果を確定とみなした最後の日": confirmed_until.isoformat(),
               "キャンペーン ID": campaign_id or "指定なし（全部）"},
        "曜日の数": mix,
        "合計": _meta_rows(total["行"], total_mixed, kinds),
    }
    if level != "account":
        out["対象の数"] = {"実績のある対象": len(blocks), "表示している数": min(EFFECT_MAX_TARGETS, len(blocks))}
        out[f"{LEVEL_JA[level]}ごと"] = [b for _, b in blocks[:EFFECT_MAX_TARGETS]]
    out["判定の範囲"] = [
        "件数（表示・リンククリック・結果）: 前の 1 日あたりの水準が続いたときに後の期間で偶然に出る範囲（ポアソン分布）に入るか。",
        "率（リンクの CTR・結果 ÷ リンククリック）: 2 つの率の検定（期待される件数が 5 未満ならフィッシャーの正確検定）、有意水準 5%。",
        "単価（CPC(リンク)・結果の単価）: 分母の件数の 95% の幅から単価の幅を出し、前後の幅が重なるか。",
        f"前後合わせて {monitor.MIN_EVENTS} 件に届かない指標は「判定できない」（目安。公式の数字ではない）。",
        "結果 ÷ リンククリックが 100% を超える（リンクのクリックを経ない成果がある）ときは、率の検定にのらない。",
    ]
    out["注記"] = notes
    out["根拠"] = [_mcite_line("36", "1 広告セットで週 50 件"), _mcite("35", "J07"), _mcite("35", "J08"), _mcite("35", "J05")]
    out["呼び出しの上限"] = meta._limits(c)
    return out


# =====================================================================
# 3. 点検（run_checks の Meta 版）。Insights の GET だけで判定できるもの
# =====================================================================

CHECKS_BASIS = {
    "MC01": {"メモ": ["35_運用の型_監査チェックリスト.md §4-1（3 の法則）・§3 G14（リンク先）", "36_運用の型_Metaへの当てはめ.md §3-1 D4"],
             "rules の id": ["M-学習-002"],
             "しきい値": f"同じ最適化の広告セットの結果の単価の {ZERO_RESULT_MULT} 倍を使って 0 件（3 の法則からの目安〔推測〕。公式の数字ではない）"},
    "MC02": {"メモ": ["36_運用の型_Metaへの当てはめ.md §3-2 W2", "35_運用の型_監査チェックリスト.md §3 C03・D05", "00_全体像.md §6-5"],
             "rules の id": ["M-学習-002", "M-学習-005", "M-学習-006"],
             "しきい値": f"1 週間あたり約 {WEEKLY_RESULTS} 件（公式の数字。M-学習-002）。期間の結果を 7 日に直して比べる（直し方は道具の計算）"},
    "MC03": {"メモ": ["35_運用の型_監査チェックリスト.md §3 G02・G03・G11", "01_オークションと配信の仕組み.md §8-1・§8-4", "28_運用の型.md（[広告疲れ] の打ち手）"],
             "rules の id": ["M-オークション-009", "M-オークション-012", "M-広告-015", "M-運用-057"],
             "しきい値": f"表示 {CTR_MIN_IMPRESSIONS} 回以上（関連度診断が出る最低の表示回数。公式の数字 M-オークション-009 を借りた）で、"
                     f"同じ目的のほかの広告のリンクの CTR の {CTR_RATIO} 倍未満かつ p 値 {CTR_ALPHA} 未満（目安〔推論〕。公式の数字ではない）"},
    "MC04": {"メモ": ["01_オークションと配信の仕組み.md §8-1・§8-4", "ロジックツリー/L1_表示・リーチ・CPM.md（FRQ-上）"],
             "rules の id": ["M-計測-259", "M-オークション-023", "M-広告-015"],
             "しきい値": f"期間（{FREQ_MAX_DAYS} 日以内）のフリークエンシーが {FREQ_HIGH} 以上（目安〔推論〕。公式の数字ではない。公式は「平均 1〜2 になる」とだけ書き、上限の数字は無い）"},
    "MC05": {"メモ": ["35_運用の型_監査チェックリスト.md §3 J03", "65_APIとレポートの取り出し.md §4-1・§4-3", "36_運用の型_Metaへの当てはめ.md §3-4"],
             "rules の id": ["M-計測-011", "M-運用-012"],
             "しきい値": "1 つのキャンペーンの中で、結果の種類（indicator）が 2 つ以上（しきい値なし。種類の数だけで判定）"},
}
CHECK_NAMES = {"MC01": "MC01 消化があるのに結果が 0", "MC02": "MC02 週 50 件に届かない広告セット",
               "MC03": "MC03 リンクの CTR の低い広告", "MC04": "MC04 頻度の高い広告セット",
               "MC05": "MC05 結果の種類が混ざったキャンペーン"}
CHECK_CITES = {"MC01": ("36", "D4", "3-1"), "MC02": ("36", "W2", "3-2"), "MC03": ("35", "G02", ""),
               "MC04": ("35", "G03", ""), "MC05": ("35", "J03", "")}


def _source(cid: str) -> dict:
    f, key, sec = CHECK_CITES[cid]
    return {**CHECKS_BASIS[cid], "引いた行": _mcite(f, key, sec)}


def _found(cid: str, target: str, weight: str, grade: str, summary: str, numbers: dict, fixes: List[str]) -> dict:
    assert weight in monitor.WEIGHT_ORDER
    return {"点検": CHECK_NAMES[cid], "対象": target, "結果": "所見あり", "重さ": weight, "監査の重大度（35 §2-6）": grade,
            "所見": summary, "根拠の数字": numbers, "直し方の案": fixes, "知識ベースの出どころ": _source(cid), "誰の意見": OPINION}


def _period_rows(raw: List[dict], level: str) -> List[dict]:
    out = []
    for r in raw:
        key, name = _target(r, level)
        res, kind, mixed = _result(r)
        out.append({"key": key, "name": name, "campaign_id": str(r.get("campaign_id") or ""), "campaign": r.get("campaign_name") or "",
                    "objective": r.get("objective") or "", "goal": r.get("optimization_goal") or "",
                    "impressions": int(meta.num(r.get("impressions")) or 0), "link": int(meta.num(r.get("inline_link_clicks")) or 0),
                    "spend": float(meta.num(r.get("spend")) or 0), "results": res, "kind": kind, "mixed": mixed,
                    "frequency": meta.num(r.get("frequency"))})
    return out


def _mc01(adsets: List[dict], target_cpa: Optional[float]) -> List[dict]:
    out = []
    for a in adsets:
        if a["spend"] <= 0 or a["results"] > 0 or a["mixed"]:
            continue
        peers = [p for p in adsets if p is not a and p["goal"] == a["goal"] and p["results"] > 0 and not p["mixed"]]
        ref = target_cpa or (sum(p["spend"] for p in peers) / sum(p["results"] for p in peers) if peers else None)
        if not ref:
            out.append(monitor._unknown(CHECK_NAMES["MC01"], a["name"],
                                        f"消化 {convert.round_yen(a['spend']):,} 円で結果 0 件だが、比べる単価が無い"
                                        f"（同じ最適化 {a['goal'] or '不明'} の広告セットに結果が無い）。target_cpa_yen を渡すと判定する"))
            continue
        nums = {"消化金額（円）": convert.round_yen(a["spend"]), "結果": 0, "表示回数": a["impressions"], "リンククリック": a["link"],
                "比べた単価（円）": convert.round_yen(ref), "比べた単価の出どころ": "target_cpa_yen" if target_cpa else
                f"同じ最適化（{a['goal']}）の広告セット {len(peers)} 本の 費用 ÷ 結果", "最適化": a["goal"] or None}
        if a["spend"] >= ZERO_RESULT_MULT * ref:
            out.append(_found("MC01", a["name"], "中", "確",
                              f"消化 {convert.round_yen(a['spend']):,} 円（単価 {convert.round_yen(ref):,} 円の {a['spend'] / ref:.1f} 倍）で、結果が 0 件",
                              nums, ["表示もクリックもあるなら、計測を先に疑う: イベントマネージャで最適化イベントの受信・ピクセルと CAPI の状態を確かめる",
                                     "リンク先を実際に開く（リンク切れ・リダイレクトで計測が落ちていないか。35 G14）",
                                     "計測が正しいなら、素材とリンク先の一致を見る。最適化イベントが週 50 件に遠いなら、手前のイベントへ（大幅な編集なので 1 回でまとめる）"]))
        else:
            out.append(monitor._ok(CHECK_NAMES["MC01"], a["name"]))
    return out


def _mc02(adsets: List[dict], days: int) -> List[dict]:
    out = []
    for a in adsets:
        if a["spend"] <= 0:
            continue
        if days < MIN_DAYS_WEEKLY:
            out.append(monitor._unknown(CHECK_NAMES["MC02"], a["name"], f"期間が {days} 日で、{MIN_DAYS_WEEKLY} 日に届かない（週の件数を出せない）"))
            continue
        if a["mixed"]:
            out.append(monitor._unknown(CHECK_NAMES["MC02"], a["name"], f"結果の種類が混ざる（{a['kind']}）ので数えない"))
            continue
        weekly = a["results"] / days * 7
        if weekly < WEEKLY_RESULTS:
            out.append(_found("MC02", a["name"], "小", "確",
                              f"結果が 1 週間あたり {weekly:.1f} 件で、情報収集期間を抜ける目安の約 {WEEKLY_RESULTS} 件に届かない（「情報収集が不十分」になりうる）",
                              {"期間の結果": round(a["results"], 2), "期間の日数": days, "1 週間あたり": round(weekly, 1),
                               "結果の種類": a["kind"] or None, "最適化": a["goal"] or None},
                              ["[配信] 列で「情報収集が不十分」かを確かめる（Insights では読めない）",
                               "似た広告セットを結合して件数を集める（置ける数 ＝ 週の予算 ÷（50 × 単価）。35 C03）",
                               "最適化イベントを件数の多い手前のもの（購入 → カート追加など）にする。結合も手前のイベントも大幅な編集なので、1 回でまとめる",
                               "成果が合っていれば止めない（ステータスは件数の不足を言っているだけ。00 §6-5）"]))
        else:
            out.append(monitor._ok(CHECK_NAMES["MC02"], a["name"]))
    return out


def _mc03(ads: List[dict]) -> List[dict]:
    out = []
    by_obj: Dict[str, List[dict]] = {}
    for a in ads:
        by_obj.setdefault(a["objective"], []).append(a)
    for obj, group in by_obj.items():
        for a in group:
            if a["impressions"] < CTR_MIN_IMPRESSIONS:
                continue
            others = [p for p in group if p is not a]
            o_imp, o_link = sum(p["impressions"] for p in others), sum(p["link"] for p in others)
            if not others or o_imp < CTR_MIN_IMPRESSIONS or o_link + a["link"] < monitor.MIN_EVENTS:
                out.append(monitor._unknown(CHECK_NAMES["MC03"], a["name"],
                                            f"同じ目的（{obj or '不明'}）のほかの広告の表示・リンククリックが少なく、比べられない"))
                continue
            ctr, o_ctr = a["link"] / a["impressions"], o_link / o_imp
            t = stats.two_proportion_test(o_link, o_imp, a["link"], a["impressions"])
            if ctr < CTR_RATIO * o_ctr and t["p"] < CTR_ALPHA:
                out.append(_found("MC03", a["name"], "小", "確",
                                  f"リンクの CTR が {ctr * 100:.2f}% で、同じ目的のほかの広告（{o_ctr * 100:.2f}%）の半分未満（p 値 {t['p']:.4f}）",
                                  {"リンクの CTR（%）": round(ctr * 100, 2), "ほかの広告のリンクの CTR（%）": round(o_ctr * 100, 2),
                                   "表示回数": a["impressions"], "リンククリック": a["link"], "比べた広告の数": len(others),
                                   "目的": obj or None, "p 値": round(t["p"], 6), "方法": t["方法"]},
                                  ["[配信] 列で [過少クリエイティブ]・[広告疲れ] が出ていないか見る（Insights では読めない）",
                                   "関連度診断を見る（成果の悪い広告だけ診断に使う。成果が出ていれば CTR が低くても気にしなくてよい。M-オークション-012）",
                                   "直すなら、実質的に異なる素材（訴求の軸・形式・人物の有無）で別の広告を作る。元の広告は止めなくてよい場合がある。広告の追加は大幅な編集なので日を決めてまとめる"]))
            else:
                out.append(monitor._ok(CHECK_NAMES["MC03"], a["name"]))
    return out


def _mc04(adsets: List[dict], days: int) -> List[dict]:
    out = []
    for a in adsets:
        if a["impressions"] <= 0:
            continue
        if days > FREQ_MAX_DAYS:
            out.append(monitor._unknown(CHECK_NAMES["MC04"], a["name"], f"期間が {days} 日で、{FREQ_MAX_DAYS} 日より長い（長い期間では頻度は自然に上がる）。7〜14 日で見る"))
            continue
        f = a["frequency"]
        if f is None:
            out.append(monitor._unknown(CHECK_NAMES["MC04"], a["name"], "フリークエンシーの値が返らなかった"))
            continue
        if f >= FREQ_HIGH:
            out.append(_found("MC04", a["name"], "小", "確",
                              f"{days} 日のフリークエンシーが {f:.2f} 回で、目安の {FREQ_HIGH} 回以上（同じ人に繰り返し出ている）",
                              {"フリークエンシー": round(f, 2), "期間の日数": days, "表示回数": a["impressions"],
                               "目的": a["objective"] or None, "最適化": a["goal"] or None},
                              ["頻度の上昇とともに結果の単価が上がっているかを日別で確かめる（上がっていなければ、そのままでよい）",
                               "[配信] 列の [過少クリエイティブ]・[広告疲れ] を見る",
                               "成果目的では頻度の上限を置けない（リーチ・ThruPlay だけ。M-オークション-023）。実質的に異なる素材を足すか、オーディエンスを広げる",
                               "素材を替えても戻らず、リーチの伸びが止まっているならターゲット飽和を疑い、オーディエンスを広げる（01 §8-4）"]))
        else:
            out.append(monitor._ok(CHECK_NAMES["MC04"], a["name"]))
    return out


def _mc05(adsets: List[dict]) -> List[dict]:
    out = []
    camps: Dict[str, dict] = {}
    for a in adsets:
        c = camps.setdefault(a["campaign_id"] or a["campaign"], {"name": a["campaign"], "kinds": set(), "rows": 0})
        c["rows"] += 1
        if a["kind"]:
            c["kinds"].update(a["kind"].split("・"))
    for c in camps.values():
        if len(c["kinds"]) > 1:
            out.append(_found("MC05", c["name"], "小", "整",
                              f"1 つのキャンペーンの中で、結果の種類が {len(c['kinds'])} つある（{'・'.join(sorted(c['kinds']))}）。キャンペーンの「結果」の合計は意味を持たない",
                              {"結果の種類": sorted(c["kinds"]), "広告セットの数": c["rows"]},
                              ["報告では結果を種類ごとに分けて出す（キャンペーンの合計の結果・単価を書かない）",
                               "広告セットどうしを比べるなら、最適化イベントとアトリビューションの設定をそろえて比べる（35 J03）",
                               "意図した分け方でなければ、最適化イベントをそろえる（大幅な編集なので 1 回でまとめる）"]))
        elif c["kinds"]:
            out.append(monitor._ok(CHECK_NAMES["MC05"], c["name"]))
    return out


def meta_run_checks(account_id: str, start: str, end: str, target_cpa_yen=None,
                    client: Optional[meta.Client] = None, today: Optional[date] = None) -> dict:
    """Meta 広告の小さな点検（5 個）。Insights の GET（広告セット・広告の期間合計）だけで判定できるものに絞る。"""
    aid = meta.require_allowed(account_id)
    gaql.validate_period(start, end)
    t_cpa = _opt_num("target_cpa_yen（目標の結果の単価）", target_cpa_yen)
    c = _client(client)
    info = _account(c, aid)
    today = today or _today(info)
    s, e = date.fromisoformat(start), date.fromisoformat(end)
    if e >= today:
        raise ValueError(f"終了日は昨日（{(today - timedelta(days=1)).isoformat()}）まで。今日の分はまだ途中")
    days = report.period_days(s, e)
    raw_adsets = meta._insights(c, aid, start, end, "adset", daily=False)
    raw_ads = meta._insights(c, aid, start, end, "ad", daily=False)
    _require_jpy(info, raw_adsets + raw_ads)
    adsets, ads = _period_rows(raw_adsets, "adset"), _period_rows(raw_ads, "ad")
    results = _mc01(adsets, t_cpa) + _mc02(adsets, days) + _mc03(ads) + _mc04(adsets, days) + _mc05(adsets)
    summary = monitor.summarize(results)
    notes = [
        "Insights の GET（広告セット・広告の期間合計）で読める数字だけで判定した。[配信] 列のステータス（情報収集が不十分・広告疲れ・審査）、"
        "予算、アトリビューションの設定、イベントマネージャの受信は見ていない。所見の「直し方の案」に、管理画面で確かめることを書いた。",
        "しきい値は、MC02 の週 50 件（公式）と MC03 の表示 500 回（公式の関連度診断の線を借りた）のほかは、公式の数字ではない目安。",
        "Meta に業種別の CTR・CPA の目安の公式の数字は見つかっていない（35 §6）。比べる相手は同じアカウントの中にした。",
        "結果は集計の単位で評価する（キャンペーン予算ならキャンペーン、複数広告なら広告セット。M-運用-012）。広告の単位の所見で配分の良し悪しを決めない。",
        f"直近の日の結果は暫定（Insights は計上から 28 日動く）。期間の終わりが {(today - timedelta(days=7)).isoformat()} より後なら、結果は少なく出る（35 J08）。",
        "所見は「AI の提案（未承認）」。直す操作の多くは大幅な編集なので、直すならまとめて 1 日に（35 §2-6）。",
    ]
    if not adsets:
        notes.append("この期間に配信のある広告セットが無い。")
    return {
        "対象アカウント": _label(aid, info),
        "期間": f"{s}〜{e}（{days} 日、{_tz(info)} の日付）",
        "単位": "点検 1 つ × 対象（広告セット・広告・キャンペーン）1 つごと。金額は円",
        **summary,
        "点検の一覧": [{"点検": CHECK_NAMES[k], "しきい値": v["しきい値"], "知識ベース": v["メモ"], "rules の id": v["rules の id"]}
                    for k, v in CHECKS_BASIS.items()],
        "件数": {"広告セット": len(adsets), "広告": len(ads)},
        "誰の意見": OPINION,
        "注記": notes,
        "Meta の注記": {k: meta.NOTES[k] for k in ("結果", "窓", "計上日", "まだ動く")},
        "呼び出しの上限": meta._limits(c),
    }
