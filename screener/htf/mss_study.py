"""mss_study.py — déclencheur MSS : 15m ou 1h ? (26/12/2026, question de Gauthier).

Mêmes zones (cœurs de confluence 4h, toutes familles automatisables), même stop (côté lointain de la
zone + 0,5 ATR 4h), même cible (2 ATR 4h de l'autre côté), entrée à la clôture du MSS 15m ou 1h ;
témoin = ordre limite au bord de la zone. Issue lue en bougies 15m, stop d'abord si stop et cible
sont touchés dans la même bougie. Intervalles : bootstrap par date (les zones d'une même date sont
liées). Résultats : `research/mss_15m_1h.md`.

`python -m screener.htf.mss_study --symbols BTCUSDT ETHUSDT --years 4`
"""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from .. import confluence as C
from ..features import atr as _atr
from .confluence_study import levels_at

CACHE = os.path.join(".cache", "htf")


def load15(sym, years):
    os.makedirs(CACHE, exist_ok=True)
    f = os.path.join(CACHE, f"{sym}_15m_{years:g}.pkl")
    if os.path.exists(f):
        return pd.read_pickle(f)
    now = int(time.time() * 1000)
    st = now - int(years * 365 * 86400000)
    step = 900000 * 1000

    def g(s):
        for k in range(5):
            try:
                return json.load(
                    urllib.request.urlopen(
                        f"https://data-api.binance.vision/api/v3/klines?symbol={sym}&interval=15m&limit=1000&startTime={s}&endTime={s+step-1}",
                        timeout=30,
                    )
                )
            except Exception as e:
                time.sleep(1 + k)
        raise RuntimeError(s)

    with ThreadPoolExecutor(6) as ex:
        rs = list(ex.map(g, range(st, now, step)))
    d = pd.DataFrame(
        [[float(x) for x in r[:6]] for q in rs for r in q],
        columns=["t", "open", "high", "low", "close", "volume"],
    ).drop_duplicates("t")
    d.index = pd.to_datetime(d.pop("t").astype("int64"), unit="ms", utc=True)
    d = d.sort_index().iloc[:-1]
    d.to_pickle(f)
    return d


AG = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}


class TF:
    def __init__(s, d, minutes, K=2):
        s.t = d.index.as_unit("ns").asi8
        s.dur = minutes * 60 * 10**9
        s.h, s.l, s.c = d.high.values, d.low.values, d.close.values

        def lastpiv(x, mx):
            r = pd.Series(x).rolling(2 * K + 1)
            e = (r.max() if mx else r.min()).values  # fenêtre finissant en i -> pivot i-K
            v = np.full(len(x), np.nan)
            p = np.roll(x, K)
            ok = e == p
            ok[: 2 * K] = False
            v[ok] = p[ok]
            return pd.Series(v).ffill().shift(1).values  # connu avant la barre i

        s.ph, s.pl = lastpiv(s.h, True), lastpiv(s.l, False)


def trigger(T, t0, lo, hi, a, short, hor, margin=0.5):
    """(ns clôture MSS, prix) | None ; + motif"""
    i = np.searchsorted(T.t, t0)
    n = np.searchsorted(T.t, t0 + hor)
    ext = ref = None
    touched = False
    for j in range(i, n):
        if not touched:
            if T.h[j] >= lo if short else T.l[j] <= hi:
                touched = True
            else:
                continue
        if (T.c[j] > hi + margin * a) if short else (T.c[j] < lo - margin * a):
            return None, "zone perdue"
        if ext is None or (T.h[j] > ext if short else T.l[j] < ext):
            ext = T.h[j] if short else T.l[j]
            ref = T.pl[j] if short else T.ph[j]
            continue
        if (T.c[j] < ref) if short else (T.c[j] > ref):
            return (T.t[j] + T.dur, T.c[j]), "mss"
    return None, ("sans mss" if touched else "non touchée")


def outcome(B, t, entry, stop, tgt, short, hor):
    risk = (stop - entry) if short else (entry - stop)
    rew = (entry - tgt) if short else (tgt - entry)
    if risk <= 0 or rew <= 0:
        return np.nan, np.nan
    i = np.searchsorted(B.t, t)
    n = min(len(B.t), np.searchsorted(B.t, t + hor))
    for j in range(i, n):
        if B.h[j] >= stop if short else B.l[j] <= stop:
            return -1.0, risk
        if B.l[j] <= tgt if short else B.h[j] >= tgt:
            return rew / risk, risk
    if n <= i:
        return np.nan, np.nan
    x = B.c[n - 1]
    return ((entry - x) if short else (x - entry)) / risk, risk


def study(sym, years, horizon=30, warm=400):
    d = load15(sym, years)
    d = d[d.index >= d.index[0].ceil("4h")]
    B = TF(d, 15)
    H = TF(d.resample("1h").agg(AG).dropna(), 60)
    d4 = d.resample("4h").agg(AG).dropna()
    A = _atr(d4)
    hor = horizon * 4 * 3600 * 10**9
    H4 = 4 * 3600 * 10**9
    rows = []
    for i in range(warm, len(d4) - 2 * horizon, horizon):
        a, p = float(A.iloc[i]), float(d4.close.iloc[i])
        t0 = d4.index[i].value + H4
        for z in C.zones(levels_at(d4, i), a, p - 4 * a, p + 4 * a, min_score=1):
            if min(abs(z.lo - p), abs(z.hi - p)) < 0.3 * a or z.lo <= p <= z.hi:
                continue
            hi = max(z.hi, z.lo + 0.04 * a)
            lo = z.lo
            short = lo > p
            stop = hi + 0.5 * a if short else lo - 0.5 * a
            tgt = lo - 2 * a if short else hi + 2 * a
            r = dict(t=d4.index[i], sym=sym, score=z.score, short=short)
            j = np.searchsorted(B.t, t0)
            n = np.searchsorted(B.t, t0 + hor)
            tt = np.flatnonzero(B.h[j:n] >= lo if short else B.l[j:n] <= hi)
            if not len(tt):
                continue
            e = lo if short else hi
            tch = B.t[j + tt[0]]
            r["lim_R"], _ = outcome(B, tch, e, stop, tgt, short, hor)
            for nm, T in (("15", B), ("60", H)):
                g, why = trigger(T, t0, lo, hi, a, short, hor)
                r["why" + nm] = why
                if g:
                    r["R" + nm], k = outcome(B, g[0], g[1], stop, tgt, short, hor)
                    r["risk" + nm] = k / a
                    s2 = g[1] - 2 * k if short else g[1] + 2 * k
                    r["f2_" + nm], _ = outcome(B, g[0], g[1], stop, s2, short, hor)
                    r["t" + nm] = g[0]
                    r["e" + nm] = ((lo - g[1]) if short else (g[1] - hi)) / a
                    r["wait" + nm] = (g[0] - tch) / 3.6e12
            rows.append(r)
    return pd.DataFrame(rows)


def boot(x, col, w=None, B=2000, seed=0):
    g = x[["t", "sym", col]].dropna().groupby(["sym", "t"])[col].agg(["sum", "count"]).values
    rng = np.random.default_rng(seed)
    ix = rng.integers(0, len(g), (B, len(g)))
    m = g[ix].sum(1)
    q = np.percentile(m[:, 0] / m[:, 1], [2.5, 97.5])
    return f"{g[:,0].sum()/g[:,1].sum():+.2f} [{q[0]:+.2f} ; {q[1]:+.2f}] n={int(g[:,1].sum())}"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", nargs="+", default=["BTCUSDT", "ETHUSDT"])
    ap.add_argument("--years", type=float, default=4)
    ar = ap.parse_args()
    fr = [study(s, ar.years) for s in ar.symbols]
    r = pd.concat(fr)
    for nm, x in list(zip(ar.symbols, fr)) + [("ensemble", r)]:
        print("==", nm, "zones touchées", len(x), "dates", x.t.nunique())
        print(" 15m", x.why15.value_counts().to_dict(), "\n 1h ", x.why60.value_counts().to_dict())
        for c in ("lim_R", "R15", "R60", "f2_15", "f2_60"):
            print("  ", c, boot(x, c), "part stop %.2f" % ((x[c] == -1).sum() / x[c].notna().sum()))
        b = x[x.R15.notna() & x.R60.notna()].copy()
        b["d"] = b.R15 - b.R60
        b["d2"] = b.f2_15 - b.f2_60
        print("   apparié 15-1h cible commune", boot(b, "d"), "| 2R", boot(b, "d2"))
        o = x[(x.why15 == "mss") & (x.why60 != "mss")]
        print("   15m seul (1h jamais)", len(o), boot(o, "R15"))
        print(
            "   attente h méd",
            x.wait15.median(),
            x.wait60.median(),
            "écart zone->entrée ATR",
            round(x.e15.median(), 2),
            round(x.e60.median(), 2),
            "risque ATR",
            round(x.risk15.median(), 2),
            round(x.risk60.median(), 2),
        )
        print(
            "   15m avant 1h",
            round((b.t15 < b.t60).mean(), 2),
            "avance méd h",
            ((b.t60 - b.t15) / 3.6e12).median(),
        )
