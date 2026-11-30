"""言葉の切り替え（ADS_LANG=en）。既定の日本語は変えず、en のときだけ英語にする。本物の API・本物の知識ベースは使わない。"""
import argparse
import asyncio
import csv
import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from ochinana_ads import connect, convert, gaql, i18n, kb, server

JP = i18n.has_japanese


@pytest.fixture()
def en(monkeypatch):
    monkeypatch.setenv(i18n.ENV_LANG, "en")


@pytest.fixture()
def ja(monkeypatch):
    monkeypatch.delenv(i18n.ENV_LANG, raising=False)


def _keys(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from _keys(v)
    elif isinstance(o, list):
        for x in o:
            yield from _keys(x)


# ---------------- 切り替えの決まり ----------------

def test_言葉は呼ぶたびに環境変数を読む(monkeypatch):
    monkeypatch.delenv(i18n.ENV_LANG, raising=False)
    assert i18n.lang() == "ja"
    for v in ("en", "EN", "en_US", "en-GB", "english"):
        monkeypatch.setenv(i18n.ENV_LANG, v)
        assert i18n.lang() == "en"
    for v in ("ja", "", "fr", "japanese"):
        monkeypatch.setenv(i18n.ENV_LANG, v)
        assert i18n.lang() == "ja"


def test_既定の日本語では_返り値をそのまま返す(ja):
    obj = {"対象アカウント": "なし（計算）", "行": [{"表示": 1, "注記": "まだ無い"}]}
    assert i18n.localize(obj, "unit_economics") is obj
    assert i18n.error_text("許可リストが空") == "許可リストが空"
    rows = [{"表示回数": 1}]
    assert i18n.rows_en(rows) is rows
    assert i18n.t("日本語", "English") == "日本語"


def test_既定の日本語では_道具の説明とサーバーの説明は元のまま(ja):
    tools = asyncio.run(server.server.list_tools())
    gp = next(t for t in tools if t.name == "get_performance")
    assert gp.title == "実績を読む" and gp.description == server.get_performance.__doc__
    assert "答える前に必ず知識ベースを引く" in server.server.instructions
    out = server.unit_economics(sale_price_yen=10000, gross_margin_rate=0.4)
    assert "損益分岐の獲得単価" in out and "language_note" not in out and "japan_specific" not in out


# ---------------- 道具の説明とサーバーの説明 ----------------

def test_en_では_全部の道具の題名と説明が英語(en):
    tools = asyncio.run(server.server.list_tools())
    assert len(tools) == len(i18n.TOOLS_EN)
    for t in tools:
        title, desc = i18n.TOOLS_EN[t.name]
        assert t.title == title and t.description == desc
        assert not JP(t.title), t.name
        jp_chars = sum(1 for ch in desc if JP(ch))
        assert jp_chars / len(desc) < 0.12, t.name  # 日本語は、渡す値の例（kind='状態' など）だけ
        assert t.input_schema and t.annotations  # 引数と注釈はそのまま


def test_en_の説明は_道具の名前と引数を落としていない(en):
    tools = {t.name: t for t in asyncio.run(server.server.list_tools())}
    for name, t in tools.items():
        props = set((t.input_schema or {}).get("properties", {}))
        ja_doc = getattr(server, name).__doc__ or ""
        for arg in props:
            if arg in ja_doc:  # 日本語の説明が触れている引数は、英語の説明でも触れる
                assert arg in t.description, (name, arg)


def test_en_では_サーバーの説明が英語(en):
    ins = server.server.instructions
    assert "always consult the knowledge base" in ins and "kb_read(file='90')" in ins
    assert "measurement -> definition of results -> narrowing -> assets -> structure -> bids and budget -> expansion" in ins
    assert "unverified" in ins and "hypothes" in ins and "30 days" in ins and "ADS_LANG=en" in ins


# ---------------- 返り値 ----------------

def test_en_では_返り値のキーが英語(en):
    out = server.unit_economics(sale_price_yen=10000, gross_margin_rate=0.4)
    assert "Break-even CPA" in out and "Target account" in out
    assert not [k for k in _keys(out) if JP(k)]
    out = server.budget_pace(monthly_budget_yen=300000, spent_yen=120000, remaining_days=15)
    assert "Pace (%)" in out and not [k for k in _keys(out) if JP(k)]


def test_en_でも_数字は変わらない(monkeypatch):
    monkeypatch.delenv(i18n.ENV_LANG, raising=False)
    ja_out = server.significance(mode="2案の差", a_success=10, a_total=500, b_success=30, b_total=500)
    monkeypatch.setenv(i18n.ENV_LANG, "en")
    en_out = server.significance(mode="2案の差", a_success=10, a_total=500, b_success=30, b_total=500)
    ja_nums = sorted(json.dumps(v) for v in _leaves(ja_out) if isinstance(v, (int, float)))
    en_nums = sorted(json.dumps(v) for v in _leaves(en_out) if isinstance(v, (int, float)))
    assert ja_nums == en_nums


def _leaves(o):
    if isinstance(o, dict):
        for v in o.values():
            yield from _leaves(v)
    elif isinstance(o, list):
        for x in o:
            yield from _leaves(x)
    else:
        yield o


def test_訳せない文は日本語のまま返し_印を付ける(en):
    out = i18n.localize({"対象": "ベーグルの春の新作", "注記": "まだ無い"}, "x")
    assert out["Target"] == "ベーグルの春の新作"  # キャンペーン名などは名前のまま
    assert out["Notes"] == "Not yet available"
    assert out["language_note"] == i18n.LANGUAGE_NOTE
    full = i18n.localize({"注記": "まだ無い"}, "x")
    assert "language_note" not in full


def test_半分だけ英語の文にしない(en):
    text, ok = i18n.text("Meta の許可リストが空。まだ誰も知らない新しい文。")
    assert not ok and text == "Meta の許可リストが空。まだ誰も知らない新しい文。"


def test_英語にすると重なるキーは元のまま残す(en):
    out = i18n.localize({"クリック": 1, "クリック数": 2}, "x")
    assert sorted(out.values(), key=str)[:2] == [1, 2] and "Clicks" in out and "クリック数" in out


def test_Markdown_の表は見出しと決まったますを英語にし_名前は残す(en):
    table = "| 指標 | 今 | 前 |\n|---|--:|--:|\n| 表示回数 | 1,000 回 | 900 回 |\n| 費用 | 5,000 円 | 4,000 円 |\n| 春の募集 | 確定 | 木 |"
    out, ok = i18n.text(table)
    assert out.splitlines()[0] == "| Metric | Current | Previous |"
    assert "| Impressions | 1,000 | 900 |" in out and "| Cost | 5,000 JPY | 4,000 JPY |" in out
    assert "| 春の募集 | settled | Thu |" in out and not ok


def test_en_では_日本だけに当てはまる内容に印を付ける(en):
    out = server.ad_text_check(ad_type="rsa", fields={"見出し": ["ベーグルの新作"], "説明文": ["説明です"]})
    assert any(i18n.JAPAN_ONLY in x and "half-width" in x for x in out["japan_specific"])
    marks = i18n.japan_specific("lineyahoo_get_performance", {}, {}, [])
    assert marks and "LINE Yahoo" in marks[0]
    marks = i18n.japan_specific("kb_read", {"media": "google"}, {}, ["31_日本の広告法規とポリシー.md"])
    assert marks and "Japanese advertising law" in marks[0]
    assert i18n.japan_specific("kb_read", {"media": "meta"}, {}, ["00_全体像.md"]) == []


def test_en_では_文書を返す道具は訳さずに印を付ける(en):
    text = server.get_principles()
    assert text.startswith("[Note: this document is written in Japanese")


# ---------------- CSV の列の名前 ----------------

def test_CSV_の列の名前は_en_のとき英語(tmp_path, monkeypatch):
    rows = [{"キャンペーン": "春", "表示回数": 10, "費用": 100}]
    monkeypatch.delenv(i18n.ENV_LANG, raising=False)
    ja_path = convert.write_csv(tmp_path / "ja.csv", rows)
    monkeypatch.setenv(i18n.ENV_LANG, "en")
    en_path = convert.write_csv(tmp_path / "en.csv", rows)
    with open(ja_path, encoding="utf-8-sig") as f:
        assert next(csv.reader(f)) == ["キャンペーン", "表示回数", "費用"]
    with open(en_path, encoding="utf-8-sig") as f:
        r = csv.reader(f)
        assert next(r) == ["Campaign", "Impressions", "Cost"]
        assert next(r) == ["春", "10", "100"]  # 値はそのまま
    assert rows == [{"キャンペーン": "春", "表示回数": 10, "費用": 100}]  # 渡した行は書き換えない


# ---------------- エラーの文 ----------------

def test_許可リストが空のエラーは_en_のとき英語(en, monkeypatch):
    monkeypatch.setattr(gaql, "ALLOWED_CUSTOMER_IDS", ())
    with pytest.raises(ToolError) as e:
        server.get_performance(customer_id="1112223333", start="2026-11-01", end="2026-11-07")
    assert str(e.value).startswith("The allowlist is empty.") and "ochinana-ads-connect check" in str(e.value)
    assert not JP(str(e.value))
    monkeypatch.delenv("ADS_ALLOWED_META_ACCOUNT_IDS", raising=False)
    with pytest.raises(ToolError, match="The Meta allowlist is empty"):
        server.meta_list_accounts()


def test_許可リストが空のエラーは_既定では日本語のまま(ja, monkeypatch):
    monkeypatch.setattr(gaql, "ALLOWED_CUSTOMER_IDS", ())
    with pytest.raises(ToolError, match="許可リストが空です"):
        server.get_performance(customer_id="1112223333", start="2026-11-01", end="2026-11-07")


@pytest.mark.parametrize("kw, want", [
    ({"customer_id": "123"}, "The account ID must be 10 digits (got: '123')"),
    ({"customer_id": "9998887777"}, "Account 9998887777 is not in the allowlist, so it is not read."),
    ({"customer_id": "1112223333", "start": "2026/11/01"}, "Start date must be YYYY-MM-DD (got: '2026/11/01')"),
    ({"customer_id": "1112223333", "start": "2026-11-09"}, "Start date 2026-11-09 is after end date 2026-11-07"),
    ({"customer_id": "1112223333", "level": "x"}, "level must be one of"),
])
def test_よく出るエラーは_en_のとき英語(en, kw, want):
    args = {"start": "2026-11-01", "end": "2026-11-07", **kw}
    with pytest.raises(ToolError) as e:
        server.get_performance(**args)
    assert want in str(e.value) and not JP(str(e.value))


def test_鍵のファイルが無いときの直し方は_en_のとき英語(en, monkeypatch):
    for k in ("GOOGLE_ADS_CONFIGURATION_FILE_PATH", "META_ADS_TOKEN_FILE", "ADS_CHATGPT_KEY_FILE", "ADS_GA4_CREDENTIALS_FILE",
              "ADS_GSC_CREDENTIALS_FILE", "ADS_LINEYAHOO_TOKEN_FILE", "ADS_MICROSOFT_TOKEN_FILE", "ADS_TIKTOK_TOKEN_FILE",
              "ADS_X_CREDENTIALS_FILE"):
        monkeypatch.delenv(k, raising=False)
    out = server.check_connection()
    text = json.dumps(out, ensure_ascii=False)
    assert not JP(text.replace(i18n.LANGUAGE_NOTE, "")), [x for x in text.split('"') if JP(x)][:5]
    assert "Meta Ads" in out and "GA4" in out and "How to fix" in text and "restart the AI app" in text


# ---------------- 端末の文 ----------------

def test_connect_の端末の文は_en_のとき英語(en, tmp_path, capsys, monkeypatch):
    rc = connect.main(["token", "--client-secret", str(tmp_path / "none.json"), "--out", str(tmp_path / "x.yaml")])
    err = capsys.readouterr().err
    assert rc == 2 and err.startswith("Stopped: OAuth client JSON not found") and not JP(err.replace(str(tmp_path), ""))
    res = connect.allow_line([{"ID": "1112223333", "種類": "manager"}, {"ID": "4445556666", "種類": "standard", "via": "1112223333"}])
    assert res["line"] == "ADS_ALLOWED_CUSTOMER_IDS=1112223333,4445556666"
    assert all(not JP(n) for n in res["notes"]) and any("Manager accounts have no performance" in n for n in res["notes"])
    monkeypatch.delenv("META_ADS_TOKEN_FILE", raising=False)
    out = connect.cmd_check_media(argparse.Namespace(media="meta", allow_pipe=True), ask=lambda q: "")
    shown = capsys.readouterr().out
    assert out is None and "Getting ready to read Meta Ads" in shown and "Current status:" in shown
    assert not JP(shown)


def test_connect_の端末の文は_既定では日本語のまま(ja, tmp_path, capsys):
    rc = connect.main(["token", "--client-secret", str(tmp_path / "none.json"), "--out", str(tmp_path / "x.yaml")])
    assert rc == 2 and capsys.readouterr().err.startswith("止めました: OAuth クライアントの JSON が見つからない")
    res = connect.allow_line([{"ID": "1112223333", "種類": "マネージャー"}])
    assert res["notes"] == ["マネージャーのアカウントには実績が無い。配下の通常のアカウントを選ぶ"]


def test_変える部品の端末の文も_en_のとき英語(en, capsys):
    from ochinana_ads_change import cli

    assert cli.main(["review", "C-20261130-000000-0000"]) == 2  # テストの中は端末でないので止まる
    err = capsys.readouterr().err
    assert err.startswith("Stopped: This is meant to be run directly by you in your own terminal") and not JP(err)


# ---------------- 知識ベースの英語版の読み分け ----------------

RULE_HEAD_JA = ["id", "分野", "対象", "ルール", "値", "できる／できない", "条件・例外", "印", "根拠の種類", "出典 URL",
                "確認日", "元の場所", "食い違いの内容", "変更予定"]
RULE_HEAD_EN = ["id", "Field", "Target", "Rule", "Value", "Can / cannot", "Conditions and exceptions", "Marks", "Evidence type",
                "Source URL", "Checked", "Original location", "Conflict details", "Scheduled change"]


def write_manifest(root, complete):
    """媒体仕様メモ_en/_manifest.json の見本（実物と同じ形: files → 媒体のフォルダ/相対の場所 → chars・translated・complete）。"""
    files = {k: {"chars": 100, "translated": 1.0 if v else 0.4, "complete": v} for k, v in complete.items()}
    (root / "_manifest.json").write_text(json.dumps({"built": "2026-11-30", "files": files}, ensure_ascii=False), encoding="utf-8")


@pytest.fixture()
def kbs(tmp_path, monkeypatch):
    """日本語の知識ベース（2 本＋rules.csv＋quiz.jsonl）と、英語版（01 と rules.csv と quiz.jsonl だけ訳した）。"""
    g = tmp_path / "媒体仕様メモ" / "Google広告の基礎"
    g.mkdir(parents=True)
    (g / "01_オークション.md").write_text(
        "# オークションと品質スコア\n\n- 確認日: 2026-11-20\n\n## 1. 品質スコア\n\n品質スコアは 1〜10。\n", encoding="utf-8")
    (g / "02_入札.md").write_text("# 自動入札\n\n- 確認日: 2026-11-21\n\n## 1. 学習\n\n品質スコアと学習の期間。\n", encoding="utf-8")
    with open(g / "rules.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(RULE_HEAD_JA)
        w.writerow(["R-1", "文字数と本数", "検索", "見出しは 30 まで", "30", "できる", "", "✅", "公式", "https://x", "2026-11-20", "05", "", ""])
    (g / "quiz.jsonl").write_text('{"id": "Q-1", "分野": "入札", "問い": "学習期間は何日？", "正解": "約 7 日"}\n', encoding="utf-8")
    e = tmp_path / "媒体仕様メモ_en" / "Google広告の基礎"  # 既定の置き場所（ADS_KB_DIR の 1 つ上 + _en）
    e.mkdir(parents=True)
    (e / "01_オークション.md").write_text(
        "# Auction and Quality Score\n\n- Checked: 2026-11-22\n\n## 1. Quality Score\n\nQuality Score ranges from 1 to 10.\n",
        encoding="utf-8")
    with open(e / "rules.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(RULE_HEAD_EN)  # 英語の列の名前でも読める
        w.writerow(["R-1", "Characters and counts", "Search", "Headlines up to 30", "30", "can", "", "✅", "official",
                    "https://x", "2026-11-20", "05", "", ""])
    (e / "quiz.jsonl").write_text('{"id": "Q-1", "分野": "Bidding", "問い": "How many days is the learning period?", '
                                  '"正解": "About 7 days"}\n', encoding="utf-8")
    (e / "02_入札.md").write_text("# Smart bidding (half done)\n\n品質スコアと学習の期間。\n", encoding="utf-8")  # 訳しかけ
    write_manifest(e.parent, {"Google広告の基礎/01_オークション.md": True, "Google広告の基礎/02_入札.md": False,
                              "Google広告の基礎/rules.csv": True, "Google広告の基礎/quiz.jsonl": True,
                              "Meta広告の基礎/00_全体像.md": False})
    monkeypatch.setenv(kb.ENV_KB_DIR, str(g))
    monkeypatch.delenv(kb.ENV_KB_DIR_EN, raising=False)
    return g, e


def test_英語版がある_ファイルは英語版を読む(kbs, en):
    out = server.kb_read(file="01")
    body = json.dumps(out, ensure_ascii=False)
    assert "Quality Score ranges from 1 to 10." in body and "品質スコアは" not in body
    assert out["kb_language"]["English"] == ["01_オークション.md"]
    assert "kb_note" not in out
    assert out["kb_marks"]["〔推論〕"].startswith("inferred") and "Playbook" in out["kb_terms"]["運用の型"]


def test_訳しかけ_complete_でない_ファイルは日本語のまま返し_未訳の印を付ける(kbs, en):
    out = server.kb_read(file="02")
    assert "品質スコアと学習の期間" in json.dumps(out, ensure_ascii=False)
    assert out["kb_language"][i18n.KB_NOT_TRANSLATED] == ["02_入札.md"]
    assert i18n.KB_NOT_TRANSLATED in out["kb_note"] and out["language_note"] == i18n.LANGUAGE_NOTE


def test_探すときは_ファイルごとに英語と日本語が混ざってよい(kbs, en):
    out = server.kb_search(query="Quality")
    assert out["Rows"] and all(r["File"] == "01_オークション.md" for r in out["Rows"])
    assert all(r.get("Language") == "English" for r in out["Rows"])
    out = server.kb_search(query="品質スコア")
    files = {r["File"] for r in out["Rows"]}
    assert files == {"02_入札.md"}  # 01 は英語版を読むので、日本語の語では当たらない
    assert all(r["Language"] == "Japanese (not translated yet)" for r in out["Rows"])
    overview = server.kb_overview()
    assert set(overview["kb_language"]["English"]) >= {"01_オークション.md"}
    assert "02_入札.md" in overview["kb_language"][i18n.KB_NOT_TRANSLATED]


def test_英語版の_rules_csv_と_quiz_jsonl_を使う(kbs, en):
    out = server.kb_rules(query="Headlines")
    text = json.dumps(out, ensure_ascii=False)
    assert "Headlines up to 30" in text and "見出しは 30 まで" not in text
    q = server.kb_quiz(id="Q-1", mode="答え")
    assert "About 7 days" in json.dumps(q, ensure_ascii=False)


def test_英語版の場所は環境変数で変えられる(kbs, en, tmp_path, monkeypatch):
    other = tmp_path / "どこか" / "kb_en"
    (other / "Google広告の基礎").mkdir(parents=True)
    (other / "Google広告の基礎" / "02_入札.md").write_text("# Smart bidding\n\n## 1. Learning\n\nLearning period text.\n",
                                                      encoding="utf-8")
    write_manifest(other, {"Google広告の基礎/02_入札.md": True})
    monkeypatch.setenv(kb.ENV_KB_DIR_EN, str(other))
    out = server.kb_read(file="02")
    assert "Learning period text." in json.dumps(out, ensure_ascii=False)
    assert kb.en_dir("google") == other / "Google広告の基礎"
    out = server.kb_read(file="01")  # こちらの場所には 01 の英語版が無い
    assert out["kb_language"][i18n.KB_NOT_TRANSLATED] == ["01_オークション.md"]


def test_既定の日本語では_英語版があっても日本語を読み_印も付けない(kbs, ja):
    out = server.kb_read(file="01")
    body = json.dumps(out, ensure_ascii=False)
    assert "品質スコアは 1〜10" in body and "Quality Score ranges" not in body
    assert "kb_language" not in out and "言語" not in body
    hits = kb.search("品質スコア")
    assert {h["ファイル"] for h in hits["行"]} == {"01_オークション.md", "02_入札.md"}
    assert all("言語" not in h for h in hits["行"])
    assert [r["ルール"] for r in kb.rule_csv_rows()] == ["見出しは 30 まで"]


def test_en_と_ja_を行き来しても_キャッシュが混ざらない(kbs, monkeypatch):
    monkeypatch.setenv(i18n.ENV_LANG, "en")
    assert "Quality Score ranges" in json.dumps(server.kb_read(file="01"), ensure_ascii=False)
    monkeypatch.delenv(i18n.ENV_LANG)
    out = server.kb_read(file="01")
    assert "品質スコアは" in json.dumps(out, ensure_ascii=False) and "kb_language" not in out
    assert all("言語" not in h for h in kb.search("品質スコア")["行"])
    monkeypatch.setenv(i18n.ENV_LANG, "en")
    assert "Quality Score ranges" in json.dumps(server.kb_read(file="01"), ensure_ascii=False)


# ---------------- 守り ----------------

def test_言葉の部品は_変える部品を読み込まず_外へ何も送らない():
    from pathlib import Path

    import re

    src = Path(i18n.__file__).read_text(encoding="utf-8")
    imports = re.findall(r"^\s*(?:from|import)\s+([\w.]+)", src, re.M)
    assert not [m for m in imports if m.startswith(("ochinana_ads_change", "urllib", "requests", "http"))], imports
    assert "http_get" not in src and "mutate" not in src.lower()


def test_対訳表の英語に日本語が混ざっていない():
    import re

    keep = re.compile(r"型\d+(?:§[\d-]+)?")  # 参照の書き方（型08 など）は英語の文の中でもそのまま（訳し方.md §3）
    for table in (i18n.KEYS, i18n.LABELS, i18n.VALUES):
        assert not [v for v in table.values() if JP(keep.sub("", v))]


def test_manifest_が無い_か壊れているときは_英語版を使わない(kbs, en):
    g, e = kbs
    (e.parent / "_manifest.json").unlink()
    out = server.kb_read(file="01")
    assert "品質スコアは 1〜10" in json.dumps(out, ensure_ascii=False)
    assert out["kb_language"][i18n.KB_NOT_TRANSLATED] == ["01_オークション.md"]
    (e.parent / "_manifest.json").write_text("{壊れた", encoding="utf-8")
    assert "品質スコアは 1〜10" in json.dumps(server.kb_read(file="01"), ensure_ascii=False)
    assert [r["ルール"] for r in kb.rule_csv_rows()] == ["見出しは 30 まで"]  # 機械用の表も日本語に戻る


def test_訳し終えたファイルが増えると_呼ぶたびに拾う(kbs, en):
    g, e = kbs
    assert server.kb_read(file="02")["kb_language"][i18n.KB_NOT_TRANSLATED] == ["02_入札.md"]
    (e / "02_入札.md").write_text("# Smart bidding\n\n## 1. Learning\n\nQuality Score and the learning period.\n", encoding="utf-8")
    write_manifest(e.parent, {"Google広告の基礎/01_オークション.md": True, "Google広告の基礎/02_入札.md": True})
    out = server.kb_read(file="02")
    assert "Quality Score and the learning period." in json.dumps(out, ensure_ascii=False)
    assert out["kb_language"]["English"] == ["02_入札.md"]


def test_kb_kata_には状の名前の表を添える(en):
    marks = i18n.localize({"状態": "状3"}, "kb_kata")
    assert marks["kb_states"]["状3"] == "3 Not enough data" and marks["Status"] == "状3"  # ID はそのまま


def test_実物の_manifest_の形を読める():
    from pathlib import Path

    real = Path(kb.DEFAULT_KB_DIR).parent.with_name(Path(kb.DEFAULT_KB_DIR).parent.name + "_en") / kb.MANIFEST
    if not real.is_file():
        pytest.skip("実物の英語版の知識ベースが無い環境")
    data = json.loads(real.read_text(encoding="utf-8"))
    assert isinstance(data.get("files"), dict)
    assert all({"complete"} <= set(v) for v in data["files"].values())


def test_英語版で読めない道具は_日本語の元で読み直し_その旨を返す(en):
    calls = []

    def kb_kata():
        calls.append(kb._lang_en())
        if kb._lang_en():
            raise kb.KBError("型06 に「決定木」の節が見つからない（見出しが変わった可能性がある）")
        return {"状態": "状3"}

    out = server._guard(kb_kata)()
    assert calls == [True, False]  # 1 回目は英語版、2 回目は日本語の元
    assert 'No "decision tree" section was found in 型06' in out["kb_fallback"] and out["Status"] == "状3"
    assert kb._lang_en() is True  # 抜けたら英語版に戻る


def test_英語版でも日本語の元でも読めない誤りは_そのままエラーにする(en):
    def kb_read():
        raise kb.KBError("ファイル '99' に当たるメモが無い")

    with pytest.raises(ToolError, match="No note matches file '99'"):
        server._guard(kb_read)()


# ---------------- X の広告（OAuth 2.0）の文 ----------------

def _x_env(tmp_path, monkeypatch, **over):
    from ochinana_ads.connectors import x_ads

    data = {"access_token": "fake-x-at-should-not-appear", "refresh_token": "fake-x-rt-should-not-appear",
            "client_id": "fake-x-client-id", "expires_at": 1798003600, "scope": "ads.read offline.access"}
    data.update(over)
    f = tmp_path / "x_ads.json"
    f.write_text(json.dumps({k: v for k, v in data.items() if v is not None}), encoding="utf-8")
    f.chmod(0o600)
    monkeypatch.setenv(x_ads.ENV_CRED_FILE, str(f))
    monkeypatch.setenv(x_ads.ENV_ALLOWED, "fake1aa")
    return x_ads


def _x_fetch(url, headers):
    if url.endswith("/authenticated_user_access"):
        return 200, {}, json.dumps({"data": {"user_id": "1", "permissions": ["CAMPAIGN_ANALYST"]}}).encode()
    if "/funding_instruments" in url:
        return 200, {}, json.dumps({"data": [{"id": "fi1", "currency": "JPY"}], "next_cursor": None}).encode()
    return 200, {}, json.dumps({"data": {"id": "fake1aa", "name": "Fake account", "timezone": "Asia/Tokyo",
                                         "approval_status": "ACCEPTED", "deleted": False}}).encode()


def _x_client(x_ads, fetch=_x_fetch, token=None):
    return x_ads.make_client(fetch=fetch, sleep=lambda s: None, now=lambda: 1798000000.0, nonce=lambda: "n",
                             token_send=token or (lambda *a: (200, {}, json.dumps({"access_token": "fake-x-new-at",
                                                                                     "expires_in": 7200}).encode())))


@pytest.mark.parametrize("over", [{}, {"scope": "ads.read ads.write offline.access"}, {"scope": "tweet.read"},
                                  {"scope": None, "refresh_token": None}])
def test_Xの広告の_OAuth2のcheckの段と注記は_en_のとき英語(en, tmp_path, monkeypatch, over):
    x_ads = _x_env(tmp_path, monkeypatch, **over)
    out = i18n.localize(x_ads.check(client=_x_client(x_ads)), "check_connection")
    text = json.dumps(out, ensure_ascii=False).replace(str(tmp_path), "")  # 一時フォルダの名前にはテストの名前（日本語）が入る
    assert not JP(text), [x for x in text.split('"') if JP(x)][:5]
    assert "Scopes" in text and "Auth method" in text and "fake-x-at" not in text


def test_Xの広告の_OAuth1のcheckの注記と_鍵が無いときの直し方は_en_のとき英語(en, tmp_path, monkeypatch):
    x_ads = _x_env(tmp_path, monkeypatch, consumer_key="ck", consumer_secret="cs", access_token_secret="as")
    out = i18n.localize(x_ads.check(client=_x_client(x_ads)), "check_connection")
    text = json.dumps(out, ensure_ascii=False).replace(str(tmp_path), "")
    assert not JP(text) and "2027-01-31" in text and "no read-only tier" in text
    monkeypatch.delenv(x_ads.ENV_CRED_FILE)
    text = json.dumps(i18n.localize(x_ads.check(), "check_connection"), ensure_ascii=False).replace(str(tmp_path), "")
    assert not JP(text) and "Recommended: OAuth 2.0" in text and "OAuth 2.0 is recommended" in text


def test_Xの広告の_OAuth2の誤りの文は_en_のとき英語(en, tmp_path, monkeypatch):
    x_ads = _x_env(tmp_path, monkeypatch, expires_at=None)

    def f401(url, headers):
        return 401, {}, json.dumps({"errors": [{"code": "UNAUTHORIZED_ACCESS", "message": "Unauthorized"}]}).encode()

    def f403(url, headers):
        return 403, {}, json.dumps({"errors": [{"code": "FORBIDDEN", "message": "Forbidden"}]}).encode()

    msgs = []
    for fetch, token in ((f401, None), (f403, None),
                         (_x_fetch, lambda *a: (400, {}, json.dumps({"error": "invalid_grant", "error_description": "bad"}).encode())),
                         (_x_fetch, lambda *a: (401, {}, json.dumps({"error": "unauthorized_client"}).encode()))):
        if token:
            _x_env(tmp_path, monkeypatch, expires_at=1)
        else:
            _x_env(tmp_path, monkeypatch, expires_at=None)
        with pytest.raises(x_ads.XAdsError) as ei:
            _x_client(x_ads, fetch, token).get("/12/accounts/fake1aa")
        msgs.append(i18n.error_text(str(ei.value)))
    _x_env(tmp_path, monkeypatch, expires_at=1, refresh_token=None)
    with pytest.raises(x_ads.XAdsError) as ei:
        _x_client(x_ads).get("/12/accounts/fake1aa")
    msgs.append(i18n.error_text(str(ei.value)))
    for m in msgs:
        assert not JP(m) and "not translated" not in m and "fake-x" not in m, m
    assert msgs[0].startswith("X Ads API error (HTTP 401, UNAUTHORIZED_ACCESS)") and "2 hours" in msgs[0]
    assert msgs[2].startswith("Could not refresh the X token (HTTP 400, invalid_grant)") and "single-use" in msgs[2]


def test_Xの広告の文は_既定では日本語のまま(ja, tmp_path, monkeypatch):
    x_ads = _x_env(tmp_path, monkeypatch)
    out = i18n.localize(x_ads.check(client=_x_client(x_ads)), "check_connection")
    assert out["段"][2]["方式"] == "OAuth 2.0（Bearer）" and "鍵の側でも読むだけ" in " ".join(out["段"][2]["注記"])
