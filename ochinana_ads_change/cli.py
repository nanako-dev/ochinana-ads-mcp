"""ochinana-ads-change: 下書きを見る・検査する・承認して実行する・取り消す（本人が端末で動かす。AI の道具ではない）。

    uv run ochinana-ads-change list
    uv run ochinana-ads-change review C-20261130-090000-ab12
    ADS_ENABLE_CHANGES=1 uv run ochinana-ads-change apply C-20261130-090000-ab12
    ADS_ENABLE_CHANGES=1 uv run ochinana-ads-change undo X-20261130-091500-cd34
    uv run ochinana-ads-change log

守り:
- apply と undo は、①環境変数 ADS_ENABLE_CHANGES=1（AI のアプリの設定には入れない）②端末から直接（入力と出力が端末）
  ③画面に出た確認の語を打つ ④上限（ADS_CHANGE_LIMITS）の中 ⑤許可リストのアカウント ⑥検証中のキャンペーンでない、を全部満たすときだけ動く。
- 送る前に必ず検査だけの呼び出し（validate_only）を通す。通らなければ送らない。
- 実行したら changes/log.jsonl に、誰が・いつ・何を・取り消しの材料を残す。取り消しは undo で。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Optional

from ochinana_ads import drafts, gaql
from ochinana_ads.i18n import t  # ADS_LANG=en のときは英語の文を出す（既定は日本語のまま）

ENV_ENABLE = "ADS_ENABLE_CHANGES"
ENV_LIMITS = "ADS_CHANGE_LIMITS"
DEFAULT_LIMITS = {"1 回の件数": 20, "1 日の件数": 50, "1 回の予算の増額（円）": 0, "1 日の予算の増額（円）": 0, "予算の増額の率（%）": 20,
                  "予算の減額の率（%）": 50, "予算の下限（円）": 500}
REVIEW_HOURS = 24


class ChangeError(RuntimeError):
    pass


def limits() -> dict:
    raw = os.environ.get(ENV_LIMITS, "").strip()
    out = dict(DEFAULT_LIMITS)
    if raw:
        try:
            out.update({k: int(v) for k, v in json.loads(raw).items() if k in DEFAULT_LIMITS})
        except (ValueError, TypeError, AttributeError):
            raise ChangeError(t(f"{ENV_LIMITS} の JSON が読めない（例: {json.dumps(DEFAULT_LIMITS, ensure_ascii=False)}）",
                                f"Cannot read the JSON in {ENV_LIMITS} (e.g. {json.dumps(DEFAULT_LIMITS, ensure_ascii=False)}; keep the Japanese keys)"))
    return out


def load_draft(did: str) -> dict:
    p = drafts.changes_dir() / "drafts" / f"{did}.json"
    if not p.is_file() or not did.startswith("C-"):
        raise ChangeError(t(f"下書き {did} が無い（`list` で確かめる）", f"Draft {did} not found (check with `list`)"))
    return json.loads(p.read_text(encoding="utf-8"))


def log_path() -> Path:
    return drafts.changes_dir() / "log.jsonl"


def read_log() -> list:
    p = log_path()
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def digest(d: dict) -> str:
    """下書きの中身の照合（review したものと apply するものが同じかを見る）。"""
    body = json.dumps({k: d.get(k) for k in ("id", "アカウント", "種類", "中身")}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def reviews_path() -> Path:
    return drafts.changes_dir() / "reviews.jsonl"


def last_review(did: str) -> Optional[dict]:
    p = reviews_path()
    if not p.exists():
        return None
    rows = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
    rows = [r for r in rows if r.get("下書き") == did]
    return rows[-1] if rows else None


def _items(d: dict) -> int:
    b = d["中身"]
    return len(b.get("keywords") or b.get("criterion_ids") or b.get("ad_ids") or [1])


def check_limits(d: dict, today: Optional[date] = None) -> None:
    lim = limits()
    today = today or date.today()
    n = _items(d)
    if n > lim["1 回の件数"]:
        raise ChangeError(t(f"1 回の件数の上限 {lim['1 回の件数']} を超える（{n} 件）",
                            f"Exceeds the per-run item limit of {lim['1 回の件数']} ({n} items)"))
    done_today = [r for r in read_log() if r.get("日時", "").startswith(today.isoformat()) and r.get("操作") in ("実行", "取り消し")]
    if sum(_items(r["下書き"]) for r in done_today) + n > lim["1 日の件数"]:
        raise ChangeError(t(f"1 日の件数の上限 {lim['1 日の件数']} を超える", f"Exceeds the daily item limit of {lim['1 日の件数']}"))
    if d["種類"] == "budget":
        old = d["中身"].get("old_amount_yen")
        new = d["中身"]["new_amount_yen"]
        if not old:
            raise ChangeError(t("いまの予算の額が分からない（review で読んでから apply する）",
                                "The current budget amount is unknown (read it with review before apply)"))
        up = new - old
        if new < lim["予算の下限（円）"]:
            raise ChangeError(t(f"予算の下限 {lim['予算の下限（円）']} 円より下げない（{new} 円）。下限は {ENV_LIMITS} で本人が決める",
                                f"Do not lower the budget below the floor of {lim['予算の下限（円）']} JPY ({new} JPY). You set the floor in {ENV_LIMITS}"))
        if up < 0 and -up * 100 > old * lim["予算の減額の率（%）"]:
            raise ChangeError(t(f"予算の減額の率の上限 {lim['予算の減額の率（%）']}% を超える（{old} → {new} 円）",
                                f"Exceeds the budget decrease limit of {lim['予算の減額の率（%）']}% ({old} -> {new} JPY)"))
        if up > 0:
            if up > lim["1 回の予算の増額（円）"]:
                raise ChangeError(t(f"1 回の予算の増額の上限 {lim['1 回の予算の増額（円）']} 円を超える（+{up} 円）。上限は {ENV_LIMITS} で本人が決める",
                                    f"Exceeds the per-run budget increase limit of {lim['1 回の予算の増額（円）']} JPY (+{up} JPY). You set the limit in {ENV_LIMITS}"))
            if up * 100 > old * lim["予算の増額の率（%）"]:
                raise ChangeError(t(f"予算の増額の率の上限 {lim['予算の増額の率（%）']}% を超える",
                                    f"Exceeds the budget increase limit of {lim['予算の増額の率（%）']}%"))
            ups = sum(max(0, r["下書き"]["中身"]["new_amount_yen"] - (r["下書き"]["中身"].get("old_amount_yen") or 0))
                      for r in done_today if r["下書き"]["種類"] == "budget")
            if ups + up > lim["1 日の予算の増額（円）"]:
                raise ChangeError(t(f"1 日の予算の増額の上限 {lim['1 日の予算の増額（円）']} 円を超える",
                                    f"Exceeds the daily budget increase limit of {lim['1 日の予算の増額（円）']} JPY"))


def _require_human(args, need_enable: bool = True) -> None:
    if need_enable and os.environ.get(ENV_ENABLE) != "1":
        raise ChangeError(t(f"変える操作は、端末で {ENV_ENABLE}=1 を付けて動かしたときだけ（AI のアプリの設定には入れない）",
                            f"Changes only run when you start this in a terminal with {ENV_ENABLE}=1 (never put it in the AI app's settings)"))
    if not getattr(args, "allow_pipe", False) and not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise ChangeError(t("本人が自分の端末で直接動かすためのもの（AI や別のプログラムからは動かさない）",
                            "This is meant to be run directly by you in your own terminal (not from the AI or another program)"))


def _confirm(ask: Callable[[str], str], what: str) -> None:
    word = secrets.token_hex(2)
    got = ask(t(f"\n{what}\n実行するなら、確認の語 {word} を打ってください（ほかは取りやめ）: ",
                f"\n{what}\nTo run it, type the confirmation word {word} (anything else cancels): ")).strip()
    if got != word:
        raise ChangeError(t("確認の語が違うので、取りやめた（アカウントは変えていない）",
                            "The confirmation word did not match, so it was cancelled (the account was not changed)"))


def _campaigns_of(client, d: dict) -> list:
    """下書きが触るキャンペーン（ID と名前）を API で読む（読むだけの問い合わせ）。"""
    b = d["中身"]
    if d["種類"] == "negative_keywords":
        q = f"SELECT campaign.id, campaign.name FROM campaign WHERE campaign.id = {int(b['campaign_id'])}"
    elif d["種類"] in ("pause_keywords", "pause_ads"):
        q = f"SELECT campaign.id, campaign.name FROM ad_group WHERE ad_group.id = {int(b['ad_group_id'])}"
    else:
        path = f"customers/{d['アカウント']}/campaignBudgets/{int(b['budget_id'])}"
        q = f"SELECT campaign.id, campaign.name FROM campaign WHERE campaign.campaign_budget = '{path}'"
    out = []
    for batch in client.get_service("GoogleAdsService").search_stream(customer_id=d["アカウント"], query=q):
        for row in batch.results:
            out.append((str(row.campaign.id), row.campaign.name))
    return out


def _frozen_names(client, d: dict) -> None:
    """触るキャンペーンを API で確かめ、検証中のキャンペーンなら止める。キャンペーンが分からないときも止める。"""
    camps = _campaigns_of(client, d)
    if not camps:
        raise ChangeError(t("下書きが触るキャンペーンを読めなかったので、実行しない（ID を確かめる）",
                            "Could not read the campaigns the draft touches, so it will not run (check the IDs)"))
    for cid, name in camps:
        why = drafts.frozen_reason(cid, name)
        if why:
            raise ChangeError(t(f"{why}なので、実行しない", f"Will not run: {why}"))


def _client():
    from ochinana_ads.client import load_client

    return load_client()


def show(d: dict) -> None:
    print(json.dumps({k: d[k] for k in ("id", "作成", "アカウント", "種類の名前", "段", "中身", "理由", "誰の提案", "状態")},
                     ensure_ascii=False, indent=1))


def cmd_review(args, client=None, now: Optional[datetime] = None) -> dict:
    """中身を見せ、検査だけ（validate_only）を通す。本人の端末で動かしたときだけ、review の記録（中身の照合）を残す。"""
    from . import google_ops

    _require_human(args, need_enable=False)
    d = load_draft(args.id)
    if d.get("状態") != "下書き":
        raise ChangeError(t(f"この下書きは「{d.get('状態')}」なので、review しない", f"This draft is \"{d.get('状態')}\", so it is not reviewed"))
    gaql.normalize_customer_id(d["アカウント"])
    client = client or _client()
    _frozen_names(client, d)
    if d["種類"] == "budget":  # いまの額を毎回読み直す
        d["中身"]["old_amount_yen"] = google_ops.current_budget_yen(client, d)
        if not d["中身"]["old_amount_yen"]:
            raise ChangeError(t("予算の額を読めなかった（budget_id を確かめる）", "Could not read the budget amount (check budget_id)"))
        (drafts.changes_dir() / "drafts" / f"{d['id']}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    show(d)
    info = google_ops.check_only(client, d)
    if info.get("変更なし"):
        print(t(f"\nもとから止まっているなどで、変えない物: {info['変更なし']}",
                f"\nItems not changed (already paused, etc.): {info['変更なし']}"))
    print(t(f"\n検査（validate_only）は通った（操作 {info['操作の数']} 件）。アカウントはまだ変えていない。",
            f"\nThe check (validate_only) passed ({info['操作の数']} operations). The account has not been changed yet."))
    try:
        check_limits(d)
        print(t("上限の中に入っている。", "It is within the limits."))
    except ChangeError as ex:
        print(t(f"ただし上限で止まる: {ex}", f"But it will be stopped by a limit: {ex}"))
    now = now or datetime.now()
    with reviews_path().open("a", encoding="utf-8") as f:
        f.write(json.dumps({"下書き": d["id"], "日時": now.isoformat(timespec="seconds"), "照合": digest(d)}, ensure_ascii=False) + "\n")
    print(t(f"review の記録を残した。{REVIEW_HOURS} 時間以内に、中身を変えずに apply できる。",
            f"Saved the review record. You can apply it within {REVIEW_HOURS} hours without changing its contents."))
    return d


def cmd_apply(args, client=None, ask: Callable[[str], str] = input, now: Optional[datetime] = None) -> dict:
    from . import google_ops

    _require_human(args)
    d = load_draft(args.id)
    if d.get("状態") != "下書き":
        raise ChangeError(t(f"この下書きは「{d.get('状態')}」なので、もう実行できない", f"This draft is \"{d.get('状態')}\", so it can no longer run"))
    rv = last_review(d["id"])
    if rv is None:
        raise ChangeError(t("まだ review していない。先に端末で review して、中身と検査の結果を見る",
                            "Not reviewed yet. Run review in the terminal first and look at the contents and the check result"))
    if rv.get("照合") != digest(d):
        raise ChangeError(t("review のあとに下書きの中身が変わっている。もう一度 review する",
                            "The draft changed after review. Review it again"))
    try:
        age = (now or datetime.now()) - datetime.fromisoformat(rv["日時"])
    except ValueError:
        raise ChangeError(t("review の記録が読めない。もう一度 review する", "Cannot read the review record. Review it again")) from None
    if age.total_seconds() > REVIEW_HOURS * 3600:
        raise ChangeError(t(f"review から {REVIEW_HOURS} 時間を過ぎた。もう一度 review する",
                            f"More than {REVIEW_HOURS} hours since review. Review it again"))
    gaql.normalize_customer_id(d["アカウント"])
    client = client or _client()
    _frozen_names(client, d)
    check_limits(d, (now or datetime.now()).date())
    show(d)
    _confirm(ask, t(f"上の下書き（{d['種類の名前']}）を、アカウント {d['アカウント']} に実行します。",
                    f"This will run the draft above ({d['種類の名前']}) on account {d['アカウント']}."))
    try:
        result = google_ops.apply(client, d)
    except google_ops.StateChanged as ex:
        raise ChangeError(str(ex)) from None
    now = now or datetime.now()
    rec = {"id": f"X-{now:%Y%m%d-%H%M%S}-{secrets.token_hex(2)}", "日時": now.isoformat(timespec="seconds"), "操作": "実行",
           "誰が": "運用者（端末で確認の語を打った）", "下書き": d, "実行": result}
    with log_path().open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    d["状態"] = "実行済み"
    d["実行の記録"] = rec["id"]
    (drafts.changes_dir() / "drafts" / f"{d['id']}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print(t(f"\n実行した（記録 {rec['id']}）。取り消すときは `{ENV_ENABLE}=1 uv run ochinana-ads-change undo {rec['id']}`。",
            f"\nDone (record {rec['id']}). To undo: `{ENV_ENABLE}=1 uv run ochinana-ads-change undo {rec['id']}`."))
    return rec


def cmd_undo(args, client=None, ask: Callable[[str], str] = input, now: Optional[datetime] = None) -> dict:
    from . import google_ops

    _require_human(args)
    rec = next((r for r in read_log() if r.get("id") == args.id and r.get("操作") == "実行"), None)
    if rec is None:
        raise ChangeError(t(f"実行の記録 {args.id} が無い（`log` で確かめる）", f"Execution record {args.id} not found (check with `log`)"))
    if any(r.get("操作") == "取り消し" and r.get("取り消した記録") == args.id for r in read_log()):
        raise ChangeError(t("この実行は、もう取り消してある", "This execution has already been undone"))
    d = rec["下書き"]
    gaql.normalize_customer_id(d["アカウント"])  # 許可リストの外は取り消しもしない
    client = client or _client()
    _frozen_names(client, d)  # 検証中のキャンペーンは、取り消しでも触らない
    if d["種類"] == "budget":  # 取り消しは「いまの額 → 元の額」の予算の変更として、同じ上限を通す
        back = {**d, "中身": {**d["中身"], "old_amount_yen": d["中身"]["new_amount_yen"], "new_amount_yen": d["中身"]["old_amount_yen"]}}
        check_limits(back, (now or datetime.now()).date())
    else:
        check_limits({**d, "中身": {**d["中身"], "keywords": rec["実行"].get("結果") or [1]}}, (now or datetime.now()).date())
    _confirm(ask, t(f"記録 {args.id}（{d['種類の名前']}）を取り消します。", f"This will undo record {args.id} ({d['種類の名前']})."))
    try:
        result = google_ops.undo(client, rec)
    except google_ops.StateChanged as ex:
        raise ChangeError(str(ex)) from None
    now = now or datetime.now()
    out = {"id": f"U-{now:%Y%m%d-%H%M%S}-{secrets.token_hex(2)}", "日時": now.isoformat(timespec="seconds"), "操作": "取り消し",
           "誰が": "運用者（端末で確認の語を打った）", "取り消した記録": args.id, "下書き": rec["下書き"], "実行": result}
    with log_path().open("a", encoding="utf-8") as f:
        f.write(json.dumps(out, ensure_ascii=False) + "\n")
    print(t(f"\n取り消した（記録 {out['id']}）。", f"\nUndone (record {out['id']})."))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="ochinana-ads-change", description=t("下書きを検査・実行・取り消しする（本人が端末で動かす）",
                                                                          "check, run and undo drafts (run it yourself in a terminal)"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help=t("下書きの一覧", "list drafts"))
    sub.add_parser("log", help=t("実行と取り消しの記録", "records of runs and undos"))
    for name in ("review", "apply", "undo"):
        sub.add_parser(name).add_argument("id")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "list":
            print(json.dumps(drafts.list_drafts(50), ensure_ascii=False, indent=1))
        elif args.cmd == "log":
            for r in read_log():
                print(r["id"], r["日時"], r["操作"], r["下書き"]["種類の名前"], r["下書き"]["アカウント"])
        elif args.cmd == "review":
            cmd_review(args)
        elif args.cmd == "apply":
            cmd_apply(args)
        else:
            cmd_undo(args)
    except (ChangeError, ValueError) as ex:
        print(t(f"止めました: {ex}", f"Stopped: {ex}"), file=sys.stderr)
        return 2
    except Exception as ex:  # 認証の値やトレースは出さない
        from ochinana_ads.client import explain_api_error

        print(explain_api_error(ex) if getattr(ex, "failure", None) is not None else t(f"止めました（{type(ex).__name__}）",
              f"Stopped ({type(ex).__name__})"), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
