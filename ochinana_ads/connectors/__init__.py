"""媒体をつなぐ口（connectors）。共通の部品は base.py。媒体ごとのモジュールを読み込むと、登録簿に入る。"""
from .base import REGISTRY, Allowlist, Connector, ConnectorError, GetClient, Secret, check_all, register  # noqa: F401


def load_all() -> None:
    """媒体ごとの口を全部読み込む（読み込むと登録簿 REGISTRY に入る）。入っていない口は飛ばす。"""
    import importlib

    for name in ("ochinana_ads.meta", "ochinana_ads.connectors.ga4", "ochinana_ads.connectors.gsc",
                 "ochinana_ads.connectors.chatgpt", "ochinana_ads.connectors.lineyahoo", "ochinana_ads.connectors.microsoft",
                 "ochinana_ads.connectors.tiktok", "ochinana_ads.connectors.x_ads"):
        try:
            importlib.import_module(name)
        except ModuleNotFoundError as ex:
            if ex.name != name:  # 口そのものが無いときだけ飛ばす（中の読み込みの誤りは上げる）
                raise
