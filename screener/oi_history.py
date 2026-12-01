"""
oi_history.py — Dataset historique profond pour la recherche sur l'Open Interest.

Pourquoi un module à part de `data.py` : `data.py` sert l'**analyse live** (quelques
centaines de barres, Coinalyze/OKX). La clé Coinalyze gratuite ne remonte qu'à ~10 jours
(vérifié), ce qui interdit tout backtest. L'archive publique `data.binance.vision` donne au
contraire **6 ans** d'historique, non géo-bloquée et sans clé :

  * `futures/um/daily/metrics/BTCUSDT/…zip`  — pas 5 min, depuis **2020-09-01** :
      - `sum_open_interest`        → OI en **COIN (BTC)** ← la bonne mesure (cf. CLAUDE.md)
      - `sum_open_interest_value`  → OI en USD (ordre de grandeur de notional seulement)
      - `count_toptrader_long_short_ratio` → L/S des **comptes** du top 20 % (par marge)
      - `sum_toptrader_long_short_ratio`   → L/S des **positions** du top 20 % (notional)
      - `count_long_short_ratio`           → L/S des comptes **tous confondus** (la foule)
      - `sum_taker_long_short_vol_ratio`   → agressivité taker achat/vente
  * `futures/um/monthly|daily/klines/BTCUSDT/<tf>/…zip` — prix **perp**, volume et
      `taker_buy_volume` (→ delta perp = 2·tbv − v, le CVD perp par barre).
  * `futures/um/monthly|daily/fundingRate/BTCUSDT/…zip` — funding réalisé (8 h).

L'archive a ~1 jour de retard : pour le live, `data.py` reste la source.

Tout est caché sur disque (`.cache/`), les fichiers de jours/mois passés étant immuables.
"""
from __future__ import annotations

import io
import os
import zipfile
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".cache")
_BASE = "https://data.binance.vision/data/futures/um"

# Premier jour publié des fichiers *metrics* (vérifié : 2020-08-31 → 404, 2020-09-01 → 200).
METRICS_START = "2020-09-01"

_TF_FREQ = {"5m": "5min", "15m": "15min", "30m": "30min", "1h": "1h", "2h": "2h",
            "4h": "4h", "6h": "6h", "8h": "8h", "12h": "12h", "1d": "1D"}


def _sym(symbol: str) -> str:
    return symbol.replace("/", "").split(":")[0]


def _get(url: str, cache_name: str, sub: str, timeout: int = 30) -> "bytes | None":
    """Télécharge `url` avec cache disque (`.cache/<sub>/<cache_name>`). None si absent."""
    d = os.path.join(CACHE_DIR, sub)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, cache_name)
    if os.path.exists(path) and os.path.getsize(path) > 0:
        try:
            with open(path, "rb") as f:
                return f.read()
        except Exception:
            pass
    import requests  # apporté par ccxt ; respecte REQUESTS_CA_BUNDLE (CA egress)
    try:
        r = requests.get(url, timeout=timeout)
    except Exception:
        return None
    if r.status_code != 200:
        return None
    try:
        with open(path, "wb") as f:
            f.write(r.content)
    except Exception:
        pass  # cache best-effort
    return r.content


def _csv(content: bytes, **kw) -> "pd.DataFrame | None":
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
        return pd.read_csv(io.BytesIO(zf.read(zf.namelist()[0])), **kw)
    except Exception:
        return None


def _days(start, end) -> list[str]:
    """Jours 'YYYY-MM-DD' de start à end, bornés à [METRICS_START, veille]."""
    last = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize() - pd.Timedelta(days=1)
    s = max(pd.Timestamp(start).tz_localize(None) if pd.Timestamp(start).tzinfo
            else pd.Timestamp(start), pd.Timestamp(METRICS_START)).normalize()
    e = pd.Timestamp(end).tz_localize(None) if pd.Timestamp(end).tzinfo else pd.Timestamp(end)
    e = min(e.normalize(), last)
    if s > e:
        return []
    return [d.strftime("%Y-%m-%d") for d in pd.date_range(s, e, freq="D")]


def _months(start, end) -> list[str]:
    s = pd.Timestamp(start).tz_localize(None) if pd.Timestamp(start).tzinfo else pd.Timestamp(start)
    e = pd.Timestamp(end).tz_localize(None) if pd.Timestamp(end).tzinfo else pd.Timestamp(end)
    return [d.strftime("%Y-%m") for d in pd.date_range(s.normalize().replace(day=1),
                                                       e.normalize().replace(day=1), freq="MS")]


# ── metrics 5 min : OI en coin + ratios de positionnement ────────────────────────
_METRIC_COLS = {
    "sum_open_interest": "oi",                              # BTC (coin)
    "sum_open_interest_value": "oi_usd",
    "count_toptrader_long_short_ratio": "tt_acc_ls",         # comptes top 20 %
    "sum_toptrader_long_short_ratio": "tt_pos_ls",           # positions top 20 % (notional)
    "count_long_short_ratio": "crowd_acc_ls",                # tous les comptes
    "sum_taker_long_short_vol_ratio": "taker_ls",
}


def load_metrics(symbol: str = "BTC/USDT", start: str = METRICS_START, end=None,
                 workers: int = 16, verbose: bool = False) -> "pd.DataFrame | None":
    """Metrics 5 min de l'archive Binance, index ts UTC, colonnes `_METRIC_COLS`.

    Les fichiers contiennent des lignes **dupliquées** (chaque horodatage deux fois) et des
    trous codés `0` sur l'OI (impossible) : les deux sont nettoyés ici.
    """
    end = end or pd.Timestamp.now(tz="UTC")
    sym = _sym(symbol)
    dates = _days(start, end)
    if not dates:
        return None

    def _one(d: str):
        name = f"{sym}-metrics-{d}.zip"
        c = _get(f"{_BASE}/daily/metrics/{sym}/{name}", name, "binance_oi")
        if c is None:
            return None
        df = _csv(c)
        if df is None or "create_time" not in df:
            return None
        df = df.drop_duplicates(subset=["create_time"])
        df.index = pd.to_datetime(df["create_time"], utc=True)
        keep = {k: v for k, v in _METRIC_COLS.items() if k in df.columns}
        out = df[list(keep)].astype(float).rename(columns=keep)
        return out[out["oi"] > 0] if "oi" in out else out

    with ThreadPoolExecutor(max_workers=workers) as pool:
        parts = [p for p in pool.map(_one, dates) if p is not None and len(p)]
    if verbose:
        print(f"  metrics: {len(parts)}/{len(dates)} jours")
    if not parts:
        return None
    out = pd.concat(parts).sort_index()
    return out[~out.index.duplicated(keep="last")]


# ── klines perp : prix, volume, taker buy (→ delta perp) ─────────────────────────
_KL_COLS = ["open_time", "open", "high", "low", "close", "volume", "close_time",
            "quote_volume", "count", "taker_buy_volume", "taker_buy_quote_volume", "ignore"]


def load_perp_klines(symbol: str = "BTC/USDT", timeframe: str = "1h",
                     start: str = METRICS_START, end=None, workers: int = 8,
                     verbose: bool = False) -> "pd.DataFrame | None":
    """Klines **perp USDⓂ** de l'archive : mensuels pour les mois clos, quotidiens pour le
    mois courant. Colonnes open/high/low/close/volume/quote_volume/trades/taker_buy +
    `delta_perp` (= 2·taker_buy − volume, en coin). Index = open_time UTC réel."""
    end = end or pd.Timestamp.now(tz="UTC")
    sym = _sym(symbol)
    jobs: list[tuple[str, str, str]] = []           # (url, cache_name, sub)
    cur_month = pd.Timestamp(end).strftime("%Y-%m")
    for m in _months(start, end):
        if m == cur_month:
            continue                                 # mois en cours : fichiers quotidiens
        n = f"{sym}-{timeframe}-{m}.zip"
        jobs.append((f"{_BASE}/monthly/klines/{sym}/{timeframe}/{n}", n, "binance_kl"))
    for d in _days(max(pd.Timestamp(cur_month + "-01"), pd.Timestamp(start)), end):
        n = f"{sym}-{timeframe}-{d}.zip"
        jobs.append((f"{_BASE}/daily/klines/{sym}/{timeframe}/{n}", n, "binance_kl"))

    def _one(job):
        url, name, sub = job
        c = _get(url, name, sub)
        if c is None:
            return None
        df = _csv(c, header=None, names=_KL_COLS)
        if df is None or not len(df):
            return None
        if str(df["open_time"].iloc[0]).startswith("open_time"):   # en-tête présent
            df = df.iloc[1:]
        df = df.apply(pd.to_numeric, errors="coerce").dropna(subset=["open_time", "close"])
        df.index = pd.to_datetime(df["open_time"].astype("int64"), unit="ms", utc=True)
        return df

    with ThreadPoolExecutor(max_workers=workers) as pool:
        parts = [p for p in pool.map(_one, jobs) if p is not None and len(p)]
    if verbose:
        print(f"  klines {timeframe}: {len(parts)}/{len(jobs)} fichiers")
    if not parts:
        return None
    out = pd.concat(parts).sort_index()
    out = out[~out.index.duplicated(keep="last")]
    out = out.rename(columns={"count": "trades", "taker_buy_volume": "taker_buy"})
    out["delta_perp"] = 2.0 * out["taker_buy"] - out["volume"]
    return out[["open", "high", "low", "close", "volume", "quote_volume", "trades",
                "taker_buy", "delta_perp"]]


def load_funding(symbol: str = "BTC/USDT", start: str = METRICS_START, end=None,
                 verbose: bool = False) -> "pd.Series | None":
    """Funding réalisé (archive, cadence 8 h), Series indexée ts UTC."""
    end = end or pd.Timestamp.now(tz="UTC")
    sym = _sym(symbol)
    parts = []
    for m in _months(start, end):
        n = f"{sym}-fundingRate-{m}.zip"
        c = _get(f"{_BASE}/monthly/fundingRate/{sym}/{n}", n, "binance_fund")
        df = _csv(c) if c else None
        if df is None or "calc_time" not in df:
            continue
        s = pd.Series(df["last_funding_rate"].astype(float).values,
                      index=pd.to_datetime(df["calc_time"].astype("int64"), unit="ms", utc=True))
        parts.append(s)
    if verbose:
        print(f"  funding: {len(parts)} mois")
    if not parts:
        return None
    out = pd.concat(parts).sort_index()
    return out[~out.index.duplicated(keep="last")]


# ── dataset aligné sur la TF d'analyse ──────────────────────────────────────────
def build_dataset(symbol: str = "BTC/USDT", timeframe: str = "1h",
                  start: str = METRICS_START, end=None, use_cache: bool = True,
                  verbose: bool = True) -> pd.DataFrame:
    """Prix perp + OI (coin, en bougies) + positionnement, alignés sur la grille `timeframe`.

    Colonnes : open/high/low/close/volume/quote_volume/trades/taker_buy/delta_perp,
    oi_open/oi_high/oi_low/oi (close, **coin**), oi_usd, tt_acc_ls, tt_pos_ls,
    crowd_acc_ls, taker_ls, funding.

    L'OI est resamplé en **bougies** (first/max/min/last) sur la barre, comme le veut la
    doctrine du projet (panneau OI en chandeliers, jamais une ligne lissée).
    """
    os.makedirs(os.path.join(CACHE_DIR, "oi_hist"), exist_ok=True)
    end = pd.Timestamp(end) if end is not None else pd.Timestamp.now(tz="UTC")
    tag = f"{_sym(symbol)}_{timeframe}_{pd.Timestamp(start).strftime('%Y%m%d')}_{end.strftime('%Y%m%d')}"
    path = os.path.join(CACHE_DIR, "oi_hist", f"{tag}.parquet")
    if use_cache and os.path.exists(path):
        try:
            return pd.read_parquet(path)
        except Exception:
            pass

    if verbose:
        print(f"Dataset {symbol} {timeframe} {pd.Timestamp(start).date()} → {end.date()}")
    kl = load_perp_klines(symbol, timeframe, start, end, verbose=verbose)
    if kl is None or not len(kl):
        raise RuntimeError("klines perp indisponibles")
    met = load_metrics(symbol, start, end, verbose=verbose)
    fund = load_funding(symbol, start, end, verbose=verbose)

    freq = _TF_FREQ.get(timeframe, "1h")
    out = kl.copy()
    if met is not None and len(met):
        oi = met["oi"].resample(freq).agg(["first", "max", "min", "last"])
        oi.columns = ["oi_open", "oi_high", "oi_low", "oi"]
        out = out.join(oi)
        out = out.join(met[["oi_usd"]].resample(freq).last())
        for c in ("tt_acc_ls", "tt_pos_ls", "crowd_acc_ls"):
            if c in met:
                out = out.join(met[[c]].resample(freq).last())
        if "taker_ls" in met:                         # ratio : la moyenne a un sens, pas le last
            out = out.join(met[["taker_ls"]].resample(freq).mean())
    if fund is not None and len(fund):
        out = out.join(fund.resample(freq).last().rename("funding").ffill())

    out = out.dropna(subset=["close"])
    if use_cache:
        try:
            out.to_parquet(path)
        except Exception:
            pass
    return out


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser(description="Construit le dataset historique OI + prix perp")
    ap.add_argument("--symbol", default="BTC/USDT")
    ap.add_argument("--timeframe", default="1h")
    ap.add_argument("--start", default=METRICS_START)
    ap.add_argument("--end", default=None)
    ap.add_argument("--no-cache", action="store_true")
    a = ap.parse_args()
    df = build_dataset(a.symbol, a.timeframe, a.start, a.end, use_cache=not a.no_cache)
    print(f"\n{len(df)} barres {a.timeframe} — {df.index[0]} → {df.index[-1]}")
    print(f"colonnes : {list(df.columns)}")
    print(f"OI disponible sur {int(df['oi'].notna().sum())} barres "
          f"({100 * df['oi'].notna().mean():.1f} %)")
    print(df.tail(3).to_string())


if __name__ == "__main__":
    main()
