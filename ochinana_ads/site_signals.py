"""GA4・Search Console の数字から作る、小さな所見（2026-11-30）。読むだけ。AI を API で呼ばない。

朝の定例と「今やること」の材料にするため、所見は get_anomalies と同じ「外れ」の形（点検・対象・重さ・所見・根拠の数字・
確かめること）で返す。どのアカウント・サイトでも同じ意味になるよう、特定のページ名・イベント名は使わない。

所見（記号は Meta の MC と重ならない）:
- GA01 広告の着地ページのセッションが急に減った（GA4）
- GA02 広告の着地ページのキーイベントが 0 になった（GA4。計測の停止の疑い）
- SC01 検索の流入の多いページのクリック率が急に落ちた（Search Console。表示はあまり減っていない）
- SC02 検索の流入の多いページのクリックが表示とともに急に減った（Search Console）

比べ方: 直近の 7 日と、その前の 7 日（同じ曜日の並びになるので、曜日の揺れが打ち消し合う）。
データの遅れを見込んで、GA4 は見た日の 2 日前、Search Console は 3 日前までを使う（各口の NOTES の「遅れ」）。
しきい値は全部「公式の数字ではない目安」（道具の置き値）。誤報もありうるので、所見は「確かめること」から始める。
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Callable, Dict, List, Optional, Tuple

from . import monitor, stats

OPINION = monitor.OPINION
WINDOW_DAYS = 7
GA4_LAG_DAYS = 2   # GA4 は処理に 24〜48 時間（connectors/ga4.py の NOTES「遅れ」）
GSC_LAG_DAYS = 3   # Search Console は通常 2〜3 日たってから（connectors/gsc.py の NOTES「遅れ」）

# しきい値（全部、公式の数字ではない目安）
GA_MIN_SESSIONS = 70     # 前の 7 日に 1 日 10 セッション以上あるものだけを見る（少ないと揺れが大きい）
GA_DROP = 0.5            # 直近の 7 日が前の 7 日の半分以下なら「急に減った」
GA_MIN_KEY_EVENTS = monitor.MIN_EVENTS   # 前の 7 日のキーイベントが 10 件以上（道具のほかの点検と同じ線）
GA_EXPECTED_KEY_EVENTS = 3  # 前の率のままなら直近に 3 件以上あるはずなのに 0 件（3 の法則。偶然なら約 5%）
SC_MIN_CLICKS = 30       # 前の 7 日に 30 クリック以上のページだけ
SC_TOP_PAGES = 10        # 前の 7 日のクリックの多い順に 10 ページまで
SC_CTR_RATIO = 0.6       # クリック率が前の 0.6 倍未満
SC_IMPR_KEEP = 0.7       # 表示が前の 0.7 倍以上（表示はあまり減っていない）
SC_ALPHA = 0.01          # 2 つの率の検定の p 値（誤報を減らすため厳しめ。monitor.CTR_ALPHA と同じ）
SC_DROP = 0.5            # クリックが前の半分以下

# 広告の流入とみなす参照元/メディアのメディアの部分。GA4 の既定のチャネルグループの有料の条件（メディアが
# ^(.*cp.*|ppc|retargeting|paid.*)$）にならった。定義は公式ヘルプのものを借りたが、本物の応答では未確認。
PAID_MEDIUM = re.compile(r"^(.*cp.*|ppc|retargeting|paid.*)$", re.I)
PAID_FILTERS = ("cp", "paid", "ppc", "retargeting")  # ga4_landing_pages の source_contains に渡す語（あとで PAID_MEDIUM で絞る）

NAMES = {
    "GA01": "GA01 広告の着地ページのセッションが急に減った",
    "GA02": "GA02 広告の着地ページのキーイベントが 0 になった",
    "SC01": "SC01 検索の流入の多いページのクリック率が急に落ちた",
    "SC02": "SC02 検索の流入の多いページのクリックが急に減った",
}
THRESHOLDS = {
    "GA01": f"広告の流入（メディアが有料の形）のセッションが、前の 7 日に {GA_MIN_SESSIONS} 以上あり、直近の 7 日が {GA_DROP} 倍以下"
            "（0 なら重さ 大、ほかは 中）。目安〔推論〕。公式の数字ではない",
    "GA02": f"前の 7 日のキーイベントが {GA_MIN_KEY_EVENTS} 件以上、前の率のままなら直近に {GA_EXPECTED_KEY_EVENTS} 件以上あるはずなのに 0 件"
            "（重さ 大）。目安〔推論〕。公式の数字ではない",
    "SC01": f"前の 7 日のクリックが {SC_MIN_CLICKS} 以上の上位 {SC_TOP_PAGES} ページで、表示が前の {SC_IMPR_KEEP} 倍以上なのに、"
            f"クリック率が前の {SC_CTR_RATIO} 倍未満かつ p 値 {SC_ALPHA} 未満（重さ 小）。目安〔推論〕。公式の数字ではない",
    "SC02": f"同じページで、クリックが前の {SC_DROP} 倍以下かつ表示も前の {SC_IMPR_KEEP} 倍未満（重さ 小）。目安〔推論〕。公式の数字ではない",
}

GA4Read = Callable[[str, str, str], List[dict]]
GSCRead = Callable[[str, str, str], List[dict]]


def windows(end: str, lag_days: int) -> Tuple[Tuple[date, date], Tuple[date, date]]:
    """（直近の 7 日, その前の 7 日）。end は見た日、lag_days だけ手前で切る。"""
    e = date.fromisoformat(end) - timedelta(days=lag_days)
    recent = (e - timedelta(days=WINDOW_DAYS - 1), e)
    prev = (recent[0] - timedelta(days=WINDOW_DAYS), recent[0] - timedelta(days=1))
    return recent, prev


def _span(w: Tuple[date, date]) -> str:
    return f"{w[0].isoformat()}〜{w[1].isoformat()}"


def _medium(source_medium) -> str:
    return str(source_medium or "").rsplit("/", 1)[-1].strip()


def is_paid(source_medium) -> bool:
    return bool(PAID_MEDIUM.match(_medium(source_medium)))


# ---------------- 読む（既定は各口の道具。テストでは差し替える） ----------------

def read_ga4(property_id: str, start: str, end: str) -> List[dict]:
    """広告の流入らしい行（ランディングページ × 参照元/メディア）。上位 100 行 × 語の数まで。"""
    from .connectors import ga4

    seen: Dict[tuple, dict] = {}
    for word in PAID_FILTERS:
        out = ga4.landing_pages(property_id, start, end, top_n=100, by_source=True, source_contains=word)
        for r in out.get("行") if isinstance(out.get("行"), list) else []:
            seen.setdefault((r.get("ランディングページ"), r.get("参照元/メディア")), r)
    return list(seen.values())


def read_gsc(site: str, start: str, end: str) -> List[dict]:
    from .connectors import gsc

    out = gsc.search_analytics(site, start, end, dimensions=("page",), top_n=100)
    return out.get("行") if isinstance(out.get("行"), list) else []


# ---------------- GA4 ----------------

def _found(code: str, target: str, weight: str, summary: str, numbers: dict, steps: List[str]) -> dict:
    return {"点検": NAMES[code], "対象": target, "結果": "所見あり", "重さ": weight, "所見": summary,
            "根拠の数字": numbers, "確かめること": steps, "しきい値": THRESHOLDS[code], "誰の意見": OPINION}


def _sum_by_page(rows: List[dict]) -> Dict[str, dict]:
    out: Dict[str, dict] = {}
    for r in rows:
        if not is_paid(r.get("参照元/メディア")):
            continue
        g = out.setdefault(str(r.get("ランディングページ") or "(not set)"), {"セッション": 0, "キーイベント": 0.0})
        g["セッション"] += int(r.get("セッション") or 0)
        g["キーイベント"] += float(r.get("キーイベント") or 0)
    return out


def _ga_judge(target: str, cur: dict, prev: dict, spans: Tuple[str, str]) -> List[dict]:
    out: List[dict] = []
    ps, cs = prev["セッション"], cur["セッション"]
    pk, ck = prev["キーイベント"], cur["キーイベント"]
    nums = {"前の 7 日（" + spans[1] + "）のセッション": ps, "直近の 7 日（" + spans[0] + "）のセッション": cs,
            "前の 7 日のキーイベント": round(pk, 2), "直近の 7 日のキーイベント": round(ck, 2)}
    if ps < GA_MIN_SESSIONS:
        return [monitor._unknown(NAMES["GA01"], target, f"前の 7 日のセッションが {ps} で、見る線の {GA_MIN_SESSIONS} に届かない")]
    if cs <= GA_DROP * ps:
        out.append(_found("GA01", target, "大" if cs == 0 else "中",
                          f"広告の流入のセッションが {ps:,} → {cs:,}（{cs / ps:.0%}）に減った",
                          nums, ["同じ期間の広告のクリックも減ったかを見る（減っていれば配信側、減っていなければ着地ページかタグの側）",
                                 "着地ページを実際に開く（開かない・リダイレクトで参照元が落ちていないか）",
                                 "広告の最終ページ URL とトラッキングの設定（自動タグ設定・UTM）が変わっていないか、変更履歴を見る"]))
    else:
        out.append(monitor._ok(NAMES["GA01"], target))
    expected = (pk / ps * cs) if ps else 0
    if pk >= GA_MIN_KEY_EVENTS and ck == 0 and expected >= GA_EXPECTED_KEY_EVENTS:
        out.append(_found("GA02", target, "大",
                          f"前の 7 日はキーイベントが {pk:.0f} 件あり、前の率なら直近に約 {expected:.1f} 件あるはずが 0 件（計測の停止の疑い）",
                          {**nums, "前の率で見込む直近のキーイベント": round(expected, 1)},
                          ["GA4 のリアルタイムか DebugView で、キーイベントに指定したイベントが今も届くかを確かめる",
                           "タグ（サイトのタグ・タグマネージャの公開の版）と、キーイベントの指定が変わっていないかを確かめる",
                           "計測が直るまでは、成果の数字で判断する変更（入札・予算・素材の勝ち負け）を入れない（運用の型 07 の門 2）"]))
    elif pk >= GA_MIN_KEY_EVENTS:
        out.append(monitor._ok(NAMES["GA02"], target))
    return out


def ga4_signals(property_id: str, end: str, read: Optional[GA4Read] = None) -> dict:
    """GA4 の広告の着地ページで、GA01・GA02 を見る。全体で所見があれば、ページごとの同じ所見は出さない（重なるので）。"""
    read = read or read_ga4
    recent, prev = windows(end, GA4_LAG_DAYS)
    cur_rows = read(property_id, recent[0].isoformat(), recent[1].isoformat())
    prev_rows = read(property_id, prev[0].isoformat(), prev[1].isoformat())
    cur, old = _sum_by_page(cur_rows), _sum_by_page(prev_rows)
    zero = {"セッション": 0, "キーイベント": 0.0}
    spans = (_span(recent), _span(prev))
    total_c = {k: sum(g[k] for g in cur.values()) for k in zero}
    total_p = {k: sum(g[k] for g in old.values()) for k in zero}
    results = _ga_judge("広告の流入の合計（全部の着地ページ）", total_c, total_p, spans)
    fired = {monitor_code(r) for r in results if r["結果"] == "所見あり"}
    for page in sorted(old, key=lambda p: -old[p]["セッション"]):
        rs = _ga_judge(page, cur.get(page, zero), old[page], spans)
        results.extend(r for r in rs if not (r["結果"] == "所見あり" and monitor_code(r) in fired))
    out = _wrap(f"GA4 プロパティ {property_id}", recent, prev, "広告の流入の着地ページ 1 つごと（と合計）の 7 日の合計", results,
                ["GA01", "GA02"])
    out["注記"] = [
        "広告の流入は、参照元/メディアのメディアが有料の形（GA4 の既定のチャネルグループの有料の条件にならった正規表現）のセッション。"
        "メディアに独自の名前を付けている場合は入らない。",
        f"GA4 は処理に 24〜48 時間かかるので、見た日の {GA4_LAG_DAYS} 日前までを使った。遅れて届くデータは最大 7 日で、直近の数字は少し動く。",
        "読んだのは参照元/メディアの語ごとに上位 100 行まで。小さな着地ページは入らないことがある。",
        "キーイベントは GA4 で指定したイベントの数（どのイベントかは見ていない）。",
    ]
    return out


def monitor_code(r: dict) -> str:
    return str(r.get("点検") or "")[:4]


# ---------------- Search Console ----------------

def _sc_judge(page: str, cur: dict, prev: dict, spans: Tuple[str, str]) -> List[dict]:
    pc, pi = int(prev.get("クリック") or 0), int(prev.get("表示") or 0)
    cc, ci = int(cur.get("クリック") or 0), int(cur.get("表示") or 0)
    nums = {"前の 7 日（" + spans[1] + "）のクリック": pc, "前の 7 日の表示": pi,
            "直近の 7 日（" + spans[0] + "）のクリック": cc, "直近の 7 日の表示": ci,
            "前のクリック率（%）": round(pc / pi * 100, 2) if pi else None,
            "直近のクリック率（%）": round(cc / ci * 100, 2) if ci else None}
    out: List[dict] = []
    if pi <= 0:
        return out
    if ci >= SC_IMPR_KEEP * pi and ci > 0:
        t = stats.two_proportion_test(pc, pi, cc, ci)
        if cc / ci < SC_CTR_RATIO * (pc / pi) and t["p"] < SC_ALPHA:
            out.append(_found("SC01", page, "小",
                              f"表示は {pi:,} → {ci:,} とあまり減っていないのに、クリック率が {pc / pi:.2%} → {cc / ci:.2%} に落ちた（p 値 {t['p']:.4f}）",
                              {**nums, "p 値": round(t["p"], 6), "方法": t["方法"]},
                              ["検索結果での見え方（タイトル・説明文）が変わっていないか、実際に検索して見る",
                               "同じ語で、広告や検索結果の上の枠が増えていないかを見る（自然検索のクリックが押し下げられる）",
                               "クエリごと（search_analytics の dimensions=['page','query']）に、どの語で落ちたかを見る"]))
        else:
            out.append(monitor._ok(NAMES["SC01"], page))
    if cc <= SC_DROP * pc and ci < SC_IMPR_KEEP * pi:
        out.append(_found("SC02", page, "小",
                          f"クリックが {pc:,} → {cc:,}、表示も {pi:,} → {ci:,} に減った（順位か、検索される量が下がった）",
                          nums, ["掲載順位が下がったかを見る（同じ道具で 掲載順位 の列）",
                                 "ページがインデックスから外れていないか、Search Console の URL 検査で見る",
                                 "季節や話題で検索される量そのものが減っていないかを見る（広告のキーワードの表示回数も比べる）"]))
    elif cc > SC_DROP * pc:
        out.append(monitor._ok(NAMES["SC02"], page))
    return out


def gsc_signals(site: str, end: str, read: Optional[GSCRead] = None) -> dict:
    """Search Console の、前の 7 日のクリックの多いページで、SC01・SC02 を見る。"""
    read = read or read_gsc
    recent, prev = windows(end, GSC_LAG_DAYS)
    cur = {str(r.get("ページ")): r for r in read(site, recent[0].isoformat(), recent[1].isoformat())}
    old = {str(r.get("ページ")): r for r in read(site, prev[0].isoformat(), prev[1].isoformat())}
    spans = (_span(recent), _span(prev))
    tops = [p for p in sorted(old, key=lambda p: -int(old[p].get("クリック") or 0))
            if int(old[p].get("クリック") or 0) >= SC_MIN_CLICKS][:SC_TOP_PAGES]
    results: List[dict] = []
    for page in tops:
        results.extend(_sc_judge(page, cur.get(page, {}), old[page], spans))
    if not tops:
        results.append(monitor._unknown(NAMES["SC01"], "サイト全体", f"前の 7 日にクリックが {SC_MIN_CLICKS} 以上のページが無い"))
    out = _wrap(f"Search Console {site}", recent, prev, "ページ 1 つごとの 7 日の合計（自然検索）", results, ["SC01", "SC02"])
    out["注記"] = [
        f"Search Console は通常 2〜3 日遅れるので、見た日の {GSC_LAG_DAYS} 日前までの確定のデータを使った。日付は太平洋時間。",
        "自然検索（広告ではない）のクリック。広告の着地ページと同じページなら、広告の判断の参考にする（広告の成果ではない）。",
        "読んだのは上位 100 ページまで。ごく少ない人のクエリは匿名化で行に出ない。",
    ]
    return out


def _wrap(label: str, recent, prev, unit: str, results: List[dict], codes: List[str]) -> dict:
    return {"対象アカウント": label, "期間": f"直近 {_span(recent)} と、その前 {_span(prev)} を比べた",
            "単位": unit, **monitor.summarize(results), "しきい値": {c: THRESHOLDS[c] for c in codes},
            "誰の意見": OPINION}
