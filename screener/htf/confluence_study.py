"""confluence_study.py — la confluence fait-elle le retournement ? Mesure (17/12/2026).

Thèse de Gauthier : « ce sont les confluences qui déterminent un retournement ». Les études
publiques trouvées ne montrent pas d'avantage pour un order block ou un FVG pris seul face à un
rectangle placé au hasard. Ici, on mesure le **nombre de familles** qui se superposent.

Protocole (sans regard vers le futur) :
- dates d'observation espacées de l'horizon (observations indépendantes, cf.
  `research/structure_rules.md`, correction n° 1) ;
- à chaque date, avec les seules données passées : niveaux des familles automatisables de
  `screener.confluence` (order block, FVG, Fibonacci de la dernière jambe, EMA 20/50 4h et 1D,
  pools de liquidité, volume profile, VWAP ancré sur l'extrême de la fenêtre) ; la famille
  Wyckoff (niveaux d'analyste) n'est pas automatisable et n'entre pas ;
- zones = cœurs de score ≥ 1 entre 0,3 et 4 ATR du prix ; **témoin** = une bande de même largeur,
  du même côté, à distance comparable, de score 0 ;
- issue après la première touche : **réaction** = le prix s'écarte d'1 ATR de la zone (vers
  l'opposé) avant une clôture à plus de 0,5 ATR au-delà de son côté lointain ; sinon échec ;
  non tranché à l'horizon = compté à part.

`python -m screener.htf.confluence_study --symbols BTC/USDT ETH/USDT --years 6`
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from .. import confluence as C
from ..features import atr as _atr
from .rules_study import wilson

FAMS_AUTO = ("ob", "fvg", "fib", "ema", "liq", "vp", "vwap")


def levels_at(df: pd.DataFrame, i: int, look: int = 180) -> list[C.Level]:
    """Niveaux connus à la clôture de la barre ``i`` (données ≤ i seulement)."""
    past = df.iloc[max(0, i - look + 1):i + 1]
    full = df.iloc[:i + 1]
    lv: list[C.Level] = []
    lv += C.order_blocks(full.iloc[-look - 20:], lookback=look, bos=False)
    lv += C.fair_value_gaps(past, lookback=120, partial=False)   # règle du 17/12
    lv += C.liquidity_pools(full, lookback=120, swing=2)
    hi_ts, lo_ts = past["high"].idxmax(), past["low"].idxmin()
    hi, lo = float(past["high"].max()), float(past["low"].min())
    if hi_ts > lo_ts:      # dernière jambe haussière : retracements vers le bas
        lv += C.fib_levels(lo, hi, "jambe", ratios=C.FIB_STUDY, band=(0.618, 0.786))
        anchor = lo_ts
    else:
        lv += C.fib_levels(hi, lo, "jambe", ratios=C.FIB_STUDY, band=(0.618, 0.786))
        anchor = hi_ts
    daily = full.resample("1D").agg({"open": "first", "high": "max", "low": "min",
                                     "close": "last", "volume": "sum"}).dropna()
    lv += C.ema_levels({"4h": full.iloc[-400:], "1d": daily.iloc[-200:]}, periods=(20, 50))   # réglage du 17/12
    lv += C.volume_profile(past, bins=60)
    lv += C.anchored_vwap(full, anchor)
    return lv


def _outcome(df: pd.DataFrame, i: int, zlo: float, zhi: float, a: float, horizon: int,
             react: float = 1.0, through: float = 0.5) -> str:
    """'réaction' / 'échec' / 'non touchée' / 'non tranché' pour une zone vue à la barre i."""
    p = float(df["close"].iloc[i])
    fut = df.iloc[i + 1:i + 1 + horizon]
    above = zlo > p
    touched = fut["high"] >= zlo if above else fut["low"] <= zhi
    if not touched.any():
        return "non touchée"
    k = int(np.argmax(touched.to_numpy()))
    for j, (_, b) in enumerate(fut.iloc[k:].iterrows()):
        # sur la barre de la touche, l'extrême opposé a pu précéder la touche : on n'y lit
        # que l'échec (clôture), la réaction se lit à partir de la barre suivante
        if above:
            if b["close"] > zhi + through * a:
                return "échec"
            if j and b["low"] <= zlo - react * a:
                return "réaction"
        else:
            if b["close"] < zlo - through * a:
                return "échec"
            if j and b["high"] >= zhi + react * a:
                return "réaction"
    return "non tranché"


def study(df: pd.DataFrame, horizon: int = 30, warmup: int = 400, seed: int = 0,
          dmin: float = 0.3, dmax: float = 4.0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    a_ser = _atr(df)
    rows = []
    for i in range(warmup, len(df) - horizon, horizon):
        a = float(a_ser.iloc[i])
        p = float(df["close"].iloc[i])
        if not a == a or a <= 0:
            continue
        lv = levels_at(df, i)
        lo, hi = p - dmax * a, p + dmax * a
        grid, sc = C.score_profile(lv, a, lo, hi)
        zs = C.zones(lv, a, lo, hi, min_score=1)
        for z in zs:
            d = min(abs(z.lo - p), abs(z.hi - p))
            if d < dmin * a or (z.lo <= p <= z.hi):
                continue
            width = max(z.hi - z.lo, 0.04 * a)
            res = _outcome(df, i, z.lo, z.lo + width, a, horizon)
            rows.append(dict(t=df.index[i], kind="zone", score=z.score, dist_atr=d / a,
                             side="haut" if z.lo > p else "bas", res=res))
            # témoin : score 0, même côté, distance comparable (±0,5 ATR)
            same = (grid > p) if z.lo > p else (grid < p)
            dist = np.abs(grid - p) / a
            ok = np.where(same & (sc == 0) & (np.abs(dist - d / a) <= 0.5) & (dist >= dmin))[0]
            if len(ok):
                g = float(grid[rng.choice(ok)])
                res0 = _outcome(df, i, g, g + width, a, horizon)
                rows.append(dict(t=df.index[i], kind="témoin", score=0, dist_atr=abs(g - p) / a,
                                 side="haut" if g > p else "bas", res=res0))
    return pd.DataFrame(rows)


def summarise(r: pd.DataFrame) -> pd.DataFrame:
    if r.empty:
        return r
    r = r.copy()
    r["groupe"] = np.where(r["kind"] == "témoin", "témoin (0)",
                           r["score"].clip(upper=4).map(lambda s: f"score {s}" if s < 4 else "score 4+"))
    out = []
    for g, x in r.groupby("groupe"):
        t = x[x["res"] != "non touchée"]
        dec = t[t["res"].isin(["réaction", "échec"])]
        k, n = int((dec["res"] == "réaction").sum()), len(dec)
        lo_, hi_ = wilson(k, n)
        out.append(dict(groupe=g, zones=len(x), touchées=len(t), tranchées=n,
                        réaction=f"{k / n:.2f} [{lo_:.2f}-{hi_:.2f}]" if n else "-",
                        dist_med=round(float(x["dist_atr"].median()), 2)))
    return pd.DataFrame(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", nargs="+", default=["BTC/USDT"])
    ap.add_argument("--timeframe", default="4h")
    ap.add_argument("--years", type=float, default=6)
    ap.add_argument("--horizon", type=int, default=30)
    ap.add_argument("--out", default=None, help="CSV des observations")
    a = ap.parse_args()
    from .rules_study import load
    allr = []
    for s in a.symbols:
        df = load(s, a.timeframe, a.years)
        r = study(df, horizon=a.horizon)
        r["symbol"] = s
        allr.append(r)
        half = df.index[len(df) // 2]
        print(f"\n== {s} {a.timeframe}, {df.index[0]:%Y-%m} → {df.index[-1]:%Y-%m}, horizon {a.horizon}")
        print(summarise(r).to_string(index=False))
        for name, part in (("1re moitié", r[r.t < half]), ("2e moitié", r[r.t >= half])):
            print(f"-- {name}"); print(summarise(part).to_string(index=False))
    if a.out:
        pd.concat(allr).to_csv(a.out, index=False)


if __name__ == "__main__":
    main()


# ------------------------------------------------------------------ déclencheur
def trigger_outcome(h1: pd.DataFrame, t0, zlo: float, zhi: float, a: float, above: bool,
                    horizon_h: int = 120, swing: int = 2, rr: float = 2.0,
                    margin: float = 0.5) -> str:
    """Déclencheur retenu par Gauthier (17/12) mesuré en 1h, après la date ``t0`` :
    touche de la zone → balayage (le prix dépasse la zone sans clôture 1h au-delà de
    zone + ``margin`` ATR) → MSS (clôture 1h au-delà du dernier pivot opposé formé avant
    l'extrême) → entrée à cette clôture, stop = côté lointain de la zone + ``margin`` ATR (4h),
    cible = ``rr`` R. Renvoie 'gain' / 'perte' / 'pas de MSS' / 'non touchée' / 'non tranché'."""
    fut = h1[(h1.index > t0)].iloc[:horizon_h]
    if fut.empty:
        return "non touchée"
    hit = fut["high"] >= zlo if above else fut["low"] <= zhi
    if not hit.any():
        return "non touchée"
    k = int(np.argmax(hit.to_numpy()))
    stop = zhi + margin * a if above else zlo - margin * a
    ext, piv = None, None
    hist = h1[h1.index <= t0]
    lows = hist["low" if above else "high"].iloc[-60:]
    for j in range(k, len(fut)):
        b = fut.iloc[j]
        if (above and b["close"] > stop) or (not above and b["close"] < stop):
            return "pas de MSS"        # la zone est traversée avant tout signal
        if ext is None or (above and b["high"] > ext) or (not above and b["low"] < ext):
            ext = b["high"] if above else b["low"]
            pv = C._pivots(pd.concat([lows, fut["low" if above else "high"].iloc[:j + 1]]),
                           swing, high=not above)
            piv = float(pv.iloc[-1]) if len(pv) else None
            continue
        if piv is not None and ((above and b["close"] < piv) or (not above and b["close"] > piv)):
            entry = float(b["close"])
            risk = (stop - entry) if above else (entry - stop)
            if risk <= 0:
                return "pas de MSS"
            tgt = entry - rr * risk if above else entry + rr * risk
            for _, c in fut.iloc[j + 1:].iterrows():
                if (above and c["high"] >= stop) or (not above and c["low"] <= stop):
                    return "perte"
                if (above and c["low"] <= tgt) or (not above and c["high"] >= tgt):
                    return "gain"
            return "non tranché"
    return "pas de MSS"


def study_trigger(df4: pd.DataFrame, h1: pd.DataFrame, horizon: int = 30, warmup: int = 400,
                  seed: int = 0, dmin: float = 0.3, dmax: float = 4.0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    a_ser = _atr(df4)
    rows = []
    for i in range(warmup, len(df4) - horizon, horizon):
        a, p = float(a_ser.iloc[i]), float(df4["close"].iloc[i])
        if not a == a or a <= 0:
            continue
        t0 = df4.index[i] + (df4.index[i] - df4.index[i - 1])     # clôture de la barre i
        lv = levels_at(df4, i)
        lo, hi = p - dmax * a, p + dmax * a
        grid, sc = C.score_profile(lv, a, lo, hi)
        for z in C.zones(lv, a, lo, hi, min_score=1):
            d = min(abs(z.lo - p), abs(z.hi - p))
            if d < dmin * a or z.lo <= p <= z.hi:
                continue
            w = max(z.hi - z.lo, 0.04 * a)
            above = z.lo > p
            rows.append(dict(t=df4.index[i], kind="zone", score=z.score,
                             res=trigger_outcome(h1, t0, z.lo, z.lo + w, a, above)))
            same = (grid > p) if above else (grid < p)
            dist = np.abs(grid - p) / a
            ok = np.where(same & (sc == 0) & (np.abs(dist - d / a) <= 0.5) & (dist >= dmin))[0]
            if len(ok):
                g = float(grid[rng.choice(ok)])
                rows.append(dict(t=df4.index[i], kind="témoin", score=0,
                                 res=trigger_outcome(h1, t0, g, g + w, a, above)))
    return pd.DataFrame(rows)


def summarise_trigger(r: pd.DataFrame) -> pd.DataFrame:
    r = r.copy()
    r["groupe"] = np.where(r["kind"] == "témoin", "témoin (0)",
                           r["score"].clip(upper=4).map(lambda s: f"score {s}" if s < 4 else "score 4+"))
    out = []
    for g, x in r.groupby("groupe"):
        t = x[x["res"] != "non touchée"]
        trig = t[t["res"].isin(["gain", "perte", "non tranché"])]
        dec = trig[trig["res"].isin(["gain", "perte"])]
        k, n = int((dec["res"] == "gain").sum()), len(dec)
        lo_, hi_ = wilson(k, n)
        e = (3 * k - n) / n if n else float("nan")      # espérance en R à 2 R : 2·p − (1 − p)
        out.append(dict(groupe=g, touchées=len(t), déclenchées=len(trig), tranchées=n,
                        gain_2R=f"{k / n:.2f} [{lo_:.2f}-{hi_:.2f}]" if n else "-",
                        espérance_R=round(e, 2)))
    return pd.DataFrame(out)
