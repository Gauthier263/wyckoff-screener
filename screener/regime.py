"""Régime de marché : la jambe directionnelle court-elle encore, ou le cours s'est-il arrêté ?

Deux questions distinctes, deux outils séparés — ne pas les confondre :

1. **Identifier** l'état courant (`add_regime`) : le couple *efficacité directionnelle*
   (ER de Kaufman : déplacement net ÷ chemin parcouru) × *volatilité* (rang de l'ATR)
   classe la fenêtre en `markup` / `markdown` / `chop_volatil` / `compression`.
   C'est un **constat**, pas une prévision : sur BTC 15m (8 mois), l'ER n'a aucune
   autocorrélation à 12 barres (0.00) — l'ER courant ne dit rien de l'ER à venir.
   Un « indicateur de chop » seul ne prédit donc rien ; il dit seulement où l'on est.

2. **Prévoir** l'arrêt (`detect_stall`) : la prévision ne vient pas d'un filtre de
   volatilité mais de la **structure Wyckoff** — un climax (effort maximal rejeté) suivi
   d'une *réaction automatique* (AR) qui reprend une fraction de la jambe. Les deux bornes
   de la plage à venir sont alors connues : l'extrême du climax et l'extrême de l'AR.

Mesuré sur BTC/USDT 15m, avril→décembre 2026 (23 501 barres), issue à 24 barres avec une
marge de 0.5 ATR sur les bornes (une mèche ne casse pas une borne) — cf.
`research/regime_arret_markup.md` :

| contexte au moment de la décision        | continuation | retournement | plage |   n   |
|------------------------------------------|--------------|--------------|-------|-------|
| toutes barres (référence)                |       57.8 % |       29.6 % |  12.7 % | 4 689 |
| jambe étendue ≥ 2 ATR, *sans* climax     |       69.7 % |       15.7 % |  14.6 % | 5 106 |
| barre de climax seule                    |       51.4 % |       21.6 % |  27.0 % |   222 |
| **climax + AR confirmé**                 |   **23.8 %** |   **68.5 %** |   7.7 % |   130 |

Lecture : l'extension de la jambe seule **renforce** la continuation (76.1 % au-delà de
3.5 ATR) — « c'est monté/descendu trop longtemps » est un mauvais signal, et c'est l'erreur
que ce module sert à ne pas commettre. C'est le climax *confirmé par l'AR* qui renverse la
probabilité, à extension de jambe égale (15–30 % de continuation dans chaque tranche).

Réserves, à garder en tête : n = 130 épisodes (IC 95 % de la continuation : 16–31 %), un
seul actif, une seule TF, et le signal s'est affaibli sur le dernier mois de l'échantillon
(novembre 2026 : 41 % de continuation contre 24 % en moyenne). `regime_study` rejoue tout.

Usage : filtre de **non-trade** et de **sortie**, jamais un signal d'entrée à contre-sens
(le trade inverse ouvert à la clôture de l'AR rend E[R] −0.21 : la borne opposée est proche,
il n'y a pas d'objectif). Après un climax, garder la position dans le sens de la jambe
coûte en médiane 3.02 ATR de mouvement contraire pour 1.55 ATR de gain encore possible.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

# Fréquences historiques de l'étude (BTC 15m, avril→décembre 2026), pour mémoire.
STALL_ODDS = {"continuation": 0.238, "retournement": 0.685, "plage": 0.077}
BASE_ODDS = {"continuation": 0.578, "retournement": 0.296, "plage": 0.127}


@dataclass(frozen=True)
class RegimeThresholds:
    """Seuils du régime. Transparents et ajustables (aucune boîte noire)."""

    window: int = 12              # fenêtre d'état (12 barres = 3 h en 15m)
    er_trend: float = 0.35        # ER au-dessus = jambe directionnelle
    er_chop: float = 0.20         # ER en dessous = le cours n'avance plus
    atr_rank_hot: float = 0.50    # rang d'ATR au-dessus = volatilité élevée
    atr_rank_window: int = 480    # fenêtre du rang d'ATR (5 jours en 15m)
    leg_bars: int = 8             # barres sur lesquelles se mesure la jambe
    leg_atr: float = 2.0          # déplacement net mini de la jambe, en ATR
    climax_vol: float = 2.0       # vol_ratio d'un climax (= Thresholds.climax_vol)
    wide_spread_atr: float = 1.3  # barre « large » (= Thresholds.wide_spread_atr)
    reclaim_clv: float = 0.5      # clôture récupérée dans la barre de climax
    ar_max_bars: int = 4          # l'AR doit venir dans ce délai
    ar_retrace: float = 0.40      # fraction de la jambe reprise par l'AR
    margin_atr: float = 0.5       # marge sur les bornes : une mèche ne casse pas
    min_gap_bars: int = 8         # écart mini entre deux climax retenus (cf. l'étude)


def efficiency_ratio(close: pd.Series, n: int) -> pd.Series:
    """Déplacement net ÷ chemin parcouru sur n barres (0 = aller-retour, 1 = ligne droite)."""
    net = (close - close.shift(n)).abs()
    path = close.diff().abs().rolling(n).sum()
    return net / path.replace(0, np.nan)


def add_regime(df: pd.DataFrame, th: RegimeThresholds | None = None) -> pd.DataFrame:
    """Ajoute l'état courant. Exige les colonnes d'`add_features` (atr notamment).

    Colonnes ajoutées : `er`, `net_atr`, `travel_atr`, `range_atr`, `atr_rank`, `regime`.
    `regime` ∈ {markup, markdown, chop_volatil, compression, indécis}.
    """
    th = th or RegimeThresholds()
    out = df.copy()
    n = th.window
    atr = out["atr"].replace(0, np.nan)

    out["er"] = efficiency_ratio(out["close"], n)
    out["net_atr"] = (out["close"] - out["close"].shift(n)) / atr
    out["travel_atr"] = out["close"].diff().abs().rolling(n).sum() / atr
    out["range_atr"] = (out["high"].rolling(n).max() - out["low"].rolling(n).min()) / atr
    out["atr_rank"] = (atr / out["close"]).rolling(
        th.atr_rank_window, min_periods=max(20, n)
    ).rank(pct=True)

    er, net, hot = out["er"], out["net_atr"], out["atr_rank"] >= th.atr_rank_hot
    regime = pd.Series("indécis", index=out.index, dtype=object)
    regime[(er >= th.er_trend) & (net > 0)] = "markup"
    regime[(er >= th.er_trend) & (net < 0)] = "markdown"
    chop = er < th.er_chop
    regime[chop & hot] = "chop_volatil"
    regime[chop & ~hot] = "compression"
    regime[er.isna()] = "indécis"
    out["regime"] = regime
    return out


@dataclass(frozen=True)
class StallSignal:
    """Un arrêt de jambe annoncé : climax + AR, et les bornes de la plage qui en découle."""

    side: int                  # -1 jambe baissière (climax de vente), +1 jambe haussière
    climax_idx: pd.Timestamp
    ar_idx: pd.Timestamp
    bars_ago: int              # âge de l'AR, en barres (0 = dernière barre)
    low: float                 # borne basse de la plage
    high: float                # borne haute
    retrace: float             # fraction de la jambe reprise par l'AR
    leg_atr: float             # extension de la jambe au climax, en ATR
    climax_vol: float          # vol_ratio de la barre de climax
    climax_spread_atr: float
    climax_clv: float
    break_cont: float          # au-delà = la jambe repart (borne + marge)
    break_rev: float           # au-delà = retournement
    width_atr: float

    @property
    def label(self) -> str:
        return "climax de vente + AR" if self.side < 0 else "climax d'achat + AR"

    @property
    def verdict(self) -> str:
        """Ce que le signal autorise — filtre de non-trade, jamais une entrée inverse."""
        sens = "baissier" if self.side < 0 else "haussier"
        return (
            f"jambe {sens} arrêtée : continuation ~{STALL_ODDS['continuation']:.0%} "
            f"(référence {BASE_ODDS['continuation']:.0%}) — ne pas suivre la jambe, "
            f"prendre le gain ; pas d'entrée à contre-sens (la borne opposée est proche)"
        )


def detect_stall(
    df: pd.DataFrame, th: RegimeThresholds | None = None, lookback: int = 24
) -> StallSignal | None:
    """Cherche sur les `lookback` dernières barres un climax + AR confirmé.

    Causal : chaque signal n'utilise que des barres closes jusqu'à l'AR. Renvoie le plus
    récent, ou None. `df` doit porter les colonnes d'`add_features`.
    """
    th = th or RegimeThresholds()
    need = {"high", "low", "close", "atr", "vol_ratio", "spread_atr", "clv"}
    if not need.issubset(df.columns) or len(df) < th.leg_bars + 2:
        return None

    h, l, c = df["high"].to_numpy(), df["low"].to_numpy(), df["close"].to_numpy()
    atr, vol = df["atr"].to_numpy(), df["vol_ratio"].to_numpy()
    spr, clv = df["spread_atr"].to_numpy(), df["clv"].to_numpy()
    n = len(df)
    start = max(th.leg_bars, n - lookback - th.ar_max_bars)

    best: StallSignal | None = None
    last_cx = -(10**6)  # garde : l'AR d'un épisode ne doit pas être relu en climax du suivant
    for t in range(start, n - 1):
        if t - last_cx < th.min_gap_bars:
            continue
        A = atr[t]
        if not np.isfinite(A) or A <= 0:
            continue
        net = (c[t] - c[t - th.leg_bars]) / A
        if not np.isfinite(net):
            continue
        # climax : effort maximal, barre large, clôture récupérée contre le sens de la jambe
        if net <= -th.leg_atr and vol[t] >= th.climax_vol and spr[t] >= th.wide_spread_atr \
                and clv[t] >= th.reclaim_clv:
            side = -1
        elif net >= th.leg_atr and vol[t] >= th.climax_vol and spr[t] >= th.wide_spread_atr \
                and clv[t] <= 1.0 - th.reclaim_clv:
            side = +1
        else:
            continue

        if side < 0:
            leg_hi = float(np.nanmax(h[t - th.leg_bars:t + 1]))
            leg_lo = float(l[t])
        else:
            leg_lo = float(np.nanmin(l[t - th.leg_bars:t + 1]))
            leg_hi = float(h[t])
        amp = leg_hi - leg_lo
        if amp <= 0:
            continue

        for k in range(1, th.ar_max_bars + 1):
            if t + k >= n:
                break
            retr = (h[t + k] - leg_lo) / amp if side < 0 else (leg_hi - l[t + k]) / amp
            if retr < th.ar_retrace:
                continue
            ta = t + k
            if side < 0:
                low, high = leg_lo, float(np.nanmax(h[t + 1:ta + 1]))
            else:
                low, high = float(np.nanmin(l[t + 1:ta + 1])), leg_hi
            Aa = atr[ta] if np.isfinite(atr[ta]) and atr[ta] > 0 else A
            m = th.margin_atr * Aa
            best = StallSignal(
                side=side, climax_idx=df.index[t], ar_idx=df.index[ta], bars_ago=n - 1 - ta,
                low=low, high=high, retrace=float(retr), leg_atr=float(abs(net)),
                climax_vol=float(vol[t]), climax_spread_atr=float(spr[t]),
                climax_clv=float(clv[t]),
                break_cont=low - m if side < 0 else high + m,
                break_rev=high + m if side < 0 else low - m,
                width_atr=float((high - low) / Aa),
            )
            last_cx = t
            break
    return best


def stall_state(df: pd.DataFrame, sig: StallSignal, th: RegimeThresholds | None = None) -> dict:
    """Où en est-on depuis l'AR : bornes tenues, barres écoulées, issue déjà survenue."""
    th = th or RegimeThresholds()
    after = df.loc[df.index > sig.ar_idx]
    bars = len(after)
    issue, when = "en cours", None
    for ts, row in after.iterrows():
        if sig.side < 0:
            cont, rev = row["low"] <= sig.break_cont, row["high"] >= sig.break_rev
        else:
            cont, rev = row["high"] >= sig.break_cont, row["low"] <= sig.break_rev
        if cont:
            issue, when = "continuation", ts
            break
        if rev:
            issue, when = "retournement", ts
            break
    return {
        "bars_since_ar": bars,
        "issue": issue,
        "issue_ts": when,
        "high_tenu": float(after["high"].max()) if bars else np.nan,
        "low_tenu": float(after["low"].min()) if bars else np.nan,
    }


def _main() -> None:  # pragma: no cover - utilitaire de ligne de commande
    import argparse

    from .clock import fmt
    from .data import fetch_ohlcv, get_exchange
    from .features import add_features

    p = argparse.ArgumentParser(description="Régime : la jambe court-elle encore ?")
    p.add_argument("--symbol", default="BTC/USDT")
    p.add_argument("--timeframe", default="15m")
    p.add_argument("--limit", type=int, default=600,
                   help="≥ atr_rank_window (480) : sinon le rang d'ATR est tronqué")
    p.add_argument("--lookback", type=int, default=24)
    a = p.parse_args()

    # use_cache=False : le cache disque ignore la limite demandée et peut renvoyer un
    # historique plus court que la fenêtre du rang d'ATR (et un diagnostic se lit en direct).
    raw = fetch_ohlcv(get_exchange(), a.symbol, a.timeframe, a.limit, use_cache=False)
    df = add_regime(add_features(raw))
    last = df.iloc[-1]
    th = RegimeThresholds()
    if len(df) < th.atr_rank_window:
        print(f"[!] {len(df)} barres < {th.atr_rank_window} : rang d'ATR calculé sur une "
              f"fenêtre tronquée, l'état peut basculer à tort en « compression »")
    print(f"{a.symbol} {a.timeframe} — {fmt(df.index[-1])}")
    print(f"{'état':<16}{last['regime']}")
    print(f"{'ER':<16}{last['er']:.2f}   (jambe ≥ {th.er_trend}, arrêt < {th.er_chop})")
    print(f"{'net / ATR':<16}{last['net_atr']:+.2f}")
    print(f"{'parcouru/ATR':<16}{last['travel_atr']:.2f}")
    print(f"{'rang ATR':<16}{last['atr_rank']:.2f}")

    sig = detect_stall(df, lookback=a.lookback)
    if sig is None:
        print("\naucun climax + AR sur la fenêtre : pas d'arrêt annoncé")
        return
    st = stall_state(df, sig)
    print(f"\n{sig.label} — climax {fmt(sig.climax_idx)}, AR {fmt(sig.ar_idx)} "
          f"(il y a {sig.bars_ago} barres)")
    print(f"{'plage':<16}{sig.low:.0f} – {sig.high:.0f}  ({sig.width_atr:.1f} ATR)")
    print(f"{'climax':<16}vol ×{sig.climax_vol:.2f}, spread {sig.climax_spread_atr:.2f} ATR, "
          f"CLV {sig.climax_clv:.2f}, jambe {sig.leg_atr:.1f} ATR")
    print(f"{'AR':<16}reprend {sig.retrace:.0%} de la jambe")
    print(f"{'cassures':<16}continuation {sig.break_cont:.0f} / retournement {sig.break_rev:.0f}")
    print(f"{'depuis l AR':<16}{st['bars_since_ar']} barres, issue : {st['issue']}")
    if st["issue"] == "en cours":
        print(f"\n{sig.verdict}")
    else:
        sens = "baissière" if sig.side < 0 else "haussière"
        quand = fmt(st["issue_ts"]) if st["issue_ts"] is not None else "?"
        print(f"\nsignal résolu en {st['issue']} ({quand}) : l'arrêt annoncé n'est plus actif. "
              f"La jambe {sens} n'est arrêtée qu'avec un NOUVEAU climax + AR.")


if __name__ == "__main__":  # pragma: no cover
    _main()
