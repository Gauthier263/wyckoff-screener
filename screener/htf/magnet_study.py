"""magnet_study.py — les amas de liquidations attirent-ils le prix ? (23/12/2026)

Deux tests, avec le même témoin : le **niveau miroir**, à la même distance (en log) de l'autre
côté du prix. Si l'amas aimante, il est touché avant son miroir nettement plus d'une fois sur deux.

1. `test_references` : les amas « pending » des cartes Hyblock publiées par CrypNuevo.
2. `test_reconstruction` : notre carte (`liqmap`), rejouée chaque jour : le côté le plus chargé
   donne-t-il le sens du prochain mouvement de ±x % ?

`python -m screener.htf.magnet_study` ; résultats commentés dans `research/liquidation_magnet.md`.
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from . import liqmap as L
from . import references as R
from .forecasts import first_hit


def wilson(k: int, n: int, z: float = 1.96) -> tuple:
    """Intervalle de Wilson à 95 % (pur)."""
    if not n:
        return (0.0, 1.0)
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def near_edge(cluster: dict, price: float) -> "tuple | None":
    """(bord de l'amas le plus proche du prix, sens) ; None si le prix est déjà dedans (pur)."""
    lo, hi = float(cluster["low"]), float(cluster["high"])
    if price < lo:
        return lo, 1
    if price > hi:
        return hi, -1
    return None


def magnet_vs_mirror(h1: pd.DataFrame, asof, level: float, days: float = 30) -> "dict | None":
    """Amas ou miroir : lequel est touché d'abord, et chacun est-il touché avant l'horizon (pur)."""
    t0 = pd.Timestamp(asof)
    past = h1[h1.index + pd.Timedelta(hours=1) <= t0]
    if past.empty:
        return None
    px = float(past["close"].iloc[-1])
    mirror = px * px / level
    up, dn = max(level, mirror), min(level, mirror)
    # première bougie entièrement postérieure à la carte : pas de contact antérieur compté
    hit, hrs = first_hit(h1, t0.ceil("h"), up, dn, days)
    first = None if hit in ("aucun", "indéterminé") else (hit == "haut") == (level > px)
    fut = h1[(h1.index >= t0.ceil("h")) & (h1.index < t0 + pd.Timedelta(days=days))]
    touched = lambda x: bool((fut["high"] >= x).any() if x > px else (fut["low"] <= x).any())
    return {"prix": px, "niveau": level, "dist": level / px - 1, "amas_d_abord": first,
            "heures": hrs, "amas_touche": touched(level), "miroir_touche": touched(mirror)}


def test_references(h1: pd.DataFrame, refs=None, days: float = 30, min_dist: float = 0.003) -> pd.DataFrame:
    """Une ligne par amas « pending » hors du prix."""
    rows = []
    for r in refs if refs is not None else R.REFERENCES:
        t0 = pd.Timestamp(r["asof"])
        past = h1[h1.index + pd.Timedelta(hours=1) <= t0]
        if past.empty:
            continue
        for c in r.get("clusters", []):
            e = near_edge(c, float(past["close"].iloc[-1])) if c["status"] == "pending" else None
            if e is None:
                continue
            m = magnet_vs_mirror(h1, t0, e[0], days)
            if m and abs(m["dist"]) >= min_dist:
                rows.append({"asof": r["asof"][:16], "kind": r["kind"], "rang1": c.get("rank") == 1,
                             "cote": "haut" if e[1] > 0 else "bas", **m})
    return pd.DataFrame(rows)


def p_near(near: float, far: float, price: float) -> float:
    """Marche au hasard : chance de toucher `near` avant `far`, de l'autre côté du prix (pur)."""
    a, b = abs(np.log(near / price)), abs(np.log(far / price))
    return b / (a + b)


def near_vs_far(h1: pd.DataFrame, t0, price: float, up: float, dn: float, days: float = 30) -> dict:
    """Amas du dessus contre amas du dessous : le plus proche est-il touché d'abord ? (pur)"""
    near, far = (up, dn) if up / price < price / dn else (dn, up)
    hit, _ = first_hit(h1, pd.Timestamp(t0).ceil("h"), up, dn, days)
    first = None if hit in ("aucun", "indéterminé") else (hit == "haut") == (near == up)
    return {"near": near, "far": far, "p_hasard": p_near(near, far, price), "proche_d_abord": first,
            "ratio": abs(np.log(far / price)) / abs(np.log(near / price))}


def test_pairs(h1: pd.DataFrame, refs=None, days: float = 30, min_dist: float = 0.003) -> pd.DataFrame:
    """Une ligne par carte qui a un amas « pending » de chaque côté : le plus proche de chaque côté."""
    rows = []
    for r in refs if refs is not None else R.REFERENCES:
        t0 = pd.Timestamp(r["asof"])
        past = h1[h1.index + pd.Timedelta(hours=1) <= t0]
        if past.empty:
            continue
        px, side = float(past["close"].iloc[-1]), {1: [], -1: []}
        for c in r.get("clusters", []):
            e = near_edge(c, px) if c["status"] == "pending" else None
            if e and abs(e[0] / px - 1) >= min_dist:
                side[e[1]].append((abs(e[0] / px - 1), e[0], c.get("rank") == 1))
        if side[1] and side[-1]:
            u, d = min(side[1]), min(side[-1])
            m = near_vs_far(h1, t0, px, u[1], d[1], days)
            n, f = (u, d) if m["near"] == u[1] else (d, u)
            rows.append({"asof": r["asof"][:16], "prix": px, **m,
                         "dense": "proche" if n[2] and not f[2] else "loin" if f[2] and not n[2] else "?"})
    return pd.DataFrame(rows)


def peaks(m: dict, reach: float = 0.10, inner: float = 0.01) -> "tuple | None":
    """Pic d'amas de chaque côté : (prix haut, masse, prix bas, masse) (pur)."""
    g, p = np.asarray(m["grid"]), float(m["price"])
    s, l = np.asarray(m["liq_short"], float), np.asarray(m["liq_long"], float)
    a = np.where((g > p * (1 + inner)) & (g <= p * (1 + reach)), s, 0)
    b = np.where((g < p * (1 - inner)) & (g >= p * (1 - reach)), l, 0)
    if a.max() <= 0 or b.max() <= 0:
        return None
    return float(g[a.argmax()]), float(a.max()), float(g[b.argmax()]), float(b.max())


def _peaks(args):
    m = L.build_map(*args, step_pct=0.002)
    k = peaks(m)
    return (*k, float(m["price"])) if k else None


def test_peaks(h1, df, oi, delta, step: int = 6, lookback: int = 180, workers: int = 4) -> pd.DataFrame:
    """Carte reconstruite : pic proche contre pic éloigné, et lequel est le plus dense."""
    idx = list(range(lookback, len(df), step))
    jobs = [(df.iloc[i - lookback:i], oi.iloc[i - lookback:i], delta.iloc[i - lookback:i]) for i in idx]
    with ProcessPoolExecutor(workers) as ex:
        out = list(ex.map(_peaks, jobs, chunksize=8))
    rows = []
    for i, k in zip(idx, out):
        if k:
            u, mu, d, md, px = k
            m = near_vs_far(h1, df.index[i], px, u, d)
            rows.append({"t": df.index[i], **m, "dense": "proche" if (mu > md) == (m["near"] == u) else "loin"})
    return pd.DataFrame(rows).set_index("t")


def skew(m: dict, reach: float = 0.08, inner: float = 0.005) -> float:
    """(masse au-dessus − masse au-dessous) / total, entre `inner` et `reach` du prix (pur)."""
    g, p = np.asarray(m["grid"]), float(m["price"])
    up = float(np.asarray(m["liq_short"])[(g > p * (1 + inner)) & (g <= p * (1 + reach))].sum())
    dn = float(np.asarray(m["liq_long"])[(g < p * (1 - inner)) & (g >= p * (1 - reach))].sum())
    return (up - dn) / (up + dn) if up + dn > 0 else 0.0


def report_pairs(T: pd.DataFrame, name: str, blocks: bool = False) -> None:
    T = T.dropna(subset=["proche_d_abord"])
    for lab, g in (("toutes", T), ("proche = plus dense", T[T.dense == "proche"]),
                   ("éloigné = plus dense", T[T.dense == "loin"]), ("éloigné ≥ 1,5 × plus loin", T[T.ratio >= 1.5])):
        if len(g):
            ok = g.proche_d_abord.astype(float)
            lo, hi = block_ci(ok) if blocks else wilson(int(ok.sum()), len(g))
            print(f"{name}, {lab:26s} proche d'abord {int(ok.sum())}/{len(g)} = {ok.mean():.0%} "
                  f"(IC {lo:.0%}-{hi:.0%}) ; hasard à ces distances {g.p_hasard.mean():.0%}")


def _one(args):
    df, oi, delta, reach = args
    return skew(L.build_map(df, oi, delta, step_pct=0.002), reach)


def test_reconstruction(h1, df, oi, delta, reach: float = 0.08, step: int = 6, lookback: int = 180,
                        moves=(0.02, 0.03, 0.05), workers: int = 4) -> pd.DataFrame:
    """Une ligne par `step` barres 4h : asymétrie de la carte figée, puis premier ±x % touché."""
    idx = list(range(lookback, len(df), step))
    jobs = [(df.iloc[i - lookback:i], oi.iloc[i - lookback:i], delta.iloc[i - lookback:i], reach) for i in idx]
    with ProcessPoolExecutor(workers) as ex:
        sk = list(ex.map(_one, jobs, chunksize=8))
    rows = []
    for i, s in zip(idx, sk):
        t, p = df.index[i], float(df["close"].iloc[i - 1])
        row = {"t": t, "skew": s, "ret30j": p / float(df["close"].iloc[i - lookback]) - 1}
        for x in moves:
            h, _ = first_hit(h1, t, p * (1 + x), p / (1 + x), 30)
            row[f"m{x}"] = {"haut": 1, "bas": -1}.get(h, 0)
        rows.append(row)
    return pd.DataFrame(rows).set_index("t")


def block_ci(ok: pd.Series, block: int = 14, n: int = 4000, seed: int = 0) -> tuple:
    """IC 95 % d'un taux par bootstrap de blocs : les jours voisins partagent la même issue (pur)."""
    a, rng = ok.to_numpy(float), np.random.default_rng(seed)
    if len(a) <= block:
        return (0.0, 1.0)
    s = rng.integers(0, len(a) - block + 1, (n, int(np.ceil(len(a) / block))))
    m = a[(s[..., None] + np.arange(block)).reshape(n, -1)[:, :len(a)]].mean(1)
    return tuple(np.quantile(m, [0.025, 0.975]))


def main():
    from .. import data as D
    from .replay import fetch_ohlcv_range
    now = pd.Timestamp.now(tz="UTC")
    start = pd.Timestamp("2025-12-20", tz="UTC")
    ex = D.get_exchange("binance")
    h1 = fetch_ohlcv_range(ex, "BTC/USDT", "1h", start, now)
    T = test_references(h1)
    pd.set_option("display.width", 200, "display.max_rows", 80)
    print(T.round(3).to_string(index=False))
    groups = {"tous": T, "le plus dense": T[T.rang1], "au-dessus": T[T.cote == "haut"],
              "au-dessous": T[T.cote == "bas"], "le plus dense, au-dessus": T[T.rang1 & (T.cote == "haut")],
              "à moins de 5 %": T[T.dist.abs() < .05]}
    for k, g in groups.items():
        d = g.dropna(subset=["amas_d_abord"])
        w, n = int(d.amas_d_abord.sum()), len(d)
        lo, hi = wilson(w, n)
        print(f"{k:26s} amas avant miroir {w}/{n} = {w / max(n, 1):.0%} (IC {lo:.0%}-{hi:.0%}) ; "
              f"touché 30 j : amas {g.amas_touche.mean():.0%}, miroir {g.miroir_touche.mean():.0%}")
    df = fetch_ohlcv_range(ex, "BTC/USDT", "4h", start, now).iloc[:-1]
    oi = D.fetch_coinalyze_oi("BTC/USDT", "4h", start=start, end=now, usd=False)
    delta = D.fetch_perp_taker_delta("BTC/USDT", "4h", start=start, end=now)
    oi = oi.iloc[:, 0] if isinstance(oi, pd.DataFrame) else oi
    ok = df.index.intersection(oi.dropna().index).intersection(delta.dropna().index)
    df, oi, delta = df.loc[ok], oi.loc[ok], delta.loc[ok]
    P = test_pairs(h1)
    print("\n" + P.round(3).to_string(index=False))
    report_pairs(P, "Hyblock")
    report_pairs(test_peaks(h1, df, oi, delta), "carte reconstruite", True)
    print(f"\nreconstruction : {len(df)} bougies 4h depuis {df.index[0]}")
    for reach in (0.05, 0.08, 0.12):
        X = test_reconstruction(h1, df, oi, delta, reach)
        for x in (0.02, 0.03, 0.05):
            for q, lab in ((0.0, "tous"), (0.5, "moitié la plus asymétrique")):
                Y = X[(X[f"m{x}"] != 0) & (X["skew"].abs() >= X["skew"].abs().quantile(q))]
                hit = np.sign(Y["skew"]) == Y[f"m{x}"]
                lo, hi = block_ci(hit)
                print(f"portée {reach:.0%}, ±{x:.0%}, {lab:27s} n={len(Y)} côté chargé d'abord {hit.mean():.0%} "
                      f"(IC blocs {lo:.0%}-{hi:.0%}) ; carburant au-dessus {np.mean(Y['skew'] > 0):.0%} ; "
                      f"hausse d'abord {np.mean(Y[f'm{x}'] > 0):.0%}")


if __name__ == "__main__":
    main()
