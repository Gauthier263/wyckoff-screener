"""OI Binance live via Coinalyze : parsing de la réponse, mapping symbole, repli sans clé.
Hors-ligne : on mocke `requests.get` et la lecture de clé (aucune vraie clé en test)."""
import pandas as pd
import pytest

from screener import data as D


class _FakeResp:
    def __init__(self, status, payload=None, headers=None):
        self.status_code = status
        self._payload = payload
        self.headers = headers or {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        pass


_HISTORY = [{
    "symbol": "BTCUSDT_PERP.A",
    "history": [
        {"t": 1_781_860_000, "o": 6.0e9, "h": 6.1e9, "l": 5.9e9, "c": 6.05e9},
        {"t": 1_781_860_300, "o": 6.05e9, "h": 6.2e9, "l": 6.0e9, "c": 6.15e9},
        {"t": 1_781_860_600, "o": 6.15e9, "h": 6.3e9, "l": 6.1e9, "c": 6.25e9},
    ],
}]


def test_symbol_mapping_binance_suffix():
    assert D._coinalyze_symbol("BTC/USDT") == "BTCUSDT_PERP.A"
    assert D._coinalyze_symbol("ETH/USDT", exch="A") == "ETHUSDT_PERP.A"


def test_series_and_ohlc_parsing(monkeypatch):
    monkeypatch.setattr(D, "_coinalyze_key", lambda: "FAKEKEY")
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: _FakeResp(200, _HISTORY))

    s = D.fetch_coinalyze_oi("BTC/USDT", "5m", limit=3)
    assert list(s.values) == [6.05e9, 6.15e9, 6.25e9]
    assert s.index.tz is not None                       # ts UTC

    o = D.fetch_coinalyze_oi("BTC/USDT", "5m", limit=3, ohlc=True)
    assert list(o.columns) == ["open", "high", "low", "close"]
    assert o["close"].iloc[-1] == 6.25e9 and o["high"].iloc[-1] == 6.3e9


def test_no_key_returns_none(monkeypatch):
    monkeypatch.setattr(D, "_coinalyze_key", lambda: None)
    assert D.fetch_coinalyze_oi("BTC/USDT", "5m") is None


def test_fetch_open_interest_binance_falls_back_to_okx_without_key(monkeypatch):
    # Pas de clé → la source 'binance' doit se replier sur l'agrégat OKX, pas planter.
    monkeypatch.setattr(D, "_coinalyze_key", lambda: None)
    called = {}

    def _fake_agg(symbol, tf, limit, source, start=None, end=None):
        called["source"] = source
        idx = pd.date_range("2026-06-19", periods=3, freq="5min", tz="UTC")
        return pd.Series([1.0, 2.0, 3.0], index=idx)

    monkeypatch.setattr(D, "_aggregate_oi", _fake_agg)
    out = D.fetch_open_interest("BTC/USDT", "5m", limit=3, source="binance")
    assert out is not None and called["source"] == "okx"   # repli effectif
    assert list(out["oi"].values) == [1.0, 2.0, 3.0]


def test_funding_long_short_liquidations_parsing(monkeypatch):
    """Métriques tierces (funding / ratio L/S / liquidations) — départagent longs vs shorts."""
    fund = [{"t": 1_781_860_000, "c": 0.0066}, {"t": 1_781_860_900, "c": -0.002}]
    lsr = [{"t": 1_781_860_000, "r": 1.61, "l": 61.7}, {"t": 1_781_860_900, "r": 1.56, "l": 60.9}]
    liq = [{"t": 1_781_860_000, "l": 5.0, "s": 0.0}, {"t": 1_781_860_900, "l": 0.0, "s": 104.0}]
    table = {"funding-rate-history": fund, "long-short-ratio-history": lsr, "liquidation-history": liq}
    monkeypatch.setattr(D, "_coinalyze_history",
                        lambda path, *a, **k: table.get(path))

    f = D.fetch_funding_rate("BTC/USDT", "15m")
    assert list(f.values) == [0.0066, -0.002]                       # positif puis négatif

    r = D.fetch_long_short_ratio("BTC/USDT", "15m")
    assert list(r["ratio"].values) == [1.61, 1.56]                  # ratio qui baisse = shorts entrent
    assert list(r["pct_long"].values) == [61.7, 60.9]

    q = D.fetch_liquidations("BTC/USDT", "15m")
    assert list(q["long_liq"].values) == [5.0, 0.0]
    assert list(q["short_liq"].values) == [0.0, 104.0]


def test_metrics_none_without_key(monkeypatch):
    monkeypatch.setattr(D, "_coinalyze_key", lambda: None)
    assert D.fetch_funding_rate("BTC/USDT") is None
    assert D.fetch_long_short_ratio("BTC/USDT") is None
    assert D.fetch_liquidations("BTC/USDT") is None


def test_rate_limit_retry_then_success(monkeypatch):
    monkeypatch.setattr(D, "_coinalyze_key", lambda: "FAKEKEY")
    monkeypatch.setattr(D.time, "sleep", lambda *_: None)   # pas d'attente réelle
    seq = [_FakeResp(429, headers={"Retry-After": "0"}), _FakeResp(200, _HISTORY)]
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: seq.pop(0))
    s = D.fetch_coinalyze_oi("BTC/USDT", "5m", limit=3)
    assert s is not None and len(s) == 3                   # a réessayé après le 429


def _no_key_sources(monkeypatch, tmp_path):
    for v in ("COINALYZE_API_KEY", "HTTPS_PROXY", "https_proxy"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setattr(D, "CACHE_DIR", str(tmp_path))


def test_key_none_without_env_file_or_proxy(monkeypatch, tmp_path):
    _no_key_sources(monkeypatch, tmp_path)
    assert D._coinalyze_key() is None


def test_key_placeholder_when_proxy_injects(monkeypatch, tmp_path):
    _no_key_sources(monkeypatch, tmp_path)
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
    assert D._coinalyze_key() == D._COINALYZE_PROXY_PLACEHOLDER


def test_key_priority_env_then_file_over_proxy(monkeypatch, tmp_path):
    _no_key_sources(monkeypatch, tmp_path)
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
    (tmp_path / "coinalyze_key").write_text("FILEKEY\n")
    assert D._coinalyze_key() == "FILEKEY"
    monkeypatch.setenv("COINALYZE_API_KEY", "ENVKEY")
    assert D._coinalyze_key() == "ENVKEY"


def test_2h_maps_to_native_coinalyze_interval():
    # avant : 2h absent des tables -> intervalle 5min et resample 1h (OI 2h faux/tronqué)
    assert D._COINALYZE_INTERVAL["2h"] == "2hour"
    assert D._TF_MIN["2h"] == 120
    assert D._TF_FREQ["2h"] == "2h"


def test_perp_taker_delta_parsing(monkeypatch):
    # delta perp = taker_buy − taker_sell = 2·bv − v ; une barre sans `bv` est ignorée.
    payload = [{"symbol": "BTCUSDT_PERP.A", "history": [
        {"t": 1_781_860_000, "o": 1, "h": 1, "l": 1, "c": 1, "v": 100.0, "bv": 70.0},
        {"t": 1_781_863_600, "o": 1, "h": 1, "l": 1, "c": 1, "v": 50.0, "bv": 10.0},
        {"t": 1_781_867_200, "o": 1, "h": 1, "l": 1, "c": 1, "v": 10.0},
    ]}]
    monkeypatch.setattr(D, "_coinalyze_key", lambda: "FAKEKEY")
    seen = {}
    import requests

    def fake_get(url, *a, **k):
        seen["url"] = url
        return _FakeResp(200, payload)
    monkeypatch.setattr(requests, "get", fake_get)

    s = D.fetch_perp_taker_delta("BTC/USDT", "1h", limit=3)
    assert seen["url"].endswith("/ohlcv-history")
    assert list(s.values) == [40.0, -30.0]
    assert s.index.tz is not None and s.name == "delta_perp"


def test_perp_taker_delta_no_key(monkeypatch):
    monkeypatch.setattr(D, "_coinalyze_key", lambda: None)
    assert D.fetch_perp_taker_delta("BTC/USDT", "1h") is None


def test_coinalyze_symbol_par_bourse():
    """Bybit ne met pas le suffixe `_PERP` : sans cette distinction, toute requête Bybit
    revenait vide en silence, et l'on croyait la bourse non couverte."""
    from screener.data import _coinalyze_symbol
    assert _coinalyze_symbol("BTC/USDT", "A") == "BTCUSDT_PERP.A"   # Binance
    assert _coinalyze_symbol("BTC/USDT", "6") == "BTCUSDT.6"        # Bybit
    assert _coinalyze_symbol("BTC/USDT", "3") == "BTCUSDT_PERP.3"   # OKX
    assert _coinalyze_symbol("ETH/USDT", "6") == "ETHUSDT.6"


def test_coinalyze_tf_falls_back_on_unsupported():
    """Coinalyze n'a pas de 8h : la demande doit basculer sur une TF explicite (1h),
    pas sur le 15 min silencieux des tables par défaut."""
    from screener.data import coinalyze_tf
    assert coinalyze_tf("1h") == "1h" and coinalyze_tf("4h") == "4h"
    assert coinalyze_tf("8h") == "1h"
    assert coinalyze_tf("3d") == "1h" and coinalyze_tf("8h", "15m") == "15m"
