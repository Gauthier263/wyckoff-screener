"""Étude rejouable : que vaut un arrêt de jambe annoncé par un climax + AR ?

Mesure, sur un historique, l'issue des `K` barres qui suivent la décision, dans quatre
contextes de plus en plus exigeants, **à extension de jambe comparable** :

  A. toutes les barres (référence)
  B. jambe étendue ≥ leg_atr, sans climax     → « c'est allé trop loin, ça doit s'arrêter »
  C. barre de climax seule
  D. climax + AR confirmé                      → le signal de `regime.detect_stall`

L'issue est tranchée par une triple barrière : *continuation* (la borne du sens de la
jambe cède, marge incluse), *retournement* (la borne opposée cède), *plage* (ni l'une ni
l'autre en K barres). La marge évite de compter une mèche d'un tick comme une cassure.

    python -m screener.regime_study --timeframe 15m --limit 20000
    python -m screener.regime_study --parquet cache.parquet --sensitivity

Les règles de D sont celles de `regime.detect_stall` ; `--check` revérifie un échantillon
d'épisodes en rappelant `detect_stall` sur les seules barres closes (garantie d'absence de
lookahead et de dérive entre l'étude et le détecteur livré).
"""

from __future__ import annotations

from dataclasses import replace
from itertools import product

import numpy as np
import pandas as pd

from .features import add_features
from .regime import RegimeThresholds, detect_stall

ISSUES = ("continuation", "retournement", "plage")


def _triple(h, l, atr, t, lo, hi, side, K, margin):
    """Issue des K barres après t, bornes [lo, hi] élargies de `margin` ATR."""
    n = len(h)
    A = atr[t]
    if not np.isfinite(A) or A <= 0:
        return None, 0
    cont, rev = (lo - margin * A, hi + margin * A) if side < 0 else (hi + margin * A, lo - margin * A)
    for k in range(t + 1, min(n, t + 1 + K)):
        if side < 0:
            if l[k] <= cont:
                return "continuation", k - t
            if h[k] >= rev:
                return "retournement", k - t
        else:
            if h[k] >= cont:
                return "continuation", k - t
            if l[k] <= rev:
                return "retournement", k - t
    return "plage", K


def scan(df: pd.DataFrame, th: RegimeThresholds | None = None, K: int = 24,
         step_a: int = 5) -> pd.DataFrame:
    """Balaie l'historique et renvoie une ligne par décision (groupes A à D)."""
    th = th or RegimeThresholds()
    f = df if "atr" in df.columns else add_features(df)
    h, l, c = f["high"].to_numpy(), f["low"].to_numpy(), f["close"].to_numpy()
    atr, vol = f["atr"].to_numpy(), f["vol_ratio"].to_numpy()
    spr, clv = f["spread_atr"].to_numpy(), f["clv"].to_numpy()
    n, L = len(f), th.leg_bars
    net = np.full(n, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        net[L:] = (c[L:] - c[:-L]) / atr[L:]

    sell = np.nan_to_num((net <= -th.leg_atr) & (vol >= th.climax_vol)
                         & (spr >= th.wide_spread_atr) & (clv >= th.reclaim_clv)).astype(bool)
    buy = np.nan_to_num((net >= th.leg_atr) & (vol >= th.climax_vol)
                        & (spr >= th.wide_spread_atr) & (clv <= 1 - th.reclaim_clv)).astype(bool)
    cx = sell | buy
    near_cx = pd.Series(cx).rolling(th.min_gap_bars, min_periods=1).max().fillna(0).to_numpy().astype(bool)

    rows = []

    def add(t, side, lo, hi, grp, ext):
        issue, bars = _triple(h, l, atr, t, lo, hi, side, K, th.margin_atr)
        if issue is None or not (np.isfinite(lo) and np.isfinite(hi)):
            return
        rows.append(dict(ts=f.index[t], i=t, grp=grp, side=side, ext=ext, bars=bars, issue=issue,
                         width_atr=(hi - lo) / atr[t]))

    for t in range(L + 20, n - K - 2):
        nl = net[t]
        if not np.isfinite(nl) or not np.isfinite(atr[t]) or atr[t] <= 0:
            continue
        side = -1 if nl < 0 else 1
        lo, hi = float(np.nanmin(l[t - L:t + 1])), float(np.nanmax(h[t - L:t + 1]))
        if t % step_a == 0:
            add(t, side, lo, hi, "A. toutes barres", abs(nl))
        if abs(nl) >= th.leg_atr and not near_cx[t]:
            add(t, side, lo, hi, "B. jambe étendue, sans climax", abs(nl))
        if cx[t]:
            add(t, side, lo, hi, "C. barre de climax", abs(nl))

    # D : climax + AR confirmé, décision prise à la clôture de l'AR (mêmes règles que detect_stall)
    last_cx = -(10 ** 6)
    for t in np.flatnonzero(cx):
        if t - last_cx < th.min_gap_bars or t + th.ar_max_bars + 1 >= n - K:
            continue
        side = -1 if sell[t] else 1
        if side < 0:
            leg_hi, leg_lo = float(np.nanmax(h[t - L:t + 1])), float(l[t])
        else:
            leg_lo, leg_hi = float(np.nanmin(l[t - L:t + 1])), float(h[t])
        amp = leg_hi - leg_lo
        if amp <= 0:
            continue
        for k in range(1, th.ar_max_bars + 1):
            retr = (h[t + k] - leg_lo) / amp if side < 0 else (leg_hi - l[t + k]) / amp
            if retr < th.ar_retrace:
                continue
            ta = t + k
            lo = leg_lo if side < 0 else float(np.nanmin(l[t + 1:ta + 1]))
            hi = float(np.nanmax(h[t + 1:ta + 1])) if side < 0 else leg_hi
            add(ta, side, lo, hi, "D. climax + AR", abs(net[t]))
            if rows and rows[-1]["grp"] == "D. climax + AR":
                rows[-1]["retrace"] = float(retr)
                rows[-1]["climax_ts"] = f.index[t]
            last_cx = t
            break
    return pd.DataFrame(rows)


def summary(scanned: pd.DataFrame) -> pd.DataFrame:
    """Fréquence des trois issues par groupe, avec n et médianes de contexte."""
    t = pd.crosstab(scanned["grp"], scanned["issue"], normalize="index") * 100
    for col in ISSUES:
        if col not in t.columns:
            t[col] = 0.0
    t = t[list(ISSUES)]
    g = scanned.groupby("grp")
    t["n"] = g.size()
    t["ext méd (ATR)"] = g["ext"].median()
    t["largeur méd (ATR)"] = g["width_atr"].median()
    return t.round(1)


def by_extension(scanned: pd.DataFrame, bins=(2, 2.5, 3, 3.5, 99)) -> pd.DataFrame:
    """Contrôle du facteur confondant : B / C / D à extension de jambe égale."""
    d = scanned[scanned["grp"].str.startswith(("B.", "C.", "D."))].copy()
    d["extension"] = pd.cut(d["ext"], list(bins))
    t = pd.crosstab([d["extension"], d["grp"]], d["issue"], normalize="index") * 100
    t["n"] = d.groupby(["extension", "grp"], observed=True).size()
    return t.round(1)


def check_against_detector(df: pd.DataFrame, scanned: pd.DataFrame,
                           th: RegimeThresholds | None = None, sample: int = 40) -> dict:
    """Rejoue `detect_stall` sur les seules barres closes jusqu'à l'AR de chaque épisode."""
    th = th or RegimeThresholds()
    f = df if "atr" in df.columns else add_features(df)
    D = scanned[scanned["grp"] == "D. climax + AR"]
    if D.empty:
        return {"vérifiés": 0, "concordants": 0}
    take = D.iloc[:: max(1, len(D) // sample)]
    ok = 0
    for _, r in take.iterrows():
        sig = detect_stall(f.iloc[: int(r["i"]) + 1], th=th, lookback=th.ar_max_bars + 2)
        if sig is not None and sig.ar_idx == r["ts"] and sig.side == r["side"]:
            ok += 1
    return {"vérifiés": len(take), "concordants": ok}


def sensitivity(df: pd.DataFrame, th: RegimeThresholds | None = None,
                min_n: int = 25) -> pd.DataFrame:
    """Balaie les seuils : le signal survit-il hors de son réglage de référence ?"""
    th = th or RegimeThresholds()
    f = df if "atr" in df.columns else add_features(df)
    rows = []
    for cv, retr, arm, margin, K in product(
        (1.8, 2.0, 2.5), (0.30, 0.40, 0.50), (2, 4, 6), (0.25, 0.5, 1.0), (12, 24, 48)
    ):
        t2 = replace(th, climax_vol=cv, ar_retrace=retr, ar_max_bars=arm, margin_atr=margin)
        d = scan(f, th=t2, K=K, step_a=10 ** 9)
        d = d[d["grp"] == "D. climax + AR"]
        if len(d) < min_n:
            continue
        v = d["issue"].value_counts(normalize=True) * 100
        rows.append(dict(climax_vol=cv, ar_retrace=retr, ar_max=arm, marge=margin, K=K, n=len(d),
                         continuation=v.get("continuation", 0.0),
                         retournement=v.get("retournement", 0.0), plage=v.get("plage", 0.0)))
    return pd.DataFrame(rows)


def _main() -> None:  # pragma: no cover - utilitaire de ligne de commande
    import argparse

    p = argparse.ArgumentParser(description="Étude : valeur prédictive d'un climax + AR")
    p.add_argument("--symbol", default="BTC/USDT")
    p.add_argument("--timeframe", default="15m")
    p.add_argument("--limit", type=int, default=1500)
    p.add_argument("--parquet", help="historique déjà téléchargé (colonnes OHLCV, index UTC)")
    p.add_argument("--horizon", type=int, default=24, help="K barres d'horizon")
    p.add_argument("--sensitivity", action="store_true")
    p.add_argument("--check", action="store_true", help="rejouer detect_stall sur un échantillon")
    a = p.parse_args()

    if a.parquet:
        df = pd.read_parquet(a.parquet)
    else:
        from .data import fetch_ohlcv, get_exchange
        df = fetch_ohlcv(get_exchange(), a.symbol, a.timeframe, a.limit)
    f = add_features(df)
    print(f"{a.symbol} {a.timeframe} — {len(f)} barres, {f.index[0]} → {f.index[-1]}")

    s = scan(f, K=a.horizon)
    print(f"\n=== issue à {a.horizon} barres (marge {RegimeThresholds().margin_atr} ATR) ===")
    print(summary(s).to_string())
    print("\n=== à extension de jambe égale ===")
    print(by_extension(s).to_string())

    d = s[s["grp"] == "D. climax + AR"]
    if not d.empty:
        d = d.copy()
        d["mois"] = d["ts"].dt.tz_convert("UTC").dt.to_period("M")
        t = pd.crosstab(d["mois"], d["issue"], normalize="index") * 100
        t["n"] = d.groupby("mois").size()
        print("\n=== stabilité mensuelle du signal (groupe D) ===")
        print(t.round(1).to_string())
    if a.check:
        print("\n=== concordance avec regime.detect_stall ===", check_against_detector(f, s))
    if a.sensitivity:
        R = sensitivity(f)
        print(f"\n=== sensibilité aux seuils ({len(R)} combinaisons, n ≥ 25) ===")
        print(f"continuation : méd {R.continuation.median():.1f} % "
              f"(min {R.continuation.min():.1f} / max {R.continuation.max():.1f})")
        print(R.groupby("ar_retrace")[["continuation", "retournement", "n"]].median().round(1).to_string())


if __name__ == "__main__":  # pragma: no cover
    _main()
