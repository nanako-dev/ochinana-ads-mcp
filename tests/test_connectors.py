"""媒体をつなぐ共通の口（connectors/base.py）。どの媒体も同じ守りで読むことを確かめる。"""
import inspect
import json
import os
import pkgutil
import re
from pathlib import Path

import pytest

import ochinana_ads
from ochinana_ads import connectors, meta, tools  # noqa: F401  meta を読むと登録簿に入る
from ochinana_ads.connectors import base

TOKEN = "fake-connector-token-should-not-appear-123"
PKG = Path(ochinana_ads.__file__).resolve().parent


def _sources():
    for f in sorted(PKG.rglob("*.py")):
        yield f, f.read_text(encoding="utf-8")


def test_外へ出る口は1つだけで_GETに固定されている():
    hits = [f.relative_to(PKG).as_posix() for f, s in _sources() if "urlopen(" in s]
    allowed = {"connectors/base.py", "lp.py", "intel.py", "client.py",  # lp は LP の取得・PageSpeed、intel はカードの読み込み
               "connectors/lineyahoo.py", "connectors/microsoft.py"}  # 読み取りも POST の仕様の 2 媒体。送る先は決まった URL だけ
    assert set(hits) <= allowed, hits
    src = inspect.getsource(base.http_get)
    assert 'method="GET"' in src


def test_媒体の口のコードに書き込みの呼び方が無い():
    for f, s in _sources():
        rel = f.relative_to(PKG).as_posix()
        if rel.startswith("connectors/") or rel == "meta.py":
            assert not re.search(r'method\s*=\s*["\'](POST|DELETE|PUT|PATCH)["\']', s), rel
            assert "requests.post" not in s and ".delete(" not in s, rel


def test_鍵をURLに付ける引数は断る(tmp_path, monkeypatch):
    f = tmp_path / "k"
    f.write_text(TOKEN)
    monkeypatch.setenv("X_TEST_KEY", str(f))
    c = base.GetClient("https://example.invalid", base.Secret("X_TEST_KEY", "試し", "作る"), fetch=lambda u, h: (200, {}, b"{}"))
    for k in ("access_token", "api_key", "key", "token"):
        with pytest.raises(ValueError, match="URL に付けない"):
            c.get("/v1/x", {k: "1"})


def test_鍵はヘッダーだけで送り_エラーの文から消す(tmp_path, monkeypatch):
    f = tmp_path / "k"
    f.write_text(TOKEN + "\n")
    os.chmod(f, 0o600)
    monkeypatch.setenv("X_TEST_KEY", str(f))
    seen = []

    def fetch(url, headers):
        seen.append((url, headers))
        return 401, {}, json.dumps({"error": {"message": f"bad token {TOKEN}"}}).encode()

    c = base.GetClient("https://example.invalid", base.Secret("X_TEST_KEY", "試し", "作る"),
                       explain=lambda e, st, tok: base.scrub(e["message"], tok), fetch=fetch)
    with pytest.raises(base.ConnectorError) as ei:
        c.get("/v1/x", {"a": "1"})
    assert TOKEN not in str(ei.value) and "[鍵]" in str(ei.value)
    assert TOKEN not in seen[0][0] and seen[0][1]["Authorization"] == f"Bearer {TOKEN}"


def test_鍵のファイルの形は3通りを読み_中身は状態に出さない(tmp_path, monkeypatch):
    s = base.Secret("X_TEST_KEY", "試し", "作る")
    f = tmp_path / "k"
    monkeypatch.setenv("X_TEST_KEY", str(f))
    for text in (TOKEN, f"MY_KEY={TOKEN}", json.dumps({"api_key": TOKEN})):
        f.write_text(text)
        assert s.read() == TOKEN
        assert TOKEN not in json.dumps(s.status(), ensure_ascii=False)
    monkeypatch.delenv("X_TEST_KEY")
    assert "X_TEST_KEY" in s.status()["直し方"] and not s.ready()


def test_許可リストは形をそろえ_無いIDは呼ぶ前に断る(monkeypatch):
    a = base.Allowlist("X_TEST_IDS", "試しの", lambda v: v.strip().replace("-", ""), "ochinana-ads-connect check --media x")
    monkeypatch.setenv("X_TEST_IDS", "111-222, 333")
    assert a.ids() == ("111222", "333") and a.require("111-222") == "111222"
    with pytest.raises(ValueError, match="許可リストに無い"):
        a.require("999")
    monkeypatch.setenv("X_TEST_IDS", "")
    with pytest.raises(ValueError, match="connect check --media x"):
        a.require("111222")


def test_登録した媒体は_check_connectionに同じ形で出る(monkeypatch):
    assert "meta" in base.REGISTRY
    for name in list(base.REGISTRY):
        c = base.REGISTRY[name]
        if c.secret:
            monkeypatch.delenv(c.secret.env, raising=False)
    monkeypatch.delenv("GOOGLE_ADS_CONFIGURATION_FILE_PATH", raising=False)
    out = tools.check_connection(run=lambda *a: [], accessible=lambda: [])
    for c in base.REGISTRY.values():
        part = out[c.label]
        assert "結論" in part and part["確かめの度合い"]
        assert TOKEN not in json.dumps(part, ensure_ascii=False)


def test_POSTは_GA4とSearchConsoleの読み取りの問い合わせの決まったURLだけ():
    """GA4 の runReport と Search Console の searchAnalytics.query は、Google の仕様で POST（読み取り）。
    POST を許すのはこの 2 つの URL の形だけで、ほかの媒体の口は GET だけ（2026-11-30 の判断。スコープは readonly）。"""
    from ochinana_ads.connectors import ga4, gsc

    assert len(ga4.POST_ROUTES) == 1 and "runReport" in ga4.POST_ROUTES[0]
    assert len(gsc.POST_ROUTES) == 1 and "searchAnalytics/query" in gsc.POST_ROUTES[0]
    for mod, bad in ((ga4, "https://analyticsadmin.googleapis.com/v1beta/properties/123456789"),
                     (gsc, "https://www.googleapis.com/webmasters/v3/sites/https%3A%2F%2Fexample.com%2F")):
        c = mod.make_client(send=lambda *a, **k: (_ for _ in ()).throw(AssertionError("送ってはいけない")))
        with pytest.raises(ValueError):
            c.query(bad, {})
    for f, s in _sources():
        rel = f.relative_to(PKG).as_posix()
        if rel.startswith("connectors/") and rel != "connectors/google_read.py":
            assert '"POST"' not in s or rel in ("connectors/ga4.py", "connectors/gsc.py",
                                                "connectors/lineyahoo.py", "connectors/microsoft.py"), rel
    assert ga4.SCOPE.endswith("analytics.readonly") and gsc.SCOPE.endswith("webmasters.readonly")  # 要求するのは readonly だけ


def test_LINEヤフーとMicrosoftのPOSTは_決まった読み取りの操作の数だけ():
    from ochinana_ads.connectors import lineyahoo, microsoft

    assert len(lineyahoo.POST_ROUTES) == 1 and len(lineyahoo.OPERATIONS) == 6
    assert [op for op in lineyahoo.OPERATIONS if op.endswith('/remove')] == ['ReportDefinitionService/remove']  # 消すのはレポートのジョブだけ
    assert all(not re.search(r"/(set|mutate|update)\b", op, re.I) for op in lineyahoo.OPERATIONS)
    assert all(op.startswith("ReportDefinitionService/") for op in lineyahoo.OPERATIONS if "remove" in op)
    assert microsoft.POST_ROUTES == (microsoft.ACCOUNTS_URL, microsoft.SUBMIT_URL, microsoft.POLL_URL)
