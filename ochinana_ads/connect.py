"""つなぐための小さな道具（本人が自分の端末で動かす。AI の道具ではない）。

    uv run ochinana-ads-connect token --client-secret ~/Downloads/client_secret_XXXX.json --out ~/.config/ochinana-ads/google-ads.yaml
    uv run ochinana-ads-connect check

- token: ブラウザで本人が許可し、受け取ったリフレッシュトークンを認証ファイルに書く。値は画面に出さない。
  ファイルは本人だけが読める権限（600）で作り、この道具のフォルダの中には置かせない。
- check --media meta: Meta 広告のトークン（META_ADS_TOKEN_FILE）で読める広告アカウントを一覧にし、
  選んだ ID から許可リストの 1 行（ADS_ALLOWED_META_ACCOUNT_IDS=…）を作る。鍵のファイルが無いときは、用意するものを出す。
- check: このログインで読めるアカウント（直接のものと、マネージャーの配下）を一覧にし、
  選んだ ID から許可リストの 1 行（ADS_ALLOWED_CUSTOMER_IDS=…）を作る。
  一覧には勤務先や取引先のアカウントが混じることがあるので、端末にだけ出す（AI に貼らない）。

広告アカウントは読むだけ。変える呼び出しは無い。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Callable, List, Optional

from .config import ENV_CREDENTIALS_PATH
from .i18n import t  # ADS_LANG=en のときは英語の文を出す（既定は日本語のまま）

SCOPE = "https://www.googleapis.com/auth/adwords"
ROOT = Path(__file__).resolve().parent.parent
ENV_ALLOWED = "ADS_ALLOWED_CUSTOMER_IDS"


class ConnectError(RuntimeError):
    pass


# ---------------- token ----------------

def read_client_secret(path: Path) -> dict:
    """Google Cloud で落とした OAuth クライアントの JSON から、種類と ID・秘密を取る（値は返すだけで表示しない）。"""
    try:
        data = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConnectError(t(f"OAuth クライアントの JSON が見つからない: {path}", f"OAuth client JSON not found: {path}"))
    except ValueError:
        raise ConnectError(t("OAuth クライアントの JSON が読めない（Google Cloud の「認証情報」から落としたファイルを指す）",
                             "Cannot read the OAuth client JSON (point to the file downloaded from Credentials in Google Cloud)"))
    kind = "installed" if "installed" in data else ("web" if "web" in data else "")
    if not kind:
        raise ConnectError(t("OAuth クライアントの JSON の形が違う（installed か web の項目が無い）。"
                             "Google Cloud の「認証情報」で、種類「デスクトップ アプリ」の OAuth クライアントを作って落とす",
                             "The OAuth client JSON has the wrong shape (no installed or web entry). In Google Cloud > Credentials, "
                             "create an OAuth client of type \"Desktop app\" and download it"))
    body = data[kind]
    if not body.get("client_id") or not body.get("client_secret"):
        raise ConnectError(t("OAuth クライアントの JSON に client_id か client_secret が無い",
                             "The OAuth client JSON has no client_id or client_secret"))
    return {"kind": kind, "client_id": body["client_id"], "client_secret": body["client_secret"], "raw": data}


def check_out_path(out: Path, force: bool = False) -> Path:
    out = Path(out).expanduser().resolve()
    if out == ROOT or ROOT in out.parents:
        raise ConnectError(t(f"認証ファイルを、この道具のフォルダ（{ROOT}）の中には置かない。"
                             "誤って公開しないよう、外の場所（例: ~/.config/ochinana-ads/google-ads.yaml）を指す",
                             f"Do not put the credentials file inside this tool's folder ({ROOT}). So it is not published by "
                             "mistake, point to a place outside it (e.g. ~/.config/ochinana-ads/google-ads.yaml)"))
    if out.exists() and not force:
        raise ConnectError(t(f"{out} はもうある。上書きするなら --force を付ける", f"{out} already exists. Add --force to overwrite it"))
    return out


def config_text(client_id: str, client_secret: str, refresh_token: str, login_customer_id: str = "") -> str:
    q = json.dumps  # YAML の二重引用符の文字列として書く
    lines = [
        t("# ochinana-ads-connect token が作った Google 広告 API の認証ファイル。チャットに貼らない・リポジトリに入れない。",
          "# Google Ads API credentials file created by ochinana-ads-connect token. Do not paste it into chats or commit it."),
        t("# 開発者トークンは 2026-09-09 に廃止されたので書かない。",
          "# Developer tokens were retired on 2026-09-09, so none is written."),
        f"client_id: {q(client_id)}",
        f"client_secret: {q(client_secret)}",
        f"refresh_token: {q(refresh_token)}",
    ]
    if login_customer_id:
        lines.append(f"login_customer_id: {q(normalize_id(login_customer_id))}")
    else:
        lines.append(t("# マネージャー（MCC）経由で読むときだけ、マネージャーの 10 桁を書く",
                       "# Only when reading through a manager (MCC) account, write the manager's 10 digits"))
        lines.append('# login_customer_id: "1234567890"')
    lines.append("use_proto_plus: true")
    return "\n".join(lines) + "\n"


def write_private(out: Path, text: str) -> None:
    """本人だけが読める権限（600）で書く。置き換えるときも、いったん別名で書いてから入れ替える。"""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    if tmp.exists():
        tmp.unlink()
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, out)
    os.chmod(out, 0o600)


def normalize_id(cid: str) -> str:
    s = str(cid).replace("-", "").strip()
    if not (s.isdigit() and len(s) == 10):
        raise ConnectError(t(f"アカウントの ID は 10 桁の数字（ハイフンは有っても無くてもよい）: {cid!r}",
                             f"The account ID is 10 digits (hyphens optional): {cid!r}"))
    return s


def get_refresh_token(secret: dict) -> str:
    """本人のブラウザで許可を受ける（手元の 127.0.0.1 で受け取る）。"""
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_config(secret["raw"], scopes=[SCOPE])
    creds = flow.run_local_server(
        host="127.0.0.1", port=0 if secret["kind"] == "installed" else 8080, open_browser=True,
        access_type="offline", prompt="consent",
        authorization_prompt_message=t("ブラウザで Google のログインと許可の画面を開きます。開かないときは、次の URL を開いてください:\n{url}\n",
                                       "Opening the Google sign-in and consent screen in your browser. If it does not open, open this URL:\n{url}\n"),
        success_message=t("許可を受け取りました。このタブを閉じて、端末に戻ってください。",
                          "Authorization received. Close this tab and go back to the terminal."),
    )
    if not getattr(creds, "refresh_token", None):
        raise ConnectError(t("リフレッシュトークンが返らなかった。Google アカウントの「サードパーティのアクセス」でこのアプリの許可を外してから、もう一度動かす",
                             "No refresh token was returned. Remove this app's access under Third-party access in your Google "
                             "Account, then run it again"))
    return creds.refresh_token


def cmd_token(args, fetch: Optional[Callable[[dict], str]] = None) -> Path:
    secret = read_client_secret(Path(args.client_secret))
    out = check_out_path(Path(args.out), args.force)
    if secret["kind"] == "web":
        print(t("注意: この OAuth クライアントは「ウェブ アプリケーション」です。承認済みのリダイレクト URI に "
                "http://127.0.0.1:8080/ を足してから続けてください（「デスクトップ アプリ」なら設定は要りません）。",
                "Note: this OAuth client is a \"Web application\". Add http://127.0.0.1:8080/ to its authorized redirect URIs "
                "before continuing (a \"Desktop app\" client needs no setting)."))
    token = (fetch or get_refresh_token)(secret)
    write_private(out, config_text(secret["client_id"], secret["client_secret"], token, args.login_customer_id or ""))
    print(t(f"\n認証ファイルを書きました（中身は表示しません）: {out}", f"\nWrote the credentials file (contents not shown): {out}"))
    print(t("次にすること:", "Next steps:"))
    print(t(f"  1. AI のアプリの設定で、環境変数 {ENV_CREDENTIALS_PATH} に上の場所を入れる",
            f"  1. In the AI app's settings, put the path above in the environment variable {ENV_CREDENTIALS_PATH}"))
    print(t(f"  2. 読むアカウントを選ぶ: {ENV_CREDENTIALS_PATH}={out} uv run ochinana-ads-connect check",
            f"  2. Choose the accounts to read: {ENV_CREDENTIALS_PATH}={out} uv run ochinana-ads-connect check"))
    print(t("OAuth の同意画面が「テスト中」のままだと、7 日でこの認証が切れます。続けて使うなら「本番」にしてください。",
            "If the OAuth consent screen stays in \"Testing\", this authorization expires in 7 days. To keep using it, "
            "switch it to \"In production\"."))
    return out


# ---------------- check ----------------

ACCOUNT_Q = ("SELECT customer.id, customer.descriptive_name, customer.manager, customer.currency_code, "
             "customer.time_zone, customer.test_account FROM customer LIMIT 1")
CHILD_Q = ("SELECT customer_client.id, customer_client.descriptive_name, customer_client.manager, "
           "customer_client.level, customer_client.currency_code, customer_client.test_account, customer_client.status "
           "FROM customer_client WHERE customer_client.level >= 1")


def _rows(client, cid: str, query: str, login: str) -> list:
    client.login_customer_id = login
    svc = client.get_service("GoogleAdsService")
    return [r for batch in svc.search_stream(customer_id=cid, query=query) for r in batch.results]


def discover(client) -> List[dict]:
    """読めるアカウントを、直接のものとマネージャーの配下に分けて並べる（読むだけ）。"""
    from .client import accessible_customer_ids, explain_api_error

    keep = getattr(client, "login_customer_id", None)
    out: List[dict] = []
    seen = set()
    try:
        for cid in accessible_customer_ids(client):
            try:
                c = _rows(client, cid, ACCOUNT_Q, cid)[0].customer
            except Exception as ex:
                out.append({"ID": cid, "名前": t("（読めない）", "(cannot read)"), "種類": "?", "経路": t("直接", "direct"), "通貨": "",
                            "理由": explain_api_error(ex)})
                seen.add(cid)
                continue
            kind = _kind_label(c.manager, c.test_account)
            out.append({"ID": cid, "名前": c.descriptive_name, "種類": kind, "経路": t("直接", "direct"), "通貨": c.currency_code})
            seen.add(cid)
            if not c.manager:
                continue
            try:
                kids = _rows(client, cid, CHILD_Q, cid)
            except Exception as ex:
                out[-1]["理由"] = t("配下を読めなかった: ", "could not read the accounts under it: ") + explain_api_error(ex)
                continue
            for r in kids:
                k = r.customer_client
                kid = str(k.id)
                if kid in seen:
                    continue
                seen.add(kid)
                status = getattr(k.status, "name", str(k.status))
                kind = _kind_label(k.manager, k.test_account)
                out.append({"ID": kid, "名前": k.descriptive_name, "種類": kind, "経路": t(f"{cid} の配下", f"under {cid}"),
                            "通貨": k.currency_code, "via": cid, **({"状態": status} if status != "ENABLED" else {})})
    finally:
        client.login_customer_id = keep
    return out


MANAGER = "マネージャー"


def _kind_label(manager: bool, test: bool) -> str:
    if manager:
        return t(MANAGER, "manager")
    return t("テスト用", "test") if test else t("通常", "standard")


def allow_line(picked: List[dict]) -> dict:
    ids = [p["ID"] for p in picked]
    vias = sorted({p["via"] for p in picked if p.get("via")})
    notes = []
    if any(p["種類"] in (MANAGER, "manager") for p in picked):
        notes.append(t("マネージャーのアカウントには実績が無い。配下の通常のアカウントを選ぶ",
                       "Manager accounts have no performance. Choose standard accounts under it"))
    if len(vias) == 1:
        notes.append(t(f"マネージャー経由のアカウントがあるので、認証ファイルに login_customer_id: \"{vias[0]}\" を書く",
                       f"Some accounts are read through a manager, so write login_customer_id: \"{vias[0]}\" in the credentials file"))
    elif len(vias) > 1:
        notes.append(t("違うマネージャーの配下を混ぜて選んだ。1 つの認証ファイルの login_customer_id は 1 つだけなので、マネージャーごとに分ける",
                       "You mixed accounts under different managers. One credentials file has only one login_customer_id, "
                       "so split them per manager"))
    if any(p.get("via") for p in picked) and any(not p.get("via") for p in picked):
        notes.append(t("直接のアカウントとマネージャー経由のアカウントを混ぜた。login_customer_id を書くと、直接のアカウントが読めなくなることがある",
                       "You mixed direct accounts and accounts read through a manager. Writing login_customer_id can make the "
                       "direct accounts unreadable"))
    return {"line": f"{ENV_ALLOWED}={','.join(ids)}", "notes": notes}


META_SETUP = (
    "Meta 広告を読むための用意（本人が行う。AI に鍵を渡さない）:\n"
    "  1. Meta のビジネスポートフォリオ（ビジネス設定）を作り、広告アカウントを入れる\n"
    "  2. developers.facebook.com でアプリを作る（種類はビジネス）。Marketing API を足す\n"
    "  3. ビジネス設定 → システムユーザーを作り、広告アカウントを割り当てる。スイッチは「パフォーマンスを確認」だけにすると、\n"
    "     トークンに書き込みの権限が付いていても広告を変えられない（二重の守り）\n"
    "  4. そのシステムユーザーでトークンを作る。アプリによっては ads_management と ads_read が外せない。\n"
    "     ads_read だけにできるなら、そうする（道具は GET だけで、広告を変える呼び出しは持たない）\n"
    "  5. トークンを 1 行だけ書いたファイルを、この道具のフォルダの外（例 ~/.config/ochinana-ads/meta-ads-token）に置き、chmod 600 にする\n"
    "  6. AI のアプリの設定（環境変数）に META_ADS_TOKEN_FILE=そのファイルの場所 を足す\n"
    "  7. もう一度 `ochinana-ads-connect check --media meta` を動かし、読む広告アカウントを選ぶ"
)


META_SETUP_EN = (
    "Getting ready to read Meta Ads (you do this yourself; do not give the key to the AI):\n"
    "  1. Create a Meta business portfolio (Business settings) and add the ad account\n"
    "  2. Create an app at developers.facebook.com (type: Business) and add the Marketing API\n"
    "  3. Business settings -> create a system user and assign the ad account. If you turn on only \"View performance\",\n"
    "     the ads cannot be changed even if the token has write permissions (a second safeguard)\n"
    "  4. Create a token for that system user. Some apps cannot drop ads_management and ads_read.\n"
    "     If you can use ads_read only, do so (the tool only sends GET and has no calls that change ads)\n"
    "  5. Put a file containing only the token on one line outside this tool's folder (e.g. ~/.config/ochinana-ads/meta-ads-token) and chmod 600 it\n"
    "  6. Add META_ADS_TOKEN_FILE=<path to that file> to the AI app's settings (environment variables)\n"
    "  7. Run `ochinana-ads-connect check --media meta` again and choose the ad accounts to read"
)


SETUP_TEXT = {"meta": META_SETUP}
SETUP_TEXT_EN = {"meta": META_SETUP_EN}


def cmd_check_media(args, client=None, ask: Callable[[str], str] = input) -> Optional[dict]:
    """Google 以外の媒体（登録簿の Connector）の一覧を端末に出し、選んだ ID から許可リストの 1 行を作る。"""
    from .connectors import load_all
    from .connectors.base import REGISTRY, ConnectorError

    load_all()

    name = getattr(args, "media", "")
    c = REGISTRY.get(name)
    if c is None or c.discover is None:
        raise ConnectError(t(f"--media {name!r} は、端末の一覧に対応していない", f"--media {name!r} does not support the terminal list"))
    if not getattr(args, "allow_pipe", False) and not sys.stdout.isatty():
        raise ConnectError(t("check は、本人が自分の端末で動かすためのもの。端末で直接動かす",
                             "check is meant to be run by you in your own terminal. Run it directly in a terminal"))
    st = c.secret.status() if c.secret else {"ファイル": "ある"}
    if st.get("ファイル") != "ある":
        print(t(SETUP_TEXT.get(name) or f"{c.label}を読むための用意: {c.setup}",
                SETUP_TEXT_EN.get(name) or _en(f"{c.label}を読むための用意: {c.setup}")))
        print(t(f"\nいまの状態: {st.get('直し方', '')}", f"\nCurrent status: {_en(st.get('直し方', ''))}"))
        return None
    for w in st.get("注意", []):
        print(t("注意: ", "Note: ") + _en(w))
    try:
        rows = c.discover(client)
    except ConnectorError as ex:
        raise ConnectError(str(ex)) from None
    print(t(f"この鍵で読める{c.label}のアカウント（この一覧は AI に貼らないでください）:\n",
            f"{_en(c.label)} accounts readable with this key (do not paste this list into the AI):\n"))
    for i, r in enumerate(rows, 1):
        extra = f"  ※{r['状態']}" if r.get("状態") and r["状態"] != "有効" else ""
        shown = r.get("表示 ID") or r["ID"]
        cur = f"  [{r['通貨']}]" if r.get("通貨") and r["通貨"] != "-" else ""
        print(f"  {i:>2}. {shown}  {r.get('名前', '')}{cur}{extra}")
    if not rows:
        print(t("  （無い）この鍵に割り当てられたアカウントが無い。", "  (none) No accounts are assigned to this key."))
        return None
    raw = ask(PICK_PROMPT()).strip()
    if not raw:
        return None
    picked = []
    for x in raw.replace("、", ",").split(","):
        x = x.strip()
        if not x:
            continue
        if not x.isdigit() or not 1 <= int(x) <= len(rows):
            raise ConnectError(t(f"番号 {x!r} は一覧に無い", f"Number {x!r} is not in the list"))
        picked.append(rows[int(x) - 1])
    line = f"{c.allowlist.env}=" + ",".join(dict.fromkeys(r["ID"] for r in picked))
    notes = [t(f"{r.get('表示 ID') or r['ID']} の通貨は {r['通貨']}。金額はその通貨のまま返す",
               f"The currency of {r.get('表示 ID') or r['ID']} is {r['通貨']}. Amounts are returned in that currency")
             for r in picked if r.get("通貨") and r["通貨"] != "JPY"]
    _print_line(line, notes)
    return {"line": line, "notes": notes}


def PICK_PROMPT() -> str:
    return t("\nAI に読ませるアカウントの番号を、カンマ区切りで入れてください（何もせず Enter で終わり）: ",
             "\nEnter the numbers of the accounts the AI may read, comma-separated (press Enter alone to finish): ")


def _print_line(line: str, notes: List[str]) -> None:
    print(t("\nAI のアプリの設定（環境変数）に、次の 1 行を足してください:\n",
            "\nAdd this one line to the AI app's settings (environment variables):\n"))
    print("  " + line)
    for n in notes:
        print(t("  注意: ", "  Note: ") + n)
    print(t("\n足したら AI のアプリを起動し直し、AI に「check_connection で確かめて」と頼むと、つながったかが分かります。",
            "\nThen restart the AI app and ask the AI to \"check with check_connection\" to see whether it connected."))


def _en(s: str) -> str:
    """媒体の部品が持つ日本語の文を、en のときに英語にする（訳せなければ元のまま）。"""
    from .i18n import is_en, text

    return text(s)[0] if is_en() else s


cmd_check_meta = cmd_check_media


def cmd_check(args, client=None, ask: Callable[[str], str] = input) -> Optional[dict]:
    if getattr(args, "media", "google") != "google":
        return cmd_check_media(args, client, ask)
    if not getattr(args, "allow_pipe", False) and not sys.stdout.isatty():
        raise ConnectError(t("check は、本人が自分の端末で動かすためのもの（一覧に勤務先や取引先のアカウントが混じることがあるので、"
                             "AI や別のプログラムの出力には出さない）。端末で直接動かす",
                             "check is meant to be run by you in your own terminal (the list can include your employer's or "
                             "clients' accounts, so it is not printed to the AI or other programs). Run it directly in a terminal"))
    if client is None:
        from .client import load_client

        client = load_client()
    rows = discover(client)
    print(t("このログインで読めるアカウント（この一覧は AI に貼らないでください）:\n",
            "Accounts readable with this login (do not paste this list into the AI):\n"))
    for i, r in enumerate(rows, 1):
        extra = f"  ※{r['状態']}" if r.get("状態") else ""
        extra += f"  ※{r['理由']}" if r.get("理由") else ""
        print(f"  {i:>2}. {r['ID'][:3]}-{r['ID'][3:6]}-{r['ID'][6:]}  {r['名前']}  [{r['種類']} / {r['経路']} / {r['通貨']}]{extra}")
    if not rows:
        print(t("  （無い）このログインの Google アカウントが、どの広告アカウントにも足されていない。",
                "  (none) This Google login has not been added to any ad account."))
        return None
    raw = ask(PICK_PROMPT()).strip()
    if not raw:
        return None
    picked = []
    for x in raw.replace("、", ",").split(","):
        x = x.strip()
        if not x:
            continue
        if not x.isdigit() or not 1 <= int(x) <= len(rows):
            raise ConnectError(t(f"番号 {x!r} は一覧に無い", f"Number {x!r} is not in the list"))
        picked.append(rows[int(x) - 1])
    res = allow_line(picked)
    _print_line(res["line"], res["notes"])
    return res


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="ochinana-ads-connect", description=t(
        "Google 広告 API と Meta の広告 API につなぐための小さな道具（本人が端末で動かす）",
        "A small tool to connect to the Google Ads API and other ad APIs (run it yourself in a terminal)"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    tk = sub.add_parser("token", help=t("ブラウザで許可して、認証ファイルを作る", "authorize in the browser and create the credentials file"))
    tk.add_argument("--client-secret", required=True, help=t("Google Cloud で落とした OAuth クライアントの JSON",
                                                             "OAuth client JSON downloaded from Google Cloud"))
    tk.add_argument("--out", required=True, help=t("書く認証ファイルの場所（この道具のフォルダの外）",
                                                   "where to write the credentials file (outside this tool's folder)"))
    tk.add_argument("--login-customer-id", default="", help=t("マネージャー経由で読むときの、マネージャーの 10 桁",
                                                              "the manager's 10 digits when reading through a manager account"))
    tk.add_argument("--force", action="store_true", help=t("同じ名前のファイルがあっても上書きする", "overwrite an existing file"))
    c = sub.add_parser("check", help=t("読めるアカウントを一覧にし、許可リストの 1 行を作る",
                                       "list readable accounts and build the allowlist line"))
    from .connectors import load_all
    from .connectors.base import REGISTRY

    load_all()
    media = ("google",) + tuple(n for n, x in REGISTRY.items() if x.discover)
    c.add_argument("--media", choices=media, default="google", help=t("どの媒体を確かめるか（既定は google）",
                                                                       "which media to check (default google)"))
    args = ap.parse_args(argv)
    try:
        if args.cmd == "token":
            cmd_token(args)
        else:
            cmd_check(args)
    except ConnectError as ex:
        print(t(f"止めました: {ex}", f"Stopped: {_en(str(ex))}"), file=sys.stderr)
        return 2
    except Exception as ex:  # 認証の値やトレースは出さない
        from .client import SetupError, explain_api_error, explain_auth_error

        if isinstance(ex, SetupError):
            msg = _en(str(ex))
        elif getattr(ex, "failure", None) is not None:
            msg = _en(explain_api_error(ex))
        elif type(ex).__module__.startswith("google.auth"):
            msg = _en(explain_auth_error(ex))
        else:
            msg = t(f"止めました（{type(ex).__name__}）", f"Stopped ({type(ex).__name__})")
        print(msg, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
