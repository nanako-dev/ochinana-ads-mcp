"""レポートの型を増やす: 月次（report_monthly）と、社外に出す用（report_external）の材料と骨組み。

流れは週次（tools.report_weekly_self）と同じ:
    数字の束（tools.report_numbers か tools.report_numbers_csv）→ 骨組み（表と機械で書ける行は埋め、文の所は【書く: …】）
    → 文章は束の数字だけで書く → report_number_check で突き合わせ（「直すもの」0 件）→ report_to_html・report_sheet_plan

この部品が足すもの（どれも束のファイルに書き戻すので、突き合わせ・HTML・シートが同じ数字を見る）:
- 月次: 前年同月との比べ（合計の表）、月の中の週ごとの表、要約の表（前の月・前年同月と並べる）
- 社外用: 要約の表、期間ごとの表（週の報告は日ごと、月の報告は週ごと）、付録（出どころ・期間・注記・照合番号）
- どちらも束に「型」（名前・社外か・期間の呼び名）を入れる。HTML とシートは、これを見て見出しを変える

API を呼ぶ所は tools の既存の関数（report_numbers・report_numbers_csv・get_change_history・run_checks・fetch.daily）を
使い、引数で差し替えられる（テストは模擬の行）。AI は呼ばない。
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, timedelta
from typing import Callable, List, Optional, Tuple

from . import convert, csvin, decisions, fetch, gaql, monitor, numcheck, report, templates, tools
from .config import out_dir

CARD_METRICS = ["費用", "コンバージョン", "コンバージョン単価", "クリック数", "コンバージョン率"]
EVAL_DAYS = tools.EVAL_DAYS


# ---------------- 期間 ----------------

def month_bounds(y: int, m: int) -> Tuple[date, date]:
    s = date(y, m, 1)
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    return s, nxt - timedelta(days=1)


def month_range(month: str, today: date) -> Tuple[date, date]:
    """month は YYYY-MM。省くと先月。終わった月だけ（今月は途中なので断る）。"""
    if month:
        m = re.fullmatch(r"(\d{4})-(\d{1,2})", str(month).strip())
        if not m or not 1 <= int(m.group(2)) <= 12:
            raise ValueError(f"month は YYYY-MM で指定する（例: 2026-10。受け取った値: {month!r}）")
        s, e = month_bounds(int(m.group(1)), int(m.group(2)))
    else:
        first = today.replace(day=1)
        s, e = month_bounds((first - timedelta(days=1)).year, (first - timedelta(days=1)).month)
    if e >= today:
        raise ValueError(f"{s:%Y-%m} はまだ終わっていない（月末 {e} の翌日から作れる）。終わった月を指定する")
    return s, e


def prev_month(s: date) -> Tuple[date, date]:
    p = s - timedelta(days=1)
    return month_bounds(p.year, p.month)


def yoy_month(s: date) -> Tuple[date, date]:
    return month_bounds(s.year - 1, s.month)


def is_month(s: date, e: date) -> bool:
    return s.day == 1 and month_bounds(s.year, s.month)[1] == e


def last_week(today: date) -> Tuple[date, date]:
    """終わった直近の月曜〜日曜。"""
    e = today - timedelta(days=today.weekday() + 1)
    return e - timedelta(days=6), e


def week_spans(s: date, e: date) -> List[Tuple[date, date]]:
    """月曜始まりの週で区切る（期間の境で切る。最初と最後の週は 7 日に満たないことがある）。"""
    out, lo = [], s
    while lo <= e:
        hi = min(e, lo + timedelta(days=6 - lo.weekday()))
        out.append((lo, hi))
        lo = hi + timedelta(days=1)
    return out


# ---------------- 表と数字 ----------------

def _ignore_value(b: dict) -> bool:
    return "ROAS" not in {r["指標"] for r in b.get("合計", [])}


def period_rows(rows: List[dict], spans: List[Tuple[date, date]], ignore_value: bool, confirmed_until: date) -> List[dict]:
    out = []
    for lo, hi in spans:
        sub = [r for r in rows if lo.isoformat() <= r["date"] <= hi.isoformat()]
        dv = report.derive(report.sums(sub))
        row = {"期間": f"{lo}〜{hi}", "日数": report.period_days(lo, hi)}
        row.update({m: report.rnd(m, dv[m]) for m in report.table_metrics(ignore_value)})
        row["成果"] = "暫定" if hi > confirmed_until else "確定"
        out.append(row)
    return out


def _md(d: str) -> str:
    return d[5:].replace("-", "/")


def md_periods(rows: List[dict], metrics: List[str]) -> str:
    lines = ["| 期間 | 日数 | " + " | ".join(metrics) + " | 成果 |", "|---|--:|" + "--:|" * len(metrics) + "---|"]
    for r in rows:
        lo, hi = r["期間"].split("〜")
        cells = " | ".join(report._m(m, r.get(m)) for m in metrics)
        lines.append(f"| {_md(lo)}〜{_md(hi)} | {r['日数']} 日 | {cells} | {r['成果']} |")
    return "\n".join(lines)


def period_numbers(rows: List[dict], label: str) -> List[dict]:
    out = []
    for r in rows:
        out.append({"項目": f"{label} {r['期間']}の日数", "値": r["日数"], "単位": "日"})
        for m in report.CORE_METRICS + report.VALUE_METRICS:
            if r.get(m) is not None:
                out.append({"項目": f"{label} {r['期間']}の{m}", "値": r[m], "単位": report.UNIT[m]})
    return out


def _chg_cell(r: dict, rate_key: str = "増減率（%）", diff_key: str = "差") -> str:
    if r["単位"] == "%":
        return report._cell(r.get(diff_key), "pt", 2, True)
    if r.get(rate_key) is not None:
        return report._cell(r[rate_key], "%", 1, True)
    return "—"


def card_metrics(ignore_value: bool) -> List[str]:
    return CARD_METRICS + ([] if ignore_value else ["ROAS"])


def md_summary(b: dict, labels: Tuple[str, str], yoy: Optional[dict] = None, yoy_label: str = "") -> str:
    """要約の数字のカード（表の形）。前の期と並べ、月次は前年同月も並べる。"""
    rows = {r["指標"]: r for r in b["合計"]}
    yrows = {r["指標"]: r for r in (yoy or {}).get("合計", [])}
    head = f"| 指標 | {labels[0]} | {labels[1]} | 増減 |" + (f" {yoy_label} | 前年同月比 |" if yoy else "")
    lines = [head, "|---|--:|--:|--:|" + ("--:|--:|" if yoy else "")]
    for m in card_metrics(_ignore_value(b)):
        r = rows.get(m)
        if not r:
            continue
        line = f"| {m} | {report._m(m, r['今'])} | {report._m(m, r['前'])} | {_chg_cell(r)} |"
        if yoy:
            y = yrows.get(m)
            line += f" {report._m(m, y['前']) if y else '—'} | {_chg_cell(y) if y else '—'} |"
        lines.append(line)
    return "\n".join(lines)


def yoy_numbers(rows: List[dict]) -> List[dict]:
    out = []
    for r in rows:
        out.append({"項目": f"前年同月の合計の{r['指標']}", "値": r["前"], "単位": r["単位"]})
        out.append({"項目": f"前年同月との{r['指標']}の差", "値": r["差"], "単位": r["差の単位"]})
        out.append({"項目": f"前年同月との{r['指標']}の増減率", "値": r["増減率（%）"], "単位": "%"})
    return [x for x in out if isinstance(x["値"], (int, float)) and not isinstance(x["値"], bool)]


def _target_lines(b: dict, plain: bool = False) -> List[str]:
    out = []
    for r in b.get("目標・計画との差", []):
        u = "%" if r["単位"] == "%" else f" {r['単位']}"
        if "判定" in r:
            act = "—" if r["実績"] is None else format(r["実績"], ",")
            if plain:
                out.append(f"- {r['項目']} {r['目標']:,}{u}に対して、実績は {act}{u}でした（{r['判定']}）。")
            else:
                out.append(f"- {r['項目']}: 目標 {r['目標']:,}{u} に対して 実績 {act}{u}（{r['判定']}）")
        else:
            if plain:
                out.append(f"- {r['項目']} {r['計画（期間の全体）']:,}{u}に対して、実績は {r['経過分の実績']:,}{u}でした"
                           f"（計画に対する消化 {r['計画に対する消化（%）']}%）。")
            else:
                out.append(f"- {r['項目']}: 計画 {r['計画（期間の全体）']:,}{u}（{r['計画の期間']}）、実績 {r['経過分の実績']:,}{u}、"
                           f"計画に対する消化 {r['計画に対する消化（%）']}%")
    return out


def _lag_line(b: dict, plain: bool) -> Optional[str]:
    lag = b["成果の遅れ"]
    if not lag["未確定の日数"]:
        return None
    last = b["条件"]["成果を確定とみなした最後の日"]
    end = b["条件"]["今の期間"].split("〜")[1]
    lo = (date.fromisoformat(last) + timedelta(days=1)).isoformat()
    if plain:
        return (f"- 暫定: 直近の {lag['未確定の日数']} 日（{_md(lo)}〜{_md(end)}）のコンバージョンは、あとから増えることがあります"
                "（数字は暫定です）")
    return f"- 暫定: {lo}〜{end} の {lag['未確定の日数']} 日は成果が後から足される途中。コンバージョンの数字は暫定"


# ---------------- 束に書き足す ----------------

def rekey(bundle: dict, kind: str) -> str:
    """型ごとに束ID を分ける。同じ期間・同じ比べ方だと report_numbers の束ID は同じになり、月次と社外用（や
    report_numbers だけの束）が同じファイルを上書きし合うので、元の束ID と型の名前から新しい束ID を作って別のファイルに置く。"""
    old = bundle["束ID"]
    new = f"{old[:10]}{hashlib.sha1(f'{old}|{kind}'.encode()).hexdigest()[:8]}"
    data = numcheck.load_file(old)
    bundle["束ID"] = new
    bundle["保存先"] = str(numcheck.bundle_path(new))
    data["束"] = bundle
    numcheck.bundle_path(new).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return new


def attach(bundle_id: str, bundle: dict, numbers: List[dict], extra: Optional[dict] = None) -> int:
    """束のファイルの「束」を差し替え、数字を足す（numcheck.add_numbers と同じ置き場）。足した数を返す。"""
    p = numcheck.bundle_path(bundle_id)
    data = json.loads(p.read_text(encoding="utf-8"))
    data["束"] = bundle
    data["数字"].extend(numbers)
    data.update(extra or {})
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(numbers)


def _cur_rows(bundle_id: str, s: date, e: date) -> List[dict]:
    rows = numcheck.load_file(bundle_id).get("元の行") or []
    return [r for r in rows if s.isoformat() <= r["date"] <= e.isoformat()]


# ---------------- 入口（Google 広告の API か CSV） ----------------

def _google_rows(cid: str, lo: str, hi: str, run) -> List[dict]:
    return tools._api_rows(fetch.daily(cid, "campaign", lo, hi, run), "campaign")


def _one_source(customer_id: str, csv_path: str):
    if bool(str(customer_id or "").strip()) == bool(str(csv_path or "").strip()):
        raise ValueError("customer_id（Google 広告の API）か csv_path（媒体の管理画面の CSV）のどちらか 1 つを渡す")


def _decisions_in(cid: str, lo: date, hi: date, today: date) -> List[dict]:
    out = []
    for r in sorted((x for x in decisions.read_all() if x.get("アカウント") == cid and x.get("日時")), key=lambda x: x["日時"]):
        d = date.fromisoformat(r["日時"][:10])
        if not lo <= d <= hi:
            continue
        ready = d + timedelta(days=EVAL_DAYS)
        out.append({"日": d.isoformat(), "判断": r.get("判断", ""), "誰の判断": r.get("誰の判断", ""), "対象": r.get("対象", ""),
                    "記録の id": r.get("id", ""),
                    "評価の時期": "来ている" if ready <= today else f"まだ早い（{ready.isoformat()} 以降）"})
    return out


def _md_escape(s) -> str:
    return str(s).replace("|", "／").replace("\n", " ")


# ================= 月次 =================

def report_monthly(customer_id: str = "", month: str = "", csv_path: str = "", media: str = "", columns=None,
                   target_cpa_yen=None, target_roas=None, plan_cost_yen=None, plan_conversions=None,
                   include_checks: bool = True, lag_days: int = report.LAG_DAYS,
                   run=None, today: Optional[date] = None, numbers: Optional[Callable] = None,
                   numbers_csv: Optional[Callable] = None, fetch_rows: Optional[Callable] = None) -> dict:
    """月次の運用レポートの材料と骨組み。終わった月（既定は先月）を、前の月と前年同月と比べる。読むだけ。"""
    _one_source(customer_id, csv_path)
    t = templates.MONTHLY
    missing: List[str] = []
    notes: List[str] = []
    extra: List[dict] = []
    chg = chk = None
    dec: List[dict] = []
    cand: List[dict] = []
    if customer_id:
        run = run or tools._search
        cid = gaql.normalize_customer_id(customer_id)
        acct = tools._account(cid, run)
        convert.require_jpy(acct["通貨"])
        today = today or tools._today(acct)
        s, e = month_range(month, today)
        ps, pe = prev_month(s)
        ys, ye = yoy_month(s)
        b = (numbers or tools.report_numbers)(cid, s.isoformat(), e.isoformat(), compare_start=ps.isoformat(),
                                              compare_end=pe.isoformat(), target_cpa_yen=target_cpa_yen,
                                              target_roas=target_roas, plan_cost_yen=plan_cost_yen,
                                              plan_conversions=plan_conversions, lag_days=lag_days, run=run, today=today)
        yoy_rows = (fetch_rows or _google_rows)(cid, ys.isoformat(), ye.isoformat(), run)
        tz = f"{acct['タイムゾーン']} の日付"
        # 変更の履歴は API で過去 30 日まで。月の初めが外れるときは、読める所だけ読んで断る
        earliest = today - timedelta(days=gaql.CHANGE_EVENT_DAYS - 1)
        lo = max(s, earliest)
        if lo > e:
            missing.append(f"変更の履歴: API で読めるのは {earliest} 以降だけ。この月は管理画面の［変更履歴］で見る")
        else:
            try:
                chg = tools.get_change_history(cid, lo.isoformat(), e.isoformat(), top_n=20, run=run, today=today)
                extra += numcheck.flatten({"件数": chg["件数"]}, "変更")
                if lo > s:
                    notes.append(f"変更の履歴は {lo}〜{e} だけ（API は過去 30 日まで）。それより前は管理画面の［変更履歴］で見る")
            except ValueError as ex:
                missing.append(f"変更の履歴（get_change_history）: {ex}")
        if include_checks:
            try:
                chk = tools.run_checks(cid, s.isoformat(), e.isoformat(), include_lp=False, run=run)
                extra += numcheck.flatten({"まとめ": chk["まとめ"], "所見": [f.get("根拠") for f in chk["所見"]]}, "点検")
            except ValueError as ex:
                missing.append(f"点検（run_checks）: {ex}")
        dec = _decisions_in(cid, s, e, today)
        extra += numcheck.flatten(dec, "判断")
        frozen = tools._frozen_now(today)
        cand = tools._action_candidates(chk, None, dec, frozen)
        stem = cid
    else:
        today = today or date.today()
        s, e = month_range(month, today)
        ps, pe = prev_month(s)
        ys, ye = yoy_month(s)
        b = (numbers_csv or tools.report_numbers_csv)(csv_path, s.isoformat(), e.isoformat(), compare_start=ps.isoformat(),
                                                      compare_end=pe.isoformat(), media=media, columns=columns,
                                                      target_cpa_yen=target_cpa_yen, target_roas=target_roas,
                                                      lag_days=lag_days, today=today)
        got = csvin.read(csv_path, media, columns)
        yoy_rows = [r for r in got["行"] if ys.isoformat() <= r["date"] <= ye.isoformat()]
        tz = "CSV の日付のまま（媒体の管理画面のタイムゾーン）"
        if plan_cost_yen or plan_conversions:
            missing.append("計画との差: CSV の束では出せない（target_cpa_yen・target_roas は使える）")
        missing.append("変更の履歴・点検・判断の記録: CSV では読めない（API の束だけ）")
        stem = "csv"
    bid = rekey(b, t["名前"])
    ign = _ignore_value(b)
    metrics = report.table_metrics(ign)
    cur = _cur_rows(bid, s, e)
    yoy = report.metric_rows(report.derive(report.sums(cur)), report.derive(report.sums(yoy_rows)), ign)
    conf = date.fromisoformat(b["条件"]["成果を確定とみなした最後の日"])
    weeks = period_rows(cur, week_spans(s, e), ign, conf)
    names = ("対象の月", "前の月", "前の月")
    b["型"] = {"名前": t["名前"], "社外": False, "期間の呼び名": list(names)}
    b["条件"]["比べ方"] = "前の月（暦の 1 か月）"
    b["期間"] = b.get("期間", "").replace("日付で指定", "前の月")
    b["前年同月との比べ"] = {"期間": f"{ys}〜{ye}", "日数": report.period_days(ys, ye), "行の数": len(yoy_rows), "合計": yoy}
    b["週別"] = weeks
    lab_cur, lab_prev, lab_yoy = f"対象の月（{s:%Y-%m}）", f"前の月（{ps:%Y-%m}）", f"前年同月（{ys:%Y-%m}）"
    b["表"]["要約"] = md_summary(b, (lab_cur, lab_prev), b["前年同月との比べ"], lab_yoy)
    b["表"]["前年同月"] = report.md_totals(yoy, f"今（{s:%Y-%m}）", lab_yoy)
    b["表"]["週別"] = md_periods(weeks, metrics)
    if not yoy_rows:
        notes.append(f"前年同月（{ys}〜{ye}）の行が無い。前年同月との差と増減率は比べられない（配信が無かったか、読める範囲の外）")
    extra += yoy_numbers(yoy) + period_numbers(weeks, "週別")
    extra.append({"項目": "前年同月の日数", "値": report.period_days(ys, ye), "単位": "日"})
    extra.append({"項目": "評価の目安: 成果の件数（36 の 5-6 の目安）", "値": monitor.MIN_EVENTS, "単位": "件"})
    extra.append({"項目": "評価の目安: 判断から評価までの日数（学習の期間 約 2 週間）", "値": EVAL_DAYS, "単位": "日"})
    added = attach(bid, b, extra, {"前年同月の行": yoy_rows})

    # ---------- 骨組み ----------
    L = [f"# {t['名前']} {s:%Y-%m}（{s}〜{e}）", "", f"- 対象: {b['対象アカウント']}",
         f"- 比べる相手: 前の月 {ps}〜{pe}（{report.period_days(ps, pe)} 日）・前年同月 {ys}〜{ye}（{report.period_days(ys, ye)} 日）。{tz}",
         f"- 束ID: {bid}（数字はこの束から。書き終えたら report_number_check）"]
    lag = _lag_line(b, plain=False)
    if lag:
        L.append(lag)
    L += ["", "## 1. 要約", b["表"]["要約"], ""]
    L += _target_lines(b)
    if not yoy_rows:
        L.append("- 前年同月は実績なし（比べられない）")
    L += ["", "## 2. 結論", "【書く: 三行まで。事実だけ。前の月と前年同月の両方の向きを書く。材料は「要約」「目標・計画との差」】", ""]
    L += ["## 3. 次にやること"]
    if cand:
        L += ["候補（打ち手の段の順。入札・予算は最後）:", "", "| 順 | 段 | 案 | 出どころ | 承認 |", "|--:|---|---|---|---|"]
        for c in cand[:12]:
            L.append(f"| {c['順']} | {c['段']} | {_md_escape(c['案'])[:120]} | {_md_escape(c['出どころ'])} | {c['承認']} |")
        L.append("")
    L += ["【書く: 三〜五個。「1. **何をする**」の下に「- なぜ: 根拠の数字」「- 段: …／誰の案: …／承認: …」「- いつ・何で評価: 日と件数」。"
          "入札・予算は最後に「それでも不足なら」。決めたら log_decision】", ""]
    L += ["## 4. 数字の合計（前の月・前年同月と比べて）", "前の月と:", "", b["表"]["合計"], "", "前年同月と:", "", b["表"]["前年同月"], "",
          "要因の分解（前の月と比べて）:", "", b["表"]["要因の分解"], "", "【書く: いちばん大きい要因を一〜二行（寄与の割合を使う）】", ""]
    L += ["## 5. 週ごと", b["表"]["週別"], "", "【書く: 週ごとの動きを一〜二行。最初と最後の週は 7 日に満たないことに気をつける】", ""]
    L += ["## 6. キャンペーン別", b["表"].get("内訳", "（実績のある対象なし）"), "",
          "【書く: 寄与の大きい対象と、新しく出た・止まった対象】", ""]
    L += ["## 7. 月の中の変更と判断"]
    if customer_id:
        if chg is None:
            L.append("- 変更の履歴: 読めなかった（「確かめていないこと」を見る）")
        elif not chg["件数"]["変更"]:
            L.append("- 変更なし（API の変更の履歴。Google 広告エディタの変更は出ない）")
        else:
            routes = "、".join(f"{k} {v} 件" for k, v in chg["件数"]["経路別"].items())
            L.append(f"- 変更 {chg['件数']['変更']} 件（{routes}）")
        for d in dec:
            L.append(f"- {d['日']} {_md_escape(d['判断'][:80])}（{d['誰の判断']}）。評価の時期: {d['評価の時期']}")
        if not dec:
            L.append("- 判断の記録なし（決めたことは log_decision で残す）")
    else:
        L.append("- CSV の束なので、変更の履歴と判断の記録は見ていない")
    L += ["", "## 8. 推測（仮説）", "【書く: 二〜四個。それぞれ「推測」の印と「何を見れば確かめられるか」】", ""]
    L += ["## 9. 確かめていないこと・暫定", f"- 成果の遅れ: {b['成果の遅れ']['注意']}"]
    L += [f"- {n}" for n in notes]
    L += [f"- 読めなかった材料: {m}" for m in missing]
    L += ["", "## 10. 付録: 日別", b["表"].get("日別", "（日別なし）"), ""]
    md = "\n".join(L) + "\n"
    path = out_dir() / f"monthly_{stem}_{s:%Y-%m}.md"
    path.write_text(md, encoding="utf-8")
    return {
        "対象アカウント": b["対象アカウント"],
        "期間": f"対象の月: {s}〜{e}／前の月: {ps}〜{pe}／前年同月: {ys}〜{ye}（{tz}）",
        "単位": "金額は円、率は %、率の差は pt",
        "型": {k: t[k] for k in ("名前", "読み手", "目的", "期間", "長さ", "言葉", "節", "ネクストアクションの決まり", "共通の決まり")},
        "束ID": bid,
        "骨組み": md,
        "骨組みの保存先": str(path),
        "次にやることの候補": cand,
        "材料の数": {"点検の所見": len((chk or {}).get("所見", [])), "月の中の変更": (chg or {}).get("件数", {}).get("変更"),
                  "月の中の判断の記録": len(dec), "前年同月の行": len(yoy_rows), "束に足した数字": added},
        "読めなかった材料": missing,
        "注意": notes + [n for n in b.get("注意", []) if not n.startswith(("比べる相手は", "前後の差は"))],
        "書き方": ["骨組みの【書く: …】を埋め、ほかの行と表はそのまま使う。【書く】の指示の行は消す。",
                 "書き終えたら report_number_check(text, 束ID) を通す。「直すもの」が 0 件になってから出す。",
                 "HTML は report_to_html（1 枚目に数字のカードと日別のグラフが入る）、シートは report_sheet_plan(束ID)。"],
    }


# ================= 社外に出す用 =================

TOOL_WORDS = [
    (r"(?<![約花])束", "束（道具の言葉）"),
    (r"R\d{8}-[0-9a-f]{8}", "束ID"),
    (r"GAQL|SELECT\s|segments\.|metrics\.", "GAQL"),
    (r"(?<![A-Za-z0-9])C\d{2}(?!\d)", "点検の番号"),
    (r"(?<![A-Za-z0-9_])[a-z]+_[a-z0-9_]+", "道具・引数の名前"),
    (r"AI\s?の(?:提案|案)|未承認", "「AI の提案」"),
    (r"【(?:事実|推測|提案)[^】]*】", "札（【事実】など）"),
    (r"(?<![A-Za-z])API(?![A-Za-z])", "API"),
    (r"ads-mcp|ochinana_ads", "道具の名前"),
]


def tool_words(md: str) -> List[dict]:
    """本文（「付録」の見出しより前）にある道具の言葉。【書く: …】の指示の行は見ない。"""
    body = re.split(r"(?m)^##\s+\d+\.\s*付録", md, maxsplit=1)[0]
    body = re.sub(r"【書く:[^】]*】", "", body)
    out = []
    for pat, why in TOOL_WORDS:
        for m in re.finditer(pat, body):
            ln = body.count("\n", 0, m.start()) + 1
            out.append({"言葉": m.group(0), "種類": why, "行": ln,
                        "文脈": body[max(0, m.start() - 12):m.end() + 12].replace("\n", " ")})
    return out


def _external_period(start: str, end: str, period: str, today: date) -> Tuple[date, date, str]:
    if start or end:
        if not (start and end):
            raise ValueError("start と end は両方渡す（どちらも省くと period で決める）")
        gaql.validate_period(start, end)
        s, e = date.fromisoformat(start), date.fromisoformat(end)
        kind = "month" if is_month(s, e) else "week" if report.period_days(s, e) == 7 else "other"
    else:
        p = str(period or "week").strip()
        if p in ("week", "週"):
            s, e = last_week(today)
            kind = "week"
        elif p in ("month", "月"):
            s, e = month_range("", today)
            kind = "month"
        else:
            raise ValueError("period は week（先週の月曜〜日曜）か month（先月）。日付で決めるときは start と end を渡す")
    if e >= today:
        raise ValueError(f"終了日は昨日（{(today - timedelta(days=1)).isoformat()}）まで。今日の分はまだ途中")
    return s, e, kind


def _external_compare(s: date, e: date, kind: str, compare: str) -> Tuple[date, date, str]:
    c = str(compare or "previous").strip()
    if c in ("previous", "前の期間", "直前", ""):
        if kind == "month":
            ps, pe = prev_month(s)
            return ps, pe, "前の月"
        ps, pe, _ = report.compare_period(s, e, "previous")
        return ps, pe, "前の週" if kind == "week" else "前の期間（同じ日数）"
    if c in ("yoy", "前年", "前年同期"):
        if kind == "month":
            ys, ye = yoy_month(s)
            return ys, ye, "前年同月"
        ys, ye, _ = report.compare_period(s, e, "yoy")
        return ys, ye, "前年同期"
    raise ValueError("compare は previous（前の期間）か yoy（前年同期）")


def report_external(customer_id: str = "", start: str = "", end: str = "", period: str = "week", compare: str = "previous",
                    csv_path: str = "", media: str = "", columns=None, display_name: str = "",
                    target_cpa_yen=None, target_roas=None, plan_cost_yen=None, plan_conversions=None,
                    lag_days: int = report.LAG_DAYS, run=None, today: Optional[date] = None,
                    numbers: Optional[Callable] = None, numbers_csv: Optional[Callable] = None) -> dict:
    """社外（取引先・上司）に出す用のレポートの材料と骨組み。道具の言葉は付録へ。読むだけ。"""
    _one_source(customer_id, csv_path)
    t = templates.EXTERNAL
    missing: List[str] = []
    approved: List[dict] = []
    if customer_id:
        run = run or tools._search
        cid = gaql.normalize_customer_id(customer_id)
        acct = tools._account(cid, run)
        convert.require_jpy(acct["通貨"])
        today = today or tools._today(acct)
        s, e, kind = _external_period(start, end, period, today)
        cs, ce, clabel = _external_compare(s, e, kind, compare)
        b = (numbers or tools.report_numbers)(cid, s.isoformat(), e.isoformat(), compare_start=cs.isoformat(),
                                              compare_end=ce.isoformat(), target_cpa_yen=target_cpa_yen,
                                              target_roas=target_roas, plan_cost_yen=plan_cost_yen,
                                              plan_conversions=plan_conversions, lag_days=lag_days, run=run, today=today)
        tz = f"{acct['タイムゾーン']} の日付"
        source = "Google 広告の管理データを、読み取り専用の接続（Google 広告 API）で取得しました。アカウントの設定は変えていません。"
        name = display_name or acct["名前"]
        approved = [d for d in _decisions_in(cid, s, today, today) if d["誰の判断"] == "運用者の承認"]
        stem = cid
    else:
        today = today or date.today()
        s, e, kind = _external_period(start, end, period, today)
        cs, ce, clabel = _external_compare(s, e, kind, compare)
        b = (numbers_csv or tools.report_numbers_csv)(csv_path, s.isoformat(), e.isoformat(), compare_start=cs.isoformat(),
                                                      compare_end=ce.isoformat(), media=media, columns=columns,
                                                      target_cpa_yen=target_cpa_yen, target_roas=target_roas,
                                                      lag_days=lag_days, today=today)
        how = b.get("CSV の読み方", {})
        tz = "媒体の管理画面の日付のまま"
        source = f"媒体の管理画面から書き出した CSV（{how.get('ファイル', 'CSV')}）を、手元で読み取りました。"
        name = display_name or "（display_name で表示名を渡す）"
        if plan_cost_yen or plan_conversions:
            missing.append("計画との差: CSV の束では出せない（target_cpa_yen・target_roas は使える）")
        missing.append("判断の記録: CSV では読めない。次にやることは、運用者が決めたことを書く")
        stem = "csv"
    bid = rekey(b, t["名前"])
    ign = _ignore_value(b)
    metrics = report.table_metrics(ign)
    names = {"week": ("今週", "前週", "前の週"), "month": ("対象の月", "前の月", "前の月")}.get(kind, ("今の期間", "前の期間", "前の期間"))
    if clabel.startswith("前年"):
        names = (names[0], clabel, clabel)
    b["型"] = {"名前": t["名前"], "社外": True, "期間の呼び名": list(names), "期間の種類": kind}
    b["条件"]["比べ方"] = clabel
    b["期間"] = b.get("期間", "").replace("日付で指定", clabel)
    extra: List[dict] = []
    conf = date.fromisoformat(b["条件"]["成果を確定とみなした最後の日"])
    lab_cur = f"{names[0]}（{_md(s.isoformat())}〜{_md(e.isoformat())}）"
    lab_prev = f"{clabel}（{_md(cs.isoformat())}〜{_md(ce.isoformat())}）"
    b["表"]["要約"] = md_summary(b, (lab_cur, lab_prev))
    if kind == "month":
        weeks = period_rows(_cur_rows(bid, s, e), week_spans(s, e), ign, conf)
        b["週別"] = weeks
        b["表"]["週別"] = md_periods(weeks, metrics)
        extra += period_numbers(weeks, "週別")
        per_title, per_table = "週ごと", b["表"]["週別"]
    else:
        per_title, per_table = "日ごと", b["表"].get("日別", "（日別なし）")
    added = attach(bid, b, extra)

    # ---------- 骨組み ----------
    n, cn = report.period_days(s, e), report.period_days(cs, ce)
    L = [f"# {t['名前']} {s}〜{e}", "", f"- 対象: {name}", f"- 期間: {s}〜{e}（{n} 日）",
         f"- 比べる相手: {clabel} {cs}〜{ce}（{cn} 日）"]
    lag = _lag_line(b, plain=True)
    if lag:
        L.append(lag)
    L += ["", "## 1. 要約", b["表"]["要約"], ""]
    L += _target_lines(b, plain=True)
    L += ["", "## 2. 結論",
          "【書く: 二〜三行。です・ます。事実だけ（見立ては 7 へ）。数字は要約の表から。道具の言葉（束・点検の番号・AI の提案など）を書かない】", ""]
    L += ["## 3. 次にやること",
          "【書く: 二〜四個。運用者が決めたことだけ（承認していない案は出さない）。「1. **何をするか**」の下に「- なぜ: 根拠の数字」"
          "「- いつ・何で評価: 確かめる日と指標」。材料は結果の「材料」の「運用者が決めたこと」】", ""]
    L += ["## 4. 数字の合計", b["表"]["合計"], ""]
    L += [f"## 5. {per_title}", per_table, "", "【書く: 期間の中の動きを一行】", ""]
    L += ["## 6. キャンペーン別", b["表"].get("内訳", "（実績のあるキャンペーンはありません）"), "",
          "【書く: 費用の大きいキャンペーンと、動きの大きいキャンペーンを一〜二行】", ""]
    L += ["## 7. 動きの読み方", b["表"]["要因の分解"], "",
          "【書く: いちばん大きい要因を一〜三行。見立ては「〜と考えています」と書き、何で確かめるかを添える。前後の差を原因と書かない】", ""]
    L += ["## 8. 付録: 数字の出どころ・期間・注記", f"- 出どころ: {source}", f"- アカウント: {b['対象アカウント']}",
          f"- 期間: {s}〜{e}（{n} 日）。比べる相手: {clabel} {cs}〜{ce}（{cn} 日）。{tz}です。",
          "- 成果（コンバージョン）は媒体の数え方のままです。クリックのあとに遅れて足されることがあります。"
          + (f"{b['条件']['成果を確定とみなした最後の日']} より後の {b['成果の遅れ']['未確定の日数']} 日は暫定です。"
             if b["成果の遅れ"]["未確定の日数"] else ""),
          "- 前の期間との差は、原因を示すものではありません。原因の見立ては 7 に書いています。"]
    if ign:
        L.append("- コンバージョン値が無いので、ROAS（費用あたりの売上）は出していません。")
    info = b.get("内訳の数", {})
    if info.get("表示している数", 0) < info.get("対象の数", 0):
        L.append("- キャンペーン別は、費用の大きい順に上位だけを載せています。")
    L += ["- 指標の定義:", "", "| 指標 | 単位 | 定義 |", "|---|---|---|"]
    L += [f"| {d['指標']} | {d['単位']} | {d['定義']} |" for d in b["指標の定義"]]
    L += ["", f"- 照合番号: {bid}（文の数字を、計算の記録と機械で照らすための番号です）", ""]
    md = "\n".join(L) + "\n"
    path = out_dir() / f"external_{stem}_{s}_{e}.md"
    path.write_text(md, encoding="utf-8")
    return {
        "対象アカウント": b["対象アカウント"],
        "期間": f"今: {s}〜{e}（{n} 日）／比べる相手: {clabel} {cs}〜{ce}（{cn} 日）（{tz}）",
        "単位": "金額は円、率は %、率の差は pt",
        "型": {k: t[k] for k in ("名前", "読み手", "目的", "期間", "長さ", "言葉", "節", "共通の決まり")},
        "束ID": bid,
        "骨組み": md,
        "骨組みの保存先": str(path),
        "材料": {"運用者が決めたこと（期間の初日から今日まで、運用者の承認だけ）":
                 [{k: d[k] for k in ("日", "判断", "対象", "評価の時期")} for d in approved]},
        "道具の言葉（骨組みの本文）": tool_words(md),
        "束に足した数字": added,
        "読めなかった材料": missing,
        "注意": [n for n in b.get("注意", []) if not n.startswith(("比べる相手は", "前後の差は"))],
        "書き方": ["骨組みの【書く: …】を埋め、ほかの行と表はそのまま使う。【書く】の指示の行は消す。",
                 "本文（1〜7）に道具の言葉を書かない。出どころと照合番号は 8 の付録だけ。",
                 "書き終えたら report_external_check(text, 束ID) を通し、数字の「直すもの」と本文の道具の言葉を 0 件にしてから、"
                 "report_to_html で開いて読み手の目で見る。"],
    }


def external_check(text: str, bundle_id: str, allow=None) -> dict:
    """社外に出す前の点検: 数字の突き合わせ（report_number_check と同じ）と、本文の道具の言葉。"""
    chk = tools.report_number_check(text, bundle_id, allow)
    words = tool_words(str(text))
    ok = not chk["直すもの"] and not words
    return {"対象アカウント": "なし（文章の点検）", "期間": f"束 {bundle_id} の期間", "単位": "数字 1 つ・言葉 1 つごと",
            "結果": "出してよい形" if ok else f"直すもの: 数字 {len(chk['直すもの'])} 件・道具の言葉 {len(words)} 件",
            "数字の突き合わせ": {"結果": chk["結果"], "件数": chk["件数"], "直すもの": chk["直すもの"]},
            "道具の言葉（本文）": words,
            "読み方": ["道具の言葉は「付録」の見出しより前だけを見る。付録には出どころと照合番号を置いてよい。",
                     "「束」「C01」「report_…」「AI の提案」「【事実】」「API」などを、読み手の言葉に直す（例: 束 → 集計の記録）。"]}
