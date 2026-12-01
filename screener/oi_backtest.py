"""
oi_backtest.py — Backtest des résolutions de build d'OI, sans lookahead.

Le protocole, et pourquoi il est écrit comme ça
-----------------------------------------------
1. **Armement** à la barre `i` : les critères de :class:`screener.oi_build.BuildParams` sont
   réunis. La **zone** [z_lo, z_hi] des `n` dernières barres est gelée ; sa hauteur sert
   d'unité (le risque d'un trade s'exprime en largeurs de zone).
2. **Entrée**, selon `entry_mode` :
   * ``now`` — à la clôture de l'armement, dans le sens du camp qui contrôle le prix.
     C'est le mode par défaut parce que la mesure l'impose : dans une zone étroite avec
     build d'OI, l'excursion **adverse** médiane avant l'échappée n'est que de **0.20
     largeur de zone** (0.38 sans la build). Anticiper coûte donc peu, alors que chasser la
     cassure paie le stop plein tout en ayant déjà laissé filer une partie du mouvement.
   * ``break`` — à la première clôture hors de la zone (≤ `trigger_bars` barres).
   * ``retest`` — après la cassure, au retour sur la borne cassée (≤ `retest_bars` barres).
3. **Confirmation** facultative (`confirm_oi`) sur la barre de déclenchement : bougie d'OI
   haussière = positions neuves qui rejoignent, et non un débouclage. Mesuré en observations
   indépendantes : continuation médiane 0.83–0.91 largeur de zone à OI↑ contre 0.70–0.74 à
   OI↓, rétrocession 0.78–0.81 contre 0.87–0.92, et P(continuation ≥ 1 zone) +4.4 pts ± 4.8
   (z = 1.78, n = 1 621) à 1 h. Bon signe dans 4 cellules sur 4 (2 sens × 2 TF) mais **non
   significatif à 5 %** : à traiter comme un indice, pas comme une preuve.
4. **Risque** : `stop_frac` × hauteur de zone depuis l'entrée. Zone étroite = stop serré.
5. **Sortie** : objectif `rr` × risque ; `max_hold` barres au marché ; et, si `oi_exit` > 0,
   sortie quand l'OI **retombe** de plus de `oi_exit` (fraction) sous son plus-haut depuis
   l'entrée — « le carburant est brûlé », qui est la sortie cohérente avec la thèse.
   Stop et objectif touchés dans la même barre → on suppose le **stop d'abord** (pessimiste).
6. **Coûts** : `fee` par côté (frais + slippage), convertis en R.
7. Une position à la fois, puis `cooldown` barres d'attente.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .oi_build import BuildParams, add_oi_features, armed_mask, bias_of


@dataclass
class TradeParams:
    entry_mode: str = "now"    # "now" | "break" | "retest"
    trigger_bars: int = 12     # fenêtre d'attente de la cassure (break/retest)
    retest_bars: int = 6       # fenêtre d'attente du retour sur la borne (retest)
    confirm_oi: bool = False   # exiger une bougie d'OI haussière sur la barre de déclenchement
    stop_frac: float = 0.6     # stop, en hauteurs de zone depuis l'entrée
    rr: float = 2.0            # objectif, en multiples du risque ; 0 = pas d'objectif fixe
    trail_frac: float = 0.0    # >0 : stop suiveur à cette fraction de hauteur de zone du plus-haut
    max_hold: int = 48         # barres max en position
    oi_exit: float = 0.0       # >0 : sortie si l'OI retombe de cette fraction sous son max
    fee: float = 0.0005        # frais + slippage par côté (fraction du prix) ; 5 bps
    cooldown: int = 0


@dataclass
class OITrade:
    ts_arm: pd.Timestamp
    ts_entry: pd.Timestamp
    direction: str
    entry: float
    stop: float
    target: float
    exit: float
    r: float
    outcome: str               # "win" | "loss" | "oi_exit" | "timeout"
    bars_to_entry: int
    bars_held: int
    risk_pct: float            # risque en % du prix (interprétable, et compare aux frais)
    build: float
    up_frac: float
    tight: float
    pos: float


def _exit(feat_v: dict, j: int, direction: str, entry: float, stop: float, target: float,
          p: TradeParams, z_h: float = 0.0) -> tuple[int, float, str]:
    """Simulation de la sortie, barre par barre. Stop **d'abord** si stop et objectif sont
    touchés dans la même barre (pessimiste). Un stop suiveur (`trail_frac`) ne recule jamais ;
    `rr=0` signifie « pas d'objectif fixe » (on laisse courir)."""
    hi, lo, cl, oi = feat_v["high"], feat_v["low"], feat_v["close"], feat_v["oi"]
    end = min(j + p.max_hold, len(cl) - 1)
    oi_peak = oi[j] if np.isfinite(oi[j]) else np.nan
    trail = p.trail_frac * z_h
    peak = entry
    for k in range(j + 1, end + 1):
        if direction == "long":
            if lo[k] <= stop:
                return k, stop, "loss"
            if target > 0 and hi[k] >= target:
                return k, target, "win"
            if trail > 0:
                peak = max(peak, hi[k])
                stop = max(stop, peak - trail)
        else:
            if hi[k] >= stop:
                return k, stop, "loss"
            if target > 0 and lo[k] <= target:
                return k, target, "win"
            if trail > 0:
                peak = min(peak, lo[k])
                stop = min(stop, peak + trail)
        if p.oi_exit > 0 and np.isfinite(oi[k]):
            if not np.isfinite(oi_peak) or oi[k] > oi_peak:
                oi_peak = oi[k]
            elif oi_peak > 0 and (oi_peak - oi[k]) / oi_peak >= p.oi_exit:
                return k, float(cl[k]), "oi_exit"       # carburant brûlé
    return end, float(cl[end]), "timeout"


def backtest(feat: pd.DataFrame, bp: BuildParams, tp: TradeParams,
             start: int | None = None, end: int | None = None) -> list[OITrade]:
    """Backtest sur features déjà calculées (:func:`screener.oi_build.add_oi_features`).
    Seuls les armements des barres [start, end) sont retenus : la séparation IS/OOS se fait
    donc sur la **barre d'armement**, pas sur la sortie."""
    armed = armed_mask(feat, bp).values
    bias = bias_of(feat, bp).values
    v = {c: feat[c].values.astype(float) for c in ("high", "low", "close", "oi", "oi_body",
                                                   "z_lo", "z_hi", "z_h", "build", "up_frac",
                                                   "tight", "pos")}
    n = len(feat)
    lo_i = max(bp.n + bp.atr_slow, start or 0)
    hi_i = min(n - 2, end if end is not None else n - 2)

    trades: list[OITrade] = []
    i = lo_i
    while i < hi_i:
        if not armed[i] or not np.isfinite(v["z_h"][i]) or v["z_h"][i] <= 0:
            i += 1
            continue
        b = int(bias[i])
        if bp.mode == "bias" and b == 0:
            i += 1
            continue
        zl, zh, zhh = v["z_lo"][i], v["z_hi"][i], v["z_h"][i]

        # ── point d'entrée ────────────────────────────────────────────────────
        j = direction = None
        if tp.entry_mode == "now":
            if tp.confirm_oi and not (np.isfinite(v["oi_body"][i]) and v["oi_body"][i] > 0):
                i += 1
                continue
            j, direction = i, ("long" if b > 0 else "short")
            entry = float(v["close"][i])
        else:
            jb = None
            k = i + 1
            while k <= min(i + tp.trigger_bars, n - 2):
                up, dn = v["close"][k] > zh, v["close"][k] < zl
                if up or dn:
                    if bp.mode == "bias" and ((b > 0) != up):
                        break                        # cassure du mauvais côté → invalidé
                    if tp.confirm_oi and not (np.isfinite(v["oi_body"][k]) and v["oi_body"][k] > 0):
                        k += 1
                        continue
                    jb, direction = k, ("long" if up else "short")
                    break
                k += 1
            if jb is None:
                i = min(i + tp.trigger_bars, n - 2) + 1
                continue
            if tp.entry_mode == "break":
                j, entry = jb, float(v["close"][jb])
            else:                                     # retest de la borne cassée
                edge = zh if direction == "long" else zl
                j = None
                for k in range(jb + 1, min(jb + tp.retest_bars, n - 2) + 1):
                    if (direction == "long" and v["low"][k] <= edge) or \
                       (direction == "short" and v["high"][k] >= edge):
                        j, entry = k, float(edge)
                        break
                if j is None:
                    i = jb + 1
                    continue

        risk = tp.stop_frac * zhh
        if risk <= 0 or not np.isfinite(risk):
            i = j + 1
            continue
        if direction == "long":
            stop = entry - risk
            target = entry + tp.rr * risk if tp.rr > 0 else 0.0
        else:
            stop = entry + risk
            target = entry - tp.rr * risk if tp.rr > 0 else 0.0

        k, px, outcome = _exit(v, j, direction, entry, stop, target, tp, zhh)
        gross = (px - entry) if direction == "long" else (entry - px)
        r = (gross - 2.0 * tp.fee * entry) / risk
        trades.append(OITrade(
            ts_arm=feat.index[i], ts_entry=feat.index[j], direction=direction,
            entry=entry, stop=float(stop), target=float(target), exit=float(px),
            r=float(r), outcome=outcome, bars_to_entry=int(j - i), bars_held=int(k - j),
            risk_pct=float(100 * risk / entry), build=float(v["build"][i]),
            up_frac=float(v["up_frac"][i]), tight=float(v["tight"][i]), pos=float(v["pos"][i]),
        ))
        i = k + 1 + tp.cooldown
    return trades


# --------------------------------------------------------------------------- #
# Statistiques
# --------------------------------------------------------------------------- #
def stats(trades: list[OITrade]) -> dict:
    """n, win%, R moyen, erreur-type, t de Student, profit factor, R total, drawdown en R."""
    if not trades:
        return {"n": 0}
    r = np.array([t.r for t in trades], dtype=float)
    wins, losses = r[r > 0], r[r <= 0]
    se = r.std(ddof=1) / np.sqrt(len(r)) if len(r) > 1 else np.nan
    eq = np.cumsum(r)
    dd = float((np.maximum.accumulate(eq) - eq).max()) if len(eq) else 0.0
    return {
        "n": len(r),
        "win%": round(100 * float((r > 0).mean()), 1),
        "R_moy": round(float(r.mean()), 3),
        "se": round(float(se), 3) if np.isfinite(se) else np.nan,
        "t": round(float(r.mean() / se), 2) if np.isfinite(se) and se > 0 else np.nan,
        "R_total": round(float(r.sum()), 1),
        "PF": round(float(wins.sum() / abs(losses.sum())), 2) if losses.sum() != 0 else np.inf,
        "DD_R": round(dd, 1),
        "tenue": round(float(np.mean([t.bars_held for t in trades])), 1),
        "risque%": round(float(np.mean([t.risk_pct for t in trades])), 2),
    }


def by_year(trades: list[OITrade]) -> pd.DataFrame:
    if not trades:
        return pd.DataFrame()
    df = pd.DataFrame([{"an": t.ts_entry.year, "r": t.r} for t in trades])
    g = df.groupby("an")["r"]
    return pd.DataFrame({"n": g.size(), "R_moy": g.mean().round(3), "R_total": g.sum().round(1),
                         "win%": (100 * g.apply(lambda s: (s > 0).mean())).round(1)})


def bootstrap_ci(trades: list[OITrade], iters: int = 5000, seed: int = 0) -> tuple[float, float]:
    """IC 95 % bootstrap de l'espérance par trade (les trades ne se chevauchent pas)."""
    if len(trades) < 10:
        return (float("nan"), float("nan"))
    r = np.array([t.r for t in trades])
    rng = np.random.default_rng(seed)
    means = r[rng.integers(0, len(r), size=(iters, len(r)))].mean(axis=1)
    return (round(float(np.percentile(means, 2.5)), 3), round(float(np.percentile(means, 97.5)), 3))


def split_is_oos(feat: pd.DataFrame, bp: BuildParams, tp: TradeParams,
                 frac: float = 0.7) -> tuple[list[OITrade], list[OITrade]]:
    """Découpe chronologique : armements de la première `frac` du temps = IS, le reste = OOS."""
    cut = int(len(feat) * frac)
    return (backtest(feat, bp, tp, end=cut), backtest(feat, bp, tp, start=cut))


def walk_forward(feat: pd.DataFrame, bp: BuildParams, tp: TradeParams,
                 folds: int = 5) -> pd.DataFrame:
    """Performance par pli chronologique — un modèle robuste ne doit pas dépendre d'un seul."""
    rows = []
    bounds = np.linspace(0, len(feat), folds + 1).astype(int)
    for f in range(folds):
        t = backtest(feat, bp, tp, start=int(bounds[f]), end=int(bounds[f + 1]))
        s = stats(t)
        rows.append({"pli": f + 1,
                     "début": feat.index[bounds[f]].date(),
                     "fin": feat.index[min(bounds[f + 1], len(feat) - 1)].date(), **s})
    return pd.DataFrame(rows)
