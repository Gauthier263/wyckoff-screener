"""mss_study.py — un MSS en clôture est-il suivi d'un vrai changement de structure ?

Questions de Gauthier (25/12/2026) : après un MSS 4h, le niveau cassé est-il repris ? Faut-il
attendre une 2e clôture ? La clôture quotidienne (0h UTC : 1h à Paris l'hiver, 2h l'été)
vaut-elle mieux qu'une autre ? Mêmes questions en 1D et en 1h.

Définitions (toutes sans lookahead) :

- **pivot** : extrême de ``k`` bougies de chaque côté, connu ``k`` bougies plus tard ;
- **MSS** : première *clôture* au-delà du dernier pivot opposé à la tendance en cours ; une cassure
  dans le sens de la tendance est un **BOS** ;
- **invalidation** : l'extrême de la jambe qui a fait le MSS (le creux d'un MSS haussier) ;
- **niveau repris** : une clôture revient de l'autre côté du niveau cassé ;
- **vrai shift** : la cassure suivante est un BOS dans le même sens, pas un MSS inverse.

Témoins : (1) **distance** : un trait quelconque, à la même distance en ATR, tracé à toutes les
bougies de la même année ; (2) **marché mélangé** : les mêmes bougies dans le désordre ; (3) les
trades se comptent en R, un marché sans mémoire donne 0 R quel que soit le moment d'entrée ;
(4) **fausses clôtures du jour** : la même règle avec une journée qui se ferme à une autre heure.

``python -m screener.htf.mss_study --cache <dossier>``
"""
from __future__ import annotations

import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import numpy as np
import pandas as pd

from ..features import atr
from .rules_study import wilson

STARTS = {"BTC/USDT": "2017-08-17", "ETH/USDT": "2017-08-17", "SOL/USDT": "2020-08-11",
          "XRP/USDT": "2018-05-04"}
TF_H = {"1h": 1, "4h": 4, "1d": 24}
HORIZONS = (1, 3, 6, 12, 30)


# --------------------------------------------------------------------- données

def load(symbol: str, cache: str) -> pd.DataFrame:
    """1h complet, par tranches de 180 jours en parallèle (``fetch_ohlcv_range`` plafonne à
    50 pages, soit 50 000 bougies, sans le dire)."""
    path = os.path.join(cache, symbol.replace("/", "_") + "_1h_full.parquet")
    if os.path.exists(path):
        return pd.read_parquet(path)
    from .. import data as D
    from .replay import fetch_ohlcv_range
    end = pd.Timestamp.now(tz="UTC").floor("h")
    cuts = list(pd.date_range(pd.Timestamp(STARTS[symbol], tz="UTC"), end, freq="180D")) + [end]
    with ThreadPoolExecutor(4) as pool:
        parts = list(pool.map(lambda ab: fetch_ohlcv_range(
            D.get_exchange("binance"), symbol, "1h", *ab), zip(cuts[:-1], cuts[1:])))
    df = pd.concat(parts)
    df = df[~df.index.duplicated()].sort_index()
    df = df[df.index < end]                       # la bougie en cours n'est pas close
    df.to_parquet(path)
    return df


def resample(h1: pd.DataFrame, hours: int, offset: int = 0) -> pd.DataFrame:
    """Bougies de ``hours`` heures dont l'ouverture est décalée de ``offset`` heures ; la première
    et la dernière, incomplètes, sont retirées. Colonne ``end`` = heure de clôture."""
    if hours == 1:
        out = h1.copy()
    else:
        out = h1.resample(f"{hours}h", origin="epoch", offset=f"{offset}h").agg(
            {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
        ).dropna()
        out = out.iloc[1:]
        if len(out) and out.index[-1] + pd.Timedelta(hours=hours) > h1.index[-1] + pd.Timedelta(hours=1):
            out = out.iloc[:-1]
    out["end"] = out.index + pd.Timedelta(hours=hours)
    return out


def shuffle_bars(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Mêmes bougies, ordre tiré au hasard (forme et rendement gardés, mémoire détruite)."""
    prev = df["close"].shift(1).fillna(df["open"]).values
    rel = np.log(df[["open", "high", "low", "close"]].values / prev[:, None])
    rel = rel[rng.permutation(len(rel))]
    base = np.concatenate([[0.0], np.cumsum(rel[:, 3])[:-1]]) + np.log(prev[0])
    out = pd.DataFrame(np.exp(rel + base[:, None]), index=df.index,
                       columns=["open", "high", "low", "close"])
    out["volume"] = df["volume"].values
    out["end"] = df["end"] if "end" in df else df.index
    return out


# --------------------------------------------------------------------- structure

def structure_breaks(df: pd.DataFrame, k: int = 3) -> pd.DataFrame:
    """Suite des cassures de structure en clôture : i, side (+1 / -1), kind (MSS / BOS), level,
    extreme (invalidation). Un pivot n'est utilisé qu'une fois confirmé (``k`` bougies après)."""
    h, l, c = (df[x].values for x in ("high", "low", "close"))
    n = len(df)
    w = 2 * k + 1
    if n < w + 1:
        return pd.DataFrame(columns=["i", "side", "kind", "level", "extreme"])
    is_h = pd.Series(h).rolling(w, center=True).max().values == h
    is_l = pd.Series(l).rolling(w, center=True).min().values == l
    sh = sl = None
    trend, rows = 0, []
    for t in range(w, n):
        p = t - k
        if is_h[p]:
            sh = p
        if is_l[p]:
            sl = p
        if sh is not None and c[t] > h[sh]:
            rows.append((t, 1, "MSS" if trend == -1 else "BOS" if trend == 1 else "?", h[sh],
                         l[sh:t + 1].min()))
            trend, sh = 1, None
        elif sl is not None and c[t] < l[sl]:
            rows.append((t, -1, "MSS" if trend == 1 else "BOS" if trend == -1 else "?", l[sl],
                         h[sl:t + 1].max()))
            trend, sl = -1, None
    return pd.DataFrame(rows, columns=["i", "side", "kind", "level", "extreme"])


def first_hit(hi, lo, j0: int, side: int, stop: float, target: float, cap: int = 6000):
    """+1 cible d'abord, -1 stop d'abord (les deux dans la même bougie = stop), 0 ni l'un ni
    l'autre avant ``cap`` bougies."""
    j, size, n = j0, 64, min(len(hi), j0 + cap)
    while j < n:
        e = min(j + size, n)
        s = lo[j:e] <= stop if side > 0 else hi[j:e] >= stop
        g = hi[j:e] >= target if side > 0 else lo[j:e] <= target
        a = s | g
        if a.any():
            q = int(a.argmax())
            return -1 if s[q] else 1
        j, size = e, size * 2
    return 0


def _trade(px, end_ns, h1, side, entry, stop):
    """Résultat en R d'une entrée à la clôture ``end_ns``, cibles 1 R et 2 R, lu sur le 1h."""
    risk = (entry - stop) * side
    if not risk > 0:
        return np.nan, np.nan
    j = int(np.searchsorted(h1["t"], end_ns))
    out = []
    for r in (1, 2):
        x = first_hit(h1["h"], h1["l"], j, side, stop, entry + side * r * risk)
        out.append(np.nan if x == 0 else (r if x > 0 else -1))
    return tuple(out)


def _ns(idx) -> np.ndarray:
    return pd.DatetimeIndex(idx).tz_convert("UTC").as_unit("ns").asi8


def study(h1: pd.DataFrame, hours: int, k: int = 3, offset: int = 0, trades: bool = True,
          kinds=("MSS",), df: pd.DataFrame | None = None) -> pd.DataFrame:
    """Une ligne par MSS, avec ce qui a suivi."""
    df = resample(h1, hours, offset) if df is None else df
    ev = structure_breaks(df, k)
    if ev.empty:
        return ev
    ev["next_same"] = np.where(ev["side"].shift(-1).isna(), np.nan,
                               (ev["side"].shift(-1) == ev["side"]).astype(float))
    ev["next_i"] = ev["i"].shift(-1)
    ev = ev[ev["kind"].isin(kinds)].reset_index(drop=True)
    c, hi, lo = (df[x].values for x in ("close", "high", "low"))
    a = atr(df).values
    vr = (df["volume"] / df["volume"].rolling(20).mean()).values
    end = _ns(df["end"])
    year = pd.DatetimeIndex(df["end"]).year.values
    n = len(df)
    # témoin distance : plus fort retour en clôture (en ATR) sur les h bougies suivantes, partout
    ctrl = {}
    for hz in HORIZONS:
        fmin = pd.Series(c[::-1]).rolling(hz).min().values[::-1]
        fmax = pd.Series(c[::-1]).rolling(hz).max().values[::-1]
        dn, up = np.full(n, np.nan), np.full(n, np.nan)
        dn[:-1] = (c[:-1] - fmin[1:]) / a[:-1]
        up[:-1] = (fmax[1:] - c[:-1]) / a[:-1]
        for y in np.unique(year):
            for s, v in ((1, dn), (-1, up)):
                x = v[(year == y) & np.isfinite(v)]
                ctrl[hz, y, s] = np.sort(x)
        if hz == 30:                              # témoin de la position à la fin de l'horizon
            x30 = np.full(n, np.nan)
            x30[:-30] = (c[:-30] - c[30:]) / a[:-30]
            for y in np.unique(year):
                for s in (1, -1):
                    x = s * x30[(year == y) & np.isfinite(x30)]
                    ctrl["fin", y, s] = np.sort(x)

    def _ctl(key, q, s, d):
        x = ctrl[key, year[q], s]
        return np.searchsorted(x, d, "right") / len(x) if len(x) else np.nan

    H = {"t": _ns(h1.index), "h": h1["high"].values, "l": h1["low"].values}
    rows = []
    for e in ev.itertuples():
        t, s, L = e.i, e.side, e.level
        r = {"end": df["end"].iloc[t], "side": s, "level": L, "extreme": e.extreme,
             "next_same": e.next_same, "dist": (c[t] - L) * s / a[t], "volr": vr[t],
             "risk_atr": (c[t] - e.extreme) * s / a[t]}
        fut = (c[t + 1:t + 31] - L) * s
        back = np.flatnonzero(fut < 0)
        j = back[0] + 1 if len(back) else np.inf
        wick = np.flatnonzero((lo[t + 1:t + 31] <= L) if s > 0 else (hi[t + 1:t + 31] >= L))
        r["retest30"] = float(len(wick) > 0) if len(fut) == 30 else np.nan
        r["back"] = j
        for hz in HORIZONS:
            full = len(fut) >= hz
            r[f"rep{hz}"] = float(j <= hz) if full else np.nan
            x = ctrl[hz, year[t], s]
            r[f"ctl{hz}"] = 1 - np.searchsorted(x, r["dist"], "right") / len(x) \
                if full and len(x) else np.nan
        if trades:
            for m in (0, 1, 2):                    # entrer après 1, 2 ou 3 clôtures tenues
                q = t + m
                ok = q < n and (c[t:q + 1] * s > L * s).all() and (c[t:q + 1] * s > e.extreme * s).all()
                if m and q < n:
                    # stop déjà touché pendant l'attente : pas d'entrée
                    ok = ok and ((lo[t + 1:q + 1] > e.extreme).all() if s > 0
                                 else (hi[t + 1:q + 1] < e.extreme).all())
                r[f"hold{m}"] = float(ok) if q < n else np.nan
                r1, r2 = _trade(c, end[q], H, s, c[q], e.extreme) if ok else (np.nan, np.nan)
                r[f"r1_{m}"], r[f"r2_{m}"] = r1, r2
                # une fois entré : reprise sous 12 et position à 30 bougies, contre le trait quelconque
                d, f = (c[q] - L) * s / a[q] if q < n else np.nan, (c[q + 1:q + 31] - L) * s
                full = ok and len(f) == 30
                r[f"in_rep{m}"] = float((f[:12] < 0).any()) if full else np.nan
                r[f"in_repc{m}"] = 1 - _ctl(12, q, s, d) if full else np.nan
                r[f"in_end{m}"] = float(f[-1] > 0) if full else np.nan
                r[f"in_endc{m}"] = _ctl("fin", q, s, d) if full else np.nan
                r[f"cost{m}"] = (c[q] - c[t]) * s / a[t] if ok else np.nan
        rows.append(r)
    out = pd.DataFrame(rows)
    if trades and hours < 24:                      # tendance 1D connue à la clôture du MSS
        d1 = resample(h1, 24)
        b = structure_breaks(d1, k)
        if len(b) and len(out):
            x = np.searchsorted(_ns(d1["end"])[b["i"].values], _ns(out["end"]), "right") - 1
            out["avec_1d"] = np.where(x >= 0, (b["side"].values[x] == out["side"]).astype(float),
                                      np.nan)
    return out


def wait_close(h1: pd.DataFrame, hours: int, period: int, k: int = 3) -> pd.DataFrame:
    """MSS en ``hours`` h puis attente de la prochaine clôture d'une bougie de ``period`` heures, pour
    chaque heure de clôture possible (``shift``). shift 0 = vraie clôture (0h UTC pour 24 h)."""
    df = resample(h1, hours)
    ev = structure_breaks(df, k)
    nxt = (ev["side"].shift(-1) == ev["side"]).where(ev["side"].shift(-1).notna())
    ev["next_same"], ev["next_i"] = nxt.astype(float), ev["i"].shift(-1)
    ev = ev[ev["kind"] == "MSS"]
    c, hi, lo = (df[x].values for x in ("close", "high", "low"))
    end = _ns(df["end"])
    hh = (end // 3_600_000_000_000).astype(int)
    H = {"t": _ns(h1.index), "h": h1["high"].values, "l": h1["low"].values}
    n, rows, stamps = len(df), [], list(df["end"])
    for e in ev.itertuples():
        t, s, L = e.i, e.side, e.level
        for sh in range(0, period, hours):
            q = t + ((sh - hh[t]) % period) // hours
            if q >= n or hh[q] % period != sh:       # trou de données
                continue
            ok = c[q] * s > L * s and (q == t or ((lo[t + 1:q + 1] > e.extreme).all() if s > 0
                                                  else (hi[t + 1:q + 1] < e.extreme).all()))
            r1, r2 = _trade(c, end[q], H, s, c[q], e.extreme) if ok else (np.nan, np.nan)
            f = (c[q + 1:q + 1 + 12] - L) * s
            rows.append({"end": stamps[t], "shift": sh, "wait": q - t, "hold": float(ok),
                         "r1": r1, "r2": r2, "next_same": e.next_same if e.next_i > q else np.nan,
                         "rep": float((f < 0).any()) if ok and len(f) == 12 else np.nan})
    return pd.DataFrame(rows)


def acceptance_control(h1: pd.DataFrame, horizon: int = 30, window: int = 180) -> pd.DataFrame:
    """La règle « 2 clôtures au-delà d'une borne de range » (``rules_study.study_acceptance``, 4h),
    refaite avec le témoin de distance qui lui manquait : où finit le prix par rapport à un trait
    quelconque situé à la même distance ?"""
    from . import structure as S
    df = resample(h1, 4)
    a, c, n = atr(df).values, df["close"].values, len(df)
    year = pd.DatetimeIndex(df["end"]).year.values
    x = np.full(n, np.nan)
    x[:-horizon] = (c[:-horizon] - c[horizon:]) / a[:-horizon]
    rows = []
    for i in range(window, n - horizon - 1, horizon):
        hist = df.iloc[i - window:i]
        rng = S.find_range(hist)
        if rng is None or rng.height_pct < 0.03:
            continue
        q = i - 1
        z = x[(year == year[q]) & np.isfinite(x)]
        for level, side, s in ((rng.high, "above", 1), (rng.low, "below", -1)):
            acc = S.acceptance(hist, level, side, min_closes=2, lookback=10)
            if acc["accepted"] or acc["wicked_only"]:
                d = (c[q] - level) * s / a[q]
                rows.append({"end": df["end"].iloc[q], "accepted": float(acc["accepted"]), "dist": d,
                             "fin": float((c[q + horizon] - level) * s > 0),
                             "trait": float((s * z < d).mean())})
    return pd.DataFrame(rows)


# --------------------------------------------------------------------- statistiques

def boot(d: pd.DataFrame, fn, n: int = 600, seed: int = 1) -> tuple:
    """Estimation et IC 95 % par rééchantillonnage de **mois entiers** (les MSS voisins et les
    actifs entre eux ne sont pas indépendants)."""
    g = [x for _, x in d.groupby(pd.DatetimeIndex(d["end"]).strftime("%Y-%m"))]
    # tableaux numpy : bien plus rapide que concat de DataFrame
    cols = list(d.select_dtypes("number").columns)
    A = [x[cols].to_numpy(float) for x in g]
    ix = {x: i for i, x in enumerate(cols)}
    f = lambda M: fn(lambda name: M[:, ix[name]])
    rng = np.random.default_rng(seed)
    with np.errstate(all="ignore"):
        v = [f(np.concatenate([A[i] for i in rng.integers(0, len(A), len(A))])) for _ in range(n)]
    return (float(f(np.concatenate(A))), *np.nanpercentile(v, [2.5, 97.5]))


def pct(x) -> str:
    x = pd.Series(x).dropna()
    lo, hi = wilson(int(x.sum()), len(x))
    return f"{100 * x.mean():.0f} % [{100 * lo:.0f}–{100 * hi:.0f}] n={len(x)}"


# --------------------------------------------------------------------- lots de calcul

def _job(a):
    kind, sym, tf, k, x, cache = a
    h1 = load(sym, cache)
    hr = TF_H[tf]
    if kind == "main":
        out = study(h1, hr, k)
    elif kind == "null":
        df = resample(h1, hr)
        out = study(h1, hr, k, trades=False, df=shuffle_bars(df, np.random.default_rng(x)))
    elif kind == "accept":
        out = acceptance_control(h1)
    elif kind == "offset":
        out = study(h1, hr, k, offset=x)
    else:
        out = wait_close(h1, hr, x, k)
    return a, out.assign(sym=sym, tf=tf, k=k, x=x)


def run(cache: str, symbols=tuple(STARTS), workers: int | None = None) -> dict:
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda s: load(s, cache), symbols))
    jobs = [("main", s, tf, k, 0, cache) for s in symbols for tf in TF_H for k in (2, 3, 5)]
    jobs += [("null", s, tf, 3, x, cache) for s in symbols for tf in TF_H
             for x in range({"1h": 2, "4h": 6, "1d": 24}[tf])]
    jobs += [("offset", s, "1d", 3, x, cache) for s in symbols for x in range(24)]
    jobs += [("offset", s, "4h", 3, x, cache) for s in symbols for x in range(4)]
    jobs += [("wait", s, tf, 3, p, cache) for s in symbols
             for tf, p in (("4h", 24), ("1h", 4), ("1h", 24), ("1d", 168))]
    jobs += [("accept", s, "4h", 3, 0, cache) for s in symbols]
    jobs.sort(key=lambda j: (j[2] != "1h", j[2] != "4h"))
    out: dict = {}
    with ProcessPoolExecutor(workers or os.cpu_count()) as pool:
        for a, d in pool.map(_job, jobs):
            out.setdefault(a[0], []).append(d)
    return {x: pd.concat(v, ignore_index=True) for x, v in out.items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cache", required=True, help="dossier des bougies et des résultats")
    args = ap.parse_args()
    res = run(args.cache)
    for name, d in res.items():
        d.to_parquet(os.path.join(args.cache, f"mss_{name}.parquet"))
    report(res)


def report(res: dict) -> None:
    m = res["main"]
    for scope in ("BTC", "4 actifs"):
        q = m[m["k"] == 3]
        q = q[q["sym"] == "BTC/USDT"] if scope == "BTC" else q
        print(f"\n===== {scope}, pivots de 3 bougies")
        for tf, g in q.groupby("tf"):
            nul = res["null"]
            nul = nul[(nul["tf"] == tf) & ((scope != "BTC") | (nul["sym"] == "BTC/USDT"))]
            print(f"\n{tf} : n={len(g)}  vrai shift {pct(g['next_same'])}  "
                  f"(marché mélangé {100 * nul['next_same'].mean():.0f} %)  retest en mèche sous 30 : "
                  f"{pct(g['retest30'])}")
            for h in HORIZONS:
                print(f"   repris en clôture sous {h:>2} : {pct(g[f'rep{h}'])}   trait quelconque "
                      f"{100 * g[f'ctl{h}'].mean():.0f} %")
            for j in (0, 1, 2):
                r1 = boot(g, lambda c: np.nanmean(c(f"r1_{j}")))
                r2 = boot(g, lambda c: np.nanmean(c(f"r2_{j}")))
                print(f"   entrée après {j + 1} clôture(s) : tenue {pct(g[f'hold{j}'])}  1R "
                      f"{r1[0]:+.2f} [{r1[1]:+.2f};{r1[2]:+.2f}]  2R {r2[0]:+.2f} [{r2[1]:+.2f};"
                      f"{r2[2]:+.2f}]  prix perdu médian {g[f'cost{j}'].median():+.2f} ATR")
            for lab, z in (("2e clôture tient", g[g["hold1"] == 1]), ("2e clôture perdue", g[g["hold1"] == 0])):
                print(f"   {lab:18s} → vrai shift {pct(z['next_same'])}")
    report_contrasts(res)
    report_robust(res)
    report_closes(res)


def report_robust(res: dict) -> None:
    """Ce qui pourrait fausser le résultat : pivots, sous-périodes, sens, tendance 1D, séance."""
    m, nul = res["main"], res["null"]
    line = lambda n, z: print(f"      {n:26s} n={len(z):5d}  shift {100 * z['next_same'].mean():.0f} %  "
                              f"repris sous 6 {100 * z['rep6'].mean():.0f} % (trait "
                              f"{100 * z['ctl6'].mean():.0f} %)  2R après 1 / 2 / 3 clôtures "
                              + " / ".join(f"{z[f'r2_{j}'].mean():+.2f}" for j in (0, 1, 2)))
    for scope in ("BTC", "4 actifs"):
        f = lambda d: d[d["sym"] == "BTC/USDT"] if scope == "BTC" else d
        for tf in ("4h", "1d", "1h"):
            a = f(m[m["tf"] == tf])
            g = a[a["k"] == 3]
            print(f"\n===== {scope} {tf} : une fois entré, niveau repris sous 12 et position à 30 bougies")
            for j in (0, 1, 2):
                v = [100 * g[f"{x}{j}"].mean() for x in ("in_rep", "in_repc", "in_end", "in_endc")]
                e = boot(g, lambda c: np.nanmean(c(f"in_end{j}") - c(f"in_endc{j}")), 300)
                print(f"      {j + 1} clôture(s) : repris {v[0]:.0f} % (trait {v[1]:.0f} %)  encore du bon "
                      f"côté {v[2]:.0f} % (trait {v[3]:.0f} %), écart {100 * e[0]:+.0f} pts "
                      f"[{100 * e[1]:+.0f};{100 * e[2]:+.0f}]")
            dif = lambda c: 100 * (np.nanmean(c("next_same")[c("rep1") == 0])
                                   - np.nanmean(c("next_same")[c("rep1") == 1]))
            print("      2e clôture tenue − perdue, vrai shift : {:+.0f} pts [{:+.0f};{:+.0f}]".format(
                *boot(g, dif, 300)), " marché mélangé {:+.0f} pts".format(
                boot(f(nul[nul["tf"] == tf]), dif, 2)[0]))
            for j in (1, 2):
                # même MSS, on ne garde que ceux où l'attente aboutit à une entrée
                x = boot(g, lambda c: np.nanmean(c(f"r2_{j}")) - np.nanmean(c("r2_0")), 300)
                print(f"      attendre {j + 1} clôtures − 1 : {x[0]:+.2f} R [{x[1]:+.2f};{x[2]:+.2f}]")
            for k in (2, 5):
                line(f"pivots {k}", a[a["k"] == k])
            t = pd.DatetimeIndex(g["end"])
            line("avant 2022", g[t.year < 2022]); line("depuis 2022", g[t.year >= 2022])
            line("haussier", g[g["side"] > 0]); line("baissier", g[g["side"] < 0])
            line("cassure ≥ 0,5 ATR", g[g["dist"] >= .5]); line("cassure < 0,2 ATR", g[g["dist"] < .2])
            line("volume ≥ 2×", g[g["volr"] >= 2]); line("volume < 1×", g[g["volr"] < 1])
            if tf != "1d":
                line("avec la structure 1D", g[g["avec_1d"] == 1])
                line("contre la structure 1D", g[g["avec_1d"] == 0])
                we = (t - pd.Timedelta(hours=1)).dayofweek >= 5
                line("week-end (UTC)", g[we]); line("semaine", g[~we])


def report_contrasts(res: dict) -> None:
    """Les écarts qui répondent aux questions, chacun avec son intervalle (mois rééchantillonnés)."""
    w, m = res["wait"], res["main"]
    m = m[m["k"] == 3].copy()
    t = pd.DatetimeIndex(m["end"])
    m["h"], m["we"] = t.hour, ((t - pd.Timedelta(hours=1)).dayofweek >= 5).astype(float)
    dif = lambda x, on: lambda c: np.nanmean(c(x)[on(c)]) - np.nanmean(c(x)[~on(c)])
    fr = lambda v, u=100: f"{u * v[0]:+.2f} [{u * v[1]:+.2f};{u * v[2]:+.2f}]"
    for scope in ("BTC", "4 actifs"):
        f = lambda d: d[d["sym"] == "BTC/USDT"] if scope == "BTC" else d
        print(f"\n===== {scope} : écarts directs")
        for tf, p in (("4h", 24), ("1h", 4), ("1h", 24), ("1d", 168)):
            g = f(w[(w["tf"] == tf) & (w["x"] == p)])
            g = g[g["shift"] % 24 == 0] if p == 168 else g
            true = 96 if p == 168 else 0                # lundi 0h UTC = 96 h après jeudi 0h (epoch)
            on = lambda c: c("shift") == true
            held = g[g["hold"] == 1]
            print(f"   MSS {tf}, vraie clôture {p} h − fausses : 2R {fr(boot(g, dif('r2', on), 400), 1)}"
                  f"  shift {fr(boot(held, dif('next_same', on), 400))} pts"
                  f"  reprise {fr(boot(held, dif('rep', on), 400))} pts")
        for tf in ("4h", "1h"):
            g = f(m[m["tf"] == tf])
            for lab, on in (("clôt à 0h UTC − autres", lambda c: c("h") == 0),
                            ("week-end − semaine", lambda c: c("we") == 1)):
                print(f"   MSS {tf} {lab} : shift {fr(boot(g, dif('next_same', on), 400))} pts  repris "
                      f"sous 6 {fr(boot(g, dif('rep6', on), 400))} pts  2R "
                      f"{fr(boot(g, dif('r2_0', on), 400), 1)}")
        for acc in (1.0, 0.0):
            g = f(res["accept"])
            g = g[g["accepted"] == acc]
            e = boot(g, lambda c: np.nanmean(c("fin") - c("trait")), 400)
            print(f"   borne de range 4h, {'2 clôtures' if acc else 'mèche seule'} (n={len(g)}, à "
                  f"{g['dist'].median():.1f} ATR) : au-delà 30 bougies plus tard "
                  f"{100 * g['fin'].mean():.0f} %, trait à même distance {100 * g['trait'].mean():.0f} %"
                  f", écart {fr(e)} pts")


def report_closes(res: dict) -> None:
    """La clôture du jour (et ses fausses jumelles), l'heure du MSS, les bougies décalées."""
    ev = res["main"]
    ev = ev[ev["k"] == 3]
    fr = lambda v: f"{v[0]:+.2f} [{v[1]:+.2f};{v[2]:+.2f}]"
    r2 = lambda c: np.nanmean(c("r2"))
    for scope in ("BTC", "4 actifs"):
        f = lambda d: d[d["sym"] == "BTC/USDT"] if scope == "BTC" else d
        print(f"\n===== {scope} : attendre la clôture d'une bougie supérieure (0 = la vraie)")
        for (tf, p), g in f(res["wait"]).groupby(["tf", "x"]):
            print(f"\nMSS {tf}, clôture de {p} h")
            for sh, z in g.groupby("shift"):
                if p == 168 and sh % 24:
                    continue
                print(f"   +{sh:>3} h UTC : tenue {100 * z['hold'].mean():.0f} %  reprise sous 12 "
                      f"{100 * z['rep'].mean():.0f} %  shift si tenue {pct(z[z['hold'] == 1]['next_same'])}"
                      f"  si perdue {pct(z[z['hold'] == 0]['next_same'])}  2R {fr(boot(z, r2, 300))}")
        print(f"\n===== {scope} : MSS selon l'heure UTC de clôture de sa bougie")
        for tf in ("4h", "1h"):
            g = f(ev[ev["tf"] == tf])
            for h, z in g.groupby(pd.DatetimeIndex(g["end"]).hour):
                print(f"   {tf} {h:>2} h : shift {pct(z['next_same'])}  repris sous 6 "
                      f"{100 * z['rep6'].mean():.0f} % (trait {100 * z['ctl6'].mean():.0f} %)  "
                      f"2R {z['r2_0'].mean():+.2f}")
        print(f"\n===== {scope} : mêmes bougies, clôture décalée")
        for (tf, off), z in f(res["offset"]).groupby(["tf", "x"]):
            print(f"   {tf} +{off:>2} h : shift {pct(z['next_same'])}  repris sous 6 "
                  f"{100 * z['rep6'].mean():.0f} % (trait {100 * z['ctl6'].mean():.0f} %)  "
                  f"1R {z['r1_0'].mean():+.2f}  2R {z['r2_0'].mean():+.2f}")


if __name__ == "__main__":
    main()
