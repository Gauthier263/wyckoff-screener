"""
data.py — Couche données : récupération OHLCV via ccxt, cache disque, construction
de l'univers (top paires USDT par volume). Aucune clé API requise pour l'OHLCV public.
"""
from __future__ import annotations

import os
import time

import pandas as pd

CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".cache")


def get_exchange(name: str = "binance"):
    import ccxt  # import paresseux : pas requis pour les tests hors-ligne

    klass = getattr(ccxt, name)
    opts = {"enableRateLimit": True}
    if name == "binance":
        # Le screener ne lit que des données publiques (OHLCV/tickers, jamais d'ordre) :
        # on limite aux marchés spot pour éviter les endpoints futures (fapi, parfois
        # géo-bloqués) qui n'apportent rien ici.
        opts["options"] = {"fetchMarkets": ["spot"]}
    ex = klass(opts)
    # ccxt met la session requests en trust_env=False : elle ignore alors HTTPS_PROXY /
    # REQUESTS_CA_BUNDLE. On réactive trust_env pour que le screener fonctionne derrière un
    # proxy d'entreprise / une CA d'inspection TLS (jamais de désactivation de la vérif).
    try:
        ex.session.trust_env = True
    except Exception:
        pass
    if name == "binance":
        # Route les endpoints publics vers le miroir officiel data-only de Binance :
        # mêmes données et mêmes volumes, sans clé API, et non géo-restreint —
        # api.binance.com renvoie 451 dans certaines régions (ex. cet environnement).
        # Surchargeable via BINANCE_PUBLIC_URL si le miroir est indisponible.
        ex.urls["api"]["public"] = os.environ.get(
            "BINANCE_PUBLIC_URL", "https://data-api.binance.vision/api/v3"
        )
    ex.load_markets()
    return ex


def build_universe(ex, quote: str = "USDT", top_n: int = 60,
                   exclude: tuple[str, ...] = ("UP", "DOWN", "BULL", "BEAR")) -> list[str]:
    """Retourne les `top_n` symboles spot {BASE}/{quote} les plus échangés."""
    tickers = ex.fetch_tickers()
    rows = []
    for sym, t in tickers.items():
        if not sym.endswith(f"/{quote}"):
            continue
        base = sym.split("/")[0]
        if any(tag in base for tag in exclude):  # exclut les tokens à effet de levier
            continue
        qv = t.get("quoteVolume") or 0
        rows.append((sym, qv))
    rows.sort(key=lambda r: r[1], reverse=True)
    return [s for s, _ in rows[:top_n]]


def fetch_ohlcv(ex, symbol: str, timeframe: str = "1h", limit: int = 300,
                use_cache: bool = True, max_age_s: int = 1800) -> pd.DataFrame:
    os.makedirs(CACHE_DIR, exist_ok=True)
    safe = symbol.replace("/", "_")
    path = os.path.join(CACHE_DIR, f"{ex.id}_{safe}_{timeframe}.parquet")

    if use_cache and os.path.exists(path) and (time.time() - os.path.getmtime(path)) < max_age_s:
        return pd.read_parquet(path)

    raw = ex.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
    df = pd.DataFrame(raw, columns=["ts", "open", "high", "low", "close", "volume"])
    df["ts"] = pd.to_datetime(df["ts"], unit="ms", utc=True)
    df = df.set_index("ts")
    if use_cache:
        try:
            df.to_parquet(path)
        except Exception:
            pass  # parquet optionnel ; le screener fonctionne sans cache disque
    return df


def fetch_taker_delta(symbol: str = "BTC/USDT", timeframe: str = "1h",
                      limit: int = 300, ex=None) -> "pd.Series | None":
    """Delta agressif par barre (taker_buy − taker_sell), en **coin**, pour le CVD/absorption.

    Source : klines Binance (`publicGetKlines`, col 9 = taker_buy_base_volume) via le miroir
    `data-api.binance.vision` (le perp `fapi` est 451-bloqué → CVD spot, proxy du flux). Index
    ts **UTC réel** (mêmes open times que `fetch_ohlcv` : appliquer le même décalage d'affichage
    qu'au prix). Renvoie `None` si indisponible.
    """
    ex = ex or get_exchange("binance")
    sym = symbol.replace("/", "").split(":")[0]
    try:
        raw = ex.publicGetKlines({"symbol": sym, "interval": timeframe, "limit": limit})
    except Exception:
        return None
    if not raw:
        return None
    idx = pd.to_datetime([int(r[0]) for r in raw], unit="ms", utc=True)
    vol = pd.Series([float(r[5]) for r in raw], index=idx, dtype=float)
    tbuy = pd.Series([float(r[9]) for r in raw], index=idx, dtype=float)
    delta = tbuy - (vol - tbuy)          # taker_buy − taker_sell
    delta.name = "delta"
    return delta


# Venues d'OI atteignables (Binance fapi / Bybit géo-bloqués ; Gate retiré → OKX seul).
OI_VENUES = ("okx",)

# Minutes par timeframe (planification des limites de téléchargement / du resampling).
_TF_MIN = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60, "2h": 120, "4h": 240,
           "6h": 360, "12h": 720, "1d": 1440}

# TF réellement acceptées par chaque venue pour l'**historique d'OI**. OKX ne sert que
# 5m/1h/1d : demander 15m/30m lève une erreur côté ccxt → la venue était jusqu'ici
# *silencieusement exclue* de l'agrégat (bug). On rabat ces TF sur une base 5 min puis
# on resample (fix #1). Les venues absentes de la table tentent directement le TF demandé.
_VENUE_OI_TF = {"okx": {"5m", "1h", "1d"}}


def _archive_days(now, days=4, start=None, end=None, cap=400) -> list:
    """Liste des dates 'YYYY-MM-DD' à récupérer (jours *passés* uniquement, ≤ veille).

    Mode intervalle si `start`/`end` fournis (historique lointain) ; sinon les `days`
    derniers jours. Borné à `cap` jours. Fonction pure (testable hors-ligne).
    """
    def _naive(ts):
        ts = pd.Timestamp(ts)
        return ts.tz_convert("UTC").tz_localize(None) if ts.tzinfo else ts

    last = _naive(now).normalize() - pd.Timedelta(days=1)      # archive en retard ~1j
    if start is not None or end is not None:
        e = min(_naive(end).normalize() if end is not None else last, last)
        s = _naive(start).normalize() if start is not None else e - pd.Timedelta(days=days - 1)
    else:
        e, s = last, last - pd.Timedelta(days=days - 1)
    if s > e:
        return []
    rng = pd.date_range(s, e, freq="D")[-cap:]
    return [d.strftime("%Y-%m-%d") for d in rng]


def fetch_binance_oi_archive(symbol: str = "BTC/USDT", days: int = 4,
                             start=None, end=None) -> "pd.Series | None":
    """OI Binance (perp USDⓂ) depuis l'archive `data.binance.vision` — fichiers *metrics*
    quotidiens (`sum_open_interest_value`, USD, pas de 5 min). Même miroir non géo-bloqué
    que le spot, donc accessible là où `fapi` renvoie 451. **Retard ~1 jour**.

    `start`/`end` (timestamps) ciblent un **intervalle historique** (ex. mars) ; sinon les
    `days` derniers jours. Binance ne publie ces metrics qu'en *quotidien* (pas de fichier
    mensuel) → on balaie les jours, **téléchargements parallélisés** et **cache disque**
    (`.cache/binance_oi/`, fichiers passés immuables). Série indexée ts UTC, ou None.
    """
    import io
    import zipfile
    from concurrent.futures import ThreadPoolExecutor

    import requests  # apporté par ccxt ; respecte REQUESTS_CA_BUNDLE (CA egress)

    base, quote = symbol.split("/")
    sym = f"{base}{quote}"
    cache_dir = os.path.join(CACHE_DIR, "binance_oi")
    os.makedirs(cache_dir, exist_ok=True)
    dates = _archive_days(pd.Timestamp.now(tz="UTC"), days=days, start=start, end=end)

    def _one(d):
        fname = f"{sym}-metrics-{d}.zip"
        path = os.path.join(cache_dir, fname)
        content = None
        if os.path.exists(path):                       # cache hit (jour passé = immuable)
            try:
                with open(path, "rb") as f:
                    content = f.read()
            except Exception:
                content = None
        if content is None:
            url = f"https://data.binance.vision/data/futures/um/daily/metrics/{sym}/{fname}"
            try:
                r = requests.get(url, timeout=20)
                if r.status_code != 200:
                    return None
                content = r.content
                try:
                    with open(path, "wb") as f:
                        f.write(content)
                except Exception:
                    pass  # cache best-effort
            except Exception:
                return None
        try:
            zf = zipfile.ZipFile(io.BytesIO(content))
            df = pd.read_csv(io.BytesIO(zf.read(zf.namelist()[0])))
            s = pd.Series(df["sum_open_interest_value"].astype(float).values,
                          index=pd.to_datetime(df["create_time"], utc=True))
            # L'archive contient des trous codés à 0 (ex. 15/10/2026 13:40) : un OI nul
            # est impossible → on les retire, sinon fausse mèche à 0 et Δ aberrants.
            return s[s > 0]
        except Exception:
            return None

    if not dates:
        return None
    with ThreadPoolExecutor(max_workers=8) as pool:
        parts = [s for s in pool.map(_one, dates) if s is not None]
    if not parts:
        return None
    out = pd.concat(parts).sort_index()
    return out[~out.index.duplicated(keep="last")]


def _oi_series(ex, symbol: str, timeframe: str, limit: int) -> "pd.Series | None":
    """Série d'Open Interest (valeur USD) d'un exchange ccxt, indexée ts UTC.

    Fix #1 : si la venue ne sert pas le `timeframe` demandé en historique d'OI (ex. OKX
    refuse 15m/30m), on récupère une base **5 min** et on la resample — la venue n'est plus
    *silencieusement exclue* de l'agrégat. Repli déclenché par `_VENUE_OI_TF` ou par toute
    erreur ccxt sur le premier appel.
    """
    base, quote = symbol.split("/")
    perp = f"{base}/{quote}:{quote}"          # ex. BTC/USDT -> BTC/USDT:USDT
    if perp not in ex.markets:
        return None

    def _fetch(tf, lim):
        hist = ex.fetch_open_interest_history(perp, tf, limit=lim)
        rows = {pd.to_datetime(h["timestamp"], unit="ms", utc=True):
                (h.get("openInterestValue") or h.get("openInterestAmount")) for h in hist}
        return pd.Series(rows).dropna().sort_index()

    supported = _VENUE_OI_TF.get(getattr(ex, "id", ""))
    fallback = supported is not None and timeframe not in supported
    s = None
    if not fallback:
        try:
            s = _fetch(timeframe, limit)
        except Exception:
            fallback = True                   # la venue refuse ce TF → repli 5 min
    if fallback or s is None or not len(s):
        lim5 = min(1500, max(limit * _TF_MIN.get(timeframe, 60) // 5, 300))
        try:
            s5 = _fetch("5m", lim5)
        except Exception:
            return None
        s = s5 if timeframe == "5m" else s5.resample(_TF_FREQ.get(timeframe, "1h")).last().dropna()
    return s if s is not None and len(s) else None


def _combine_oi(series: list) -> "pd.Series | None":
    """Somme plusieurs séries d'OI (USD) sur l'union des horodatages, chaque venue étant
    *carry-forward/back* avant la somme → pas de « falaise » quand une venue (ex. Binance,
    en retard d'archive) ne couvre pas les périodes récentes."""
    series = [s for s in series if s is not None and len(s)]
    if not series:
        return None
    if len(series) == 1:
        return series[0]
    df = pd.concat(series, axis=1).sort_index().ffill().bfill()
    return df.sum(axis=1)


def _coingecko_oi(symbol: str, venue: str = "Binance (Futures)") -> "float | None":
    """OI courant (USD) d'une venue via CoinGecko (snapshot temps réel, sans historique).
    Sert à combler le gap du jour de l'archive Binance. None si indispo."""
    try:
        import requests

        base, quote = symbol.split("/")
        want = f"{base}{quote}"
        d = requests.get("https://api.coingecko.com/api/v3/derivatives"
                         "?include_tickers=unexpired", timeout=15).json()
        for x in d:
            if x.get("market") == venue and str(x.get("symbol")) == want and x.get("open_interest"):
                return float(x["open_interest"])
    except Exception:
        return None
    return None


# Au-delà de ce retard, l'archive Binance est jugée trop périmée pour l'intraday *live*.
_ARCHIVE_MAX_LAG_H = 6


def _archive_lag_hours(series, now) -> "float | None":
    """Retard (heures) du dernier point d'une série d'archive vs `now`. None si vide."""
    if series is None or not len(series):
        return None
    return (pd.Timestamp(now) - series.index[-1]) / pd.Timedelta(hours=1)


def binance_oi_lag_hours(symbol: str = "BTC/USDT") -> "float | None":
    """Retard (heures) de l'archive OI Binance vs maintenant — sert au panneau OI à
    signaler quand le composant Binance est périmé. None si l'archive est indisponible."""
    try:
        return _archive_lag_hours(fetch_binance_oi_archive(symbol, days=2),
                                  pd.Timestamp.now(tz="UTC"))
    except Exception:
        return None


def _binance_oi_series(symbol: str, timeframe: str, limit: int,
                       start=None, end=None) -> "pd.Series | None":
    """OI Binance résolu sur la grille `timeframe` : archive 5 min (data.binance.vision)
    resamplée. `start`/`end` ciblent un intervalle historique ; sinon span déduit de `limit`.
    Point courant CoinGecko ajouté en bout pour combler le retard ~1j (sauf fenêtre passée).

    Fix #2 : en mode **live** (ni `start` ni `end`), si l'archive a plus de
    `_ARCHIVE_MAX_LAG_H` heures de retard, on **renvoie None** plutôt que de la reporter à
    plat (carry-forward) dans l'agrégat. Un Binance figé en J-1 masquait la direction réelle
    de l'OI live → agg3 live se réduit alors au live OKX, qui colle aux venues.
    """
    if start is not None or end is not None:
        s5 = fetch_binance_oi_archive(symbol, start=start, end=end)
    else:
        days = int(min(8, max(2, (limit * _TF_MIN.get(timeframe, 60)) / 1440 + 1)))
        s5 = fetch_binance_oi_archive(symbol, days=days)
    if s5 is None:
        return None
    if start is None and end is None:                         # live : refuse l'archive périmée
        lag = _archive_lag_hours(s5, pd.Timestamp.now(tz="UTC"))
        if lag is not None and lag > _ARCHIVE_MAX_LAG_H:
            return None
    freq = _TF_FREQ.get(timeframe, "1h")
    bn = s5.resample(freq).last().dropna()
    if end is None:                                            # gap du jour (live uniquement)
        cur = _coingecko_oi(symbol)
        if cur is not None:
            bn.loc[pd.Timestamp.now(tz="UTC").floor(freq)] = cur
            bn = bn.sort_index()
    return bn if len(bn) else None


# ── OI Binance live via Coinalyze (agrégateur tiers non géo-bloqué) ───────────────
# Binance `fapi` renvoie 451 ici ; Coinalyze sert le **même OI Binance** en OHLC, sans
# géo-block, via une clé API gratuite (read-only). Lue depuis l'env `COINALYZE_API_KEY`
# ou le fichier `.cache/coinalyze_key` (gitignoré, jamais commité) ; en session cloud, secret
# injecté par le proxy HTTPS (cf. `_coinalyze_key`).
_COINALYZE_BASE = "https://api.coinalyze.net/v1"
# Intervalles **réellement acceptés** par Coinalyze (vérifié : `8hour` et `8h` renvoient 400).
# Il n'y a volontairement pas de valeur par défaut : un `.get(tf, "15min")` renvoyait des
# barres de 15 min étiquetées 8 h, silencieusement — exactement le genre de panne muette qui
# fausse une lecture sans jamais lever d'erreur. Un TF non servi renvoie None, et les appelants
# traitent déjà None (repli OKX / analyse sans OI). Pour un TF non servi (8h), passer par un
# intervalle fin puis resampler (cf. `screener.oi_scan.live_frame`).
_COINALYZE_INTERVAL = {"1m": "1min", "5m": "5min", "15m": "15min", "30m": "30min",
                       "1h": "1hour", "2h": "2hour", "4h": "4hour", "6h": "6hour",
                       "12h": "12hour", "1d": "daily"}


# Session cloud (claude.ai/code) : la clé est un « network secret » de l'environnement, injecté
# par le proxy HTTPS dans l'en-tête `api_key` — aucune variable ni fichier ne la porte. Le code
# envoie alors ce placeholder, que le proxy remplace par la vraie clé. Sans secret côté proxy,
# Coinalyze répond 401 → les fetchers renvoient None → repli OKX inchangé.
_COINALYZE_PROXY_PLACEHOLDER = "proxy-injected"


def _coinalyze_key() -> "str | None":
    """Clé Coinalyze : env `COINALYZE_API_KEY` > fichier `.cache/coinalyze_key` > placeholder
    si un proxy HTTPS est configuré (secret injecté par le proxy) > None (repli OKX)."""
    k = os.environ.get("COINALYZE_API_KEY")
    if k and k.strip():
        return k.strip()
    try:
        with open(os.path.join(CACHE_DIR, "coinalyze_key")) as f:
            k = f.read().strip()
            if k:
                return k
    except Exception:
        pass
    if os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy"):
        return _COINALYZE_PROXY_PLACEHOLDER
    return None


# Coinalyze ne nomme pas les perpétuels de la même façon selon la bourse : Binance (.A) et
# OKX (.3) utilisent le suffixe `_PERP`, Bybit (.6) non (`BTCUSDT.6`). Sans cette table, une
# requête Bybit renvoie simplement « pas de données » — en silence, ce qui laisse croire que
# la bourse n'est pas couverte. Codes : A Binance, 6 Bybit, 3 OKX, 2 Deribit, H Hyperliquid.
_COINALYZE_NO_PERP_SUFFIX = {"6"}


def _coinalyze_symbol(symbol: str, exch: str = "A") -> str:
    """BTC/USDT -> 'BTCUSDT_PERP.A' (Binance), 'BTCUSDT.6' (Bybit)."""
    base, quote = symbol.split("/")
    suffix = "" if exch in _COINALYZE_NO_PERP_SUFFIX else "_PERP"
    return f"{base}{quote}{suffix}.{exch}"


def fetch_coinalyze_oi(symbol: str = "BTC/USDT", timeframe: str = "5m", limit: int = 300,
                       start=None, end=None, ohlc: bool = False, exch: str = "A",
                       usd: bool = False):
    """OI **Binance** (perp) via Coinalyze — la donnée qui colle à TradingView `BTCUSDT.P`.

    `usd=False` (défaut) → OI en **coin (BTC)**, la *bonne* mesure pour lire les changements
    de positions (ouverture/fermeture). `usd=True` → OI en USD = coin×prix, qui **conflate
    positions et prix** : trompeur dès que le prix bouge (une hausse de prix gonfle l'OI USD
    même si les positions baissent). Retourne une Series (close) si `ohlc=False`, sinon un
    DataFrame [open, high, low, close], indexé ts UTC. None si pas de clé. Gère le 429.
    """
    key = _coinalyze_key()
    if key is None:
        return None
    interval = _COINALYZE_INTERVAL.get(timeframe)
    if interval is None:
        return None                      # TF non servi : jamais de repli silencieux
    if end is None:
        to_ts = int(time.time())
    else:
        to_ts = int(pd.Timestamp(end).timestamp())
    if start is not None:
        from_ts = int(pd.Timestamp(start).timestamp())
    else:
        tf_min = _TF_MIN.get(timeframe, 5)
        from_ts = to_ts - int(limit * tf_min * 60)
    try:
        import requests
        params = {"symbols": _coinalyze_symbol(symbol, exch), "interval": interval,
                  "from": from_ts, "to": to_ts, "convert_to_usd": "true" if usd else "false"}
        data = None
        for _ in range(3):
            r = requests.get(f"{_COINALYZE_BASE}/open-interest-history",
                             headers={"api_key": key}, params=params, timeout=20)
            if r.status_code == 429:
                time.sleep(float(r.headers.get("Retry-After", 30)) + 1)
                continue
            if r.status_code != 200:
                return None
            data = r.json()
            break
        if not data or not data[0].get("history"):
            return None
        h = pd.DataFrame(data[0]["history"])
        h.index = pd.to_datetime(h["t"], unit="s", utc=True)
        if ohlc:
            out = h[["o", "h", "l", "c"]].astype(float)
            out.columns = ["open", "high", "low", "close"]
            return out if len(out) else None
        s = h["c"].astype(float)
        return s if len(s) else None
    except Exception:
        return None


def _coinalyze_history(path: str, symbol: str, timeframe: str = "15m", limit: int = 120,
                       start=None, end=None, exch: str = "A") -> "list | None":
    """Appel générique d'un endpoint Coinalyze `*-history` → liste 'history' brute, ou None.
    Gère la clé, le mapping de symbole/intervalle et le 429 (Retry-After)."""
    key = _coinalyze_key()
    if key is None:
        return None
    interval = _COINALYZE_INTERVAL.get(timeframe)
    if interval is None:
        return None                      # TF non servi : jamais de repli silencieux
    to_ts = int(time.time()) if end is None else int(pd.Timestamp(end).timestamp())
    from_ts = (int(pd.Timestamp(start).timestamp()) if start is not None
               else to_ts - int(limit * _TF_MIN.get(timeframe, 15) * 60))
    try:
        import requests
        params = {"symbols": _coinalyze_symbol(symbol, exch), "interval": interval,
                  "from": from_ts, "to": to_ts}
        for _ in range(3):
            r = requests.get(f"{_COINALYZE_BASE}/{path}", headers={"api_key": key},
                             params=params, timeout=20)
            if r.status_code == 429:
                time.sleep(float(r.headers.get("Retry-After", 30)) + 1)
                continue
            if r.status_code != 200:
                return None
            data = r.json()
            return data[0]["history"] if (data and data[0].get("history")) else None
    except Exception:
        return None
    return None


def fetch_funding_rate(symbol: str = "BTC/USDT", timeframe: str = "15m", limit: int = 120,
                       start=None, end=None, exch: str = "A") -> "pd.Series | None":
    """Funding rate (Binance perp via Coinalyze), Series indexée ts UTC, ou None.
    **Positif** = longs paient (longs majoritaires/crowded) ; **négatif** = shorts paient.
    Sert à départager longs/shorts quand le prix cale et que l'OI seul est ambigu.

    **UNITÉ : le POURCENT** (0.0089 = 0.0089 % par période de funding), vérifié contre
    l'archive Binance `fundingRate` qui, elle, renvoie une **fraction** (0.000089) : le
    rapport mesuré est exactement 0.01. Les analyses n'en lisent que le signe, mais tout
    code qui mélange les deux sources doit diviser Coinalyze par 100
    (cf. `screener.oi_scan`, qui le fait)."""
    h = _coinalyze_history("funding-rate-history", symbol, timeframe, limit, start, end, exch)
    if not h:
        return None
    s = pd.Series({pd.to_datetime(x["t"], unit="s", utc=True): float(x["c"]) for x in h}).sort_index()
    return s if len(s) else None


def fetch_long_short_ratio(symbol: str = "BTC/USDT", timeframe: str = "15m", limit: int = 120,
                           start=None, end=None, exch: str = "A") -> "pd.DataFrame | None":
    """Ratio long/short (comptes, Binance via Coinalyze) → DataFrame [ratio, pct_long] indexé
    ts UTC, ou None. **ratio↑** = comptes plus longs ; **ratio↓** = des shorts entrent. Tell
    clé pour lever l'ambiguïté longs/shorts d'une hausse d'OI à prix plat."""
    h = _coinalyze_history("long-short-ratio-history", symbol, timeframe, limit, start, end, exch)
    if not h:
        return None
    rows = {pd.to_datetime(x["t"], unit="s", utc=True):
            {"ratio": float(x["r"]), "pct_long": float(x["l"])} for x in h}
    df = pd.DataFrame(rows).T.sort_index()
    return df if len(df) else None


def fetch_liquidations(symbol: str = "BTC/USDT", timeframe: str = "15m", limit: int = 120,
                       start=None, end=None, exch: str = "A") -> "pd.DataFrame | None":
    """Liquidations (Binance via Coinalyze) → DataFrame [long_liq, short_liq] indexé ts UTC,
    ou None. **Unité : le COIN (BTC), pas l'USD** — Coinalyze renvoie la devise de base tant
    que `convert_to_usd` n'est pas demandé (vérifié : ~22 600 BTC de longs liquidés sur les
    30 jours au 22/11/2026 ; en dollars ce chiffre n'aurait aucun sens). Ne jamais diviser
    par le prix pour « convertir » : la valeur est déjà en coin.
    **long_liq** élevé = cascade de longs liquidés (chute) ; **short_liq** = short squeeze.
    ≈0 = mouvement ordonné (pas de panique forcée)."""
    h = _coinalyze_history("liquidation-history", symbol, timeframe, limit, start, end, exch)
    if not h:
        return None
    rows = {pd.to_datetime(x["t"], unit="s", utc=True):
            {"long_liq": float(x.get("l", 0)), "short_liq": float(x.get("s", 0))} for x in h}
    df = pd.DataFrame(rows).T.sort_index()
    return df if len(df) else None


def fetch_perp_taker_delta(symbol: str = "BTC/USDT", timeframe: str = "1h", limit: int = 300,
                           start=None, end=None, exch: str = "A") -> "pd.Series | None":
    """Delta agressif **perp** par barre (taker_buy − taker_sell, en coin), Binance via Coinalyze
    (`ohlcv-history` : `v` volume, `bv` volume acheteur taker → delta = 2·bv − v). Index ts UTC
    (mêmes open times que `fetch_ohlcv`). None si pas de clé / API HS.

    Complète `fetch_taker_delta` (spot) : le perp fait ~80 % du volume BTC, un CVD spot seul peut
    donner la direction INVERSE (ex. 21/11 07h : spot −447, perp +5 285 = shorts qui sortent au
    marché). Croisé avec l'OI, il dit qui frappe : delta perp + / OI↓ = shorts qui sortent ;
    + / OI↑ = longs neufs agressifs ; − / OI↓ = longs qui sortent ; − / OI↑ = shorts d'initiative."""
    h = _coinalyze_history("ohlcv-history", symbol, timeframe, limit, start, end, exch)
    if not h:
        return None
    rows = {pd.to_datetime(x["t"], unit="s", utc=True): 2.0 * float(x["bv"]) - float(x["v"])
            for x in h if "bv" in x and "v" in x}
    if not rows:
        return None
    s = pd.Series(rows, dtype=float).sort_index()
    s.name = "delta_perp"
    return s


def _aggregate_oi(symbol: str, timeframe: str, limit: int, source: str,
                  start=None, end=None) -> "pd.Series | None":
    """Série (USD) de l'OI multi-venues, alignée sur l'union des horodatages.

    `source` : 'binance' (Coinalyze, = TradingView), 'okx' (venue unique), 'agg3' (OKX +
    archive Binance pour la profondeur historique). Le routage de 'binance' se fait en amont
    (`fetch_open_interest`/`_ohlc`) ; ici on traite les sources ccxt + l'archive agg3.
    """
    import ccxt  # import paresseux

    ccxt_venues = {"okx": ("okx",)}.get(source, OI_VENUES)
    series = []
    for name in ccxt_venues:
        try:
            ex = getattr(ccxt, name)({"enableRateLimit": True})
            ex.load_markets()
            series.append(_oi_series(ex, symbol, timeframe, limit))
        except Exception:
            continue
    if source == "agg3":
        try:
            series.append(_binance_oi_series(symbol, timeframe, limit, start, end))  # None → repli
        except Exception:
            pass
    return _combine_oi(series)


def fetch_open_interest(symbol: str, timeframe: str = "1h", limit: int = 300,
                        source: str = "binance", start=None, end=None) -> "pd.DataFrame | None":
    """Historique d'Open Interest (perp) aligné sur les barres, indexé ts UTC (col `oi`).

    OI = donnée *futures*. `source` : **'binance'** (défaut, via Coinalyze — la donnée qui
    colle à TradingView `BTCUSDT.P` ; **repli auto sur OKX** si pas de clé/API HS), 'okx'
    (venue unique), 'agg3' (OKX + archive Binance pour la profondeur historique). `start`/`end`
    ciblent un **intervalle historique**. Tolérant : None si indisponible (analyse sans OI).
    """
    try:
        if source == "binance":
            s = fetch_coinalyze_oi(symbol, timeframe, limit, start, end)
            if s is None:                                  # repli OKX si Coinalyze indispo
                s = _aggregate_oi(symbol, timeframe, limit, "okx", start, end)
            return None if s is None else pd.DataFrame({"oi": s})
        agg = _aggregate_oi(symbol, timeframe, limit, source, start, end)
        return None if agg is None else pd.DataFrame({"oi": agg})
    except Exception:
        return None


# Conversion timeframe ccxt -> fréquence pandas pour le resampling des bougies d'OI.
_TF_FREQ = {"1m": "1min", "5m": "5min", "15m": "15min", "30m": "30min",
            "1h": "1h", "2h": "2h", "4h": "4h", "6h": "6h",
            "12h": "12h", "1d": "1D"}


def fetch_open_interest_ohlc(symbol: str, timeframe: str = "1h", limit: int = 300,
                             source: str = "binance", fine: str | None = None,
                             start=None, end=None) -> "pd.DataFrame | None":
    """Bougies OHLC d'Open Interest (USD), indexé ts UTC, ou None.

    `source='binance'` : on **reconstruit** l'OHLC à partir d'une série Coinalyze *fine*
    (1m/5m) resamplée — car les champs `open`/`high` de l'OHLC 15m natif Coinalyze sont
    **peu fiables** (open inventé, ex. 6.414 absent de la 1m). **Repli OKX** si indispo.
    Sinon (okx/agg3) : OI *fin* multi-venues resamplé. `start`/`end` ciblent une fenêtre.
    """
    try:
        if source == "binance":
            fine_b = {"5m": "1m", "15m": "1m", "30m": "5m", "1h": "5m",
                      "2h": "15m", "4h": "1h", "6h": "1h",
                      "12h": "1h", "1d": "1h"}.get(timeframe, "5m")
            fm = _TF_MIN.get(fine_b, 5); tm = _TF_MIN.get(timeframe, 60)
            flim = min(2000, max(int(limit * tm / fm), 200))
            s = fetch_coinalyze_oi(symbol, fine_b, flim, start, end, ohlc=False)
            if s is not None and len(s):
                freq = _TF_FREQ.get(timeframe, "1h")
                o = s.resample(freq).agg(["first", "max", "min", "last"]).dropna()
                o.columns = ["open", "high", "low", "close"]
                return o if len(o) else None
            source = "okx"                                 # repli : resample OKX ci-dessous
        if fine is None:
            fine = "5m" if timeframe in ("5m", "15m", "30m", "1h") else "1h"
        fine_min = {"5m": 5, "1h": 60}.get(fine, 5)
        tf_min = {"5m": 5, "15m": 15, "30m": 30, "1h": 60, "4h": 240, "1d": 1440}.get(timeframe, 60)
        fine_limit = min(1000, max(int(limit * tf_min / fine_min), 300))
        agg = _aggregate_oi(symbol, fine, fine_limit, source, start, end)
        if agg is None:
            return None
        freq = _TF_FREQ.get(timeframe, "1h")
        ohlc = agg.resample(freq).agg(["first", "max", "min", "last"]).dropna()
        ohlc.columns = ["open", "high", "low", "close"]
        return ohlc if len(ohlc) else None
    except Exception:
        return None

