"""positioning.py — lecture du **positionnement** (ratios long/short) en tierce.

Ce module met en forme ce que l'étude `research/ls_top_traders.md` a mesuré sur 3 ans
(déc. 2023 → déc. 2026), 6 actifs (BTC, ETH, SOL, XRP, BNB, DOGE), archive Binance
*metrics* 5 min. Les trois faits qui commandent le code :

1. **Il n'y a que deux axes indépendants**, pas quatre séries.
   - l'axe **comptes** : `all_accounts` (tout le monde) et `top_accounts` (top 20 % par
     solde de marge) sont **la même série** (corrélation des niveaux 0,83 à 0,98 ;
     des variations 0,85 à 0,90 selon l'actif) → regarder « les comptes des top traders »
     n'apprend rien de plus que le ratio global ;
   - l'axe **positions** : `top_positions` (part nette longue du top 20 %, pondérée par le
     notionnel) est la **seule** série vraiment distincte (corrélation avec les comptes
     0,13 à 0,49 en niveau, 0,00 à 0,20 en variation).
2. **Le ratio de COMPTES est en grande partie un miroir du prix récent** : β de sa variation
   24 h sur la variation 24 h du prix = −1,0 (DOGE) à −6,6 (BTC), R² jusqu'à 0,51. Dire
   « le ratio monte » revient souvent à dire « le prix vient de baisser ». D'où
   `price_adjusted_change` : on retire la part mécanique avant de lire quoi que ce soit.
3. **Le niveau brut n'est pas comparable d'un régime à l'autre** : sur BTC la moyenne
   trimestrielle du ratio de comptes va de 0,88 (47 % long) à 2,27 (69 % long). Un seuil
   absolu (« 70 % long = encombré ») se déclenche en permanence dans un régime et jamais
   dans l'autre → `crowding` lit un **percentile glissant**, pas un pourcentage.

Aucune fonction ne fait d'appel réseau : tout est testable hors-ligne.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# Fenêtres par défaut, en barres de la TF analysée.
WIN_NORM = 24 * 30      # normalisation du niveau (percentile / z) : ~30 j en 1h
WIN_BETA = 24 * 90      # estimation du β ratio↔prix : ~90 j en 1h
LAG_BETA = 24           # décalage du β : n'utilise que du passé (aucun lookahead)
CHG_BARS = 24           # fenêtre de variation du ratio : ~1 j en 1h
RANGE_WIN = 120         # fenêtre de détection de plage : ~5 j en 1h
# La fenêtre de plage se raisonne en **jours**, pas en barres : 120 barres en 1h, 30 en 4h,
# 15 en 8h (~5 jours). Mesuré : avec 120 barres en 4h (20 j), il ne reste que 14 épisodes
# non chevauchants — la porte ne sélectionne plus rien d'exploitable.
RANGE_MAX_WIDTH = 0.08  # (haut − bas) / milieu ≤ 8 % = plage

# Seuils de lecture (percentiles glissants, pas de valeurs absolues).
P_CROWDED = 0.85        # au-delà : un côté est encombré
P_EMPTY = 0.15          # en deçà : ce côté est dégarni
P_TELL = 2 / 3          # tercile haut/bas du tell (découpage de l'étude)


def net_share(ratio: "pd.Series | float"):
    """Ratio long/short → **part nette longue** dans −1…+1 : (r−1)/(r+1).

    Un ratio est multiplicatif et asymétrique (0,5 et 2 sont à la même distance de 1 mais
    pas en apparence) ; la part nette est additive et bornée, donc comparable d'un actif à
    l'autre et sommable avec l'OI (cf. `net_exposure`)."""
    if isinstance(ratio, pd.Series):
        r = ratio.astype(float)
    else:
        r = float(ratio)
    return (r - 1.0) / (r + 1.0)


def net_exposure(ratio: pd.Series, oi_coin: pd.Series) -> pd.Series:
    """Exposition nette **en coin** = part nette longue × OI (coin).

    Le ratio seul ne dit rien des montants : si les deux côtés doublent, il ne bouge pas.
    Multiplié par l'OI en coin (jamais en USD, cf. CLAUDE.md), il donne une grandeur dont
    la **variation** s'interprète comme un flux net de positions."""
    return net_share(ratio) * oi_coin.astype(float)


def crowding(ratio: pd.Series, win: int = WIN_NORM) -> pd.Series:
    """Encombrement du côté long : **percentile glissant** du niveau (0 → 1), fenêtre `win`.

    Remplace le seuil absolu « 70 % long = encombré », qui n'est pas transposable d'un
    régime à l'autre (cf. en-tête du module). ≥ `P_CROWDED` = côté long encombré (carburant
    de flush) ; ≤ `P_EMPTY` = côté long dégarni (carburant de squeeze)."""
    s = np.log(ratio.astype(float).clip(lower=1e-9))
    return s.rolling(win, min_periods=max(20, win // 4)).rank(pct=True)


def rolling_beta(y: pd.Series, x: pd.Series, win: int = WIN_BETA,
                 lag: int = LAG_BETA) -> pd.Series:
    """β de `y` sur `x` estimé sur une fenêtre **passée** puis décalé de `lag` barres.

    Le décalage garantit qu'aucune barre future n'entre dans le β utilisé pour la barre
    courante (l'étude a vérifié que le tell survit à cette contrainte)."""
    x = x.astype(float); y = y.astype(float)
    b = x.rolling(win, min_periods=max(50, win // 4)).cov(y) / \
        x.rolling(win, min_periods=max(50, win // 4)).var()
    return b.shift(lag)


def price_adjusted_change(ratio: pd.Series, close: pd.Series, bars: int = CHG_BARS,
                          win: int = WIN_BETA, lag: int = LAG_BETA) -> pd.DataFrame:
    """Variation du ratio **corrigée du mouvement du prix** sur `bars` barres.

    Colonnes : `chg` (variation brute de log(ratio)), `px` (variation de log(prix)),
    `beta` (β glissant passé), `res` (résidu = la part non expliquée par le prix),
    `res_p` (percentile glissant du résidu, pour la lecture).

    `res` > 0 = les comptes se sont allongés **plus** que la baisse du prix ne l'explique
    (achat de replis en excès) ; `res` < 0 = ils se sont délestés/retournés short plus que
    le prix ne l'explique."""
    lr = np.log(ratio.astype(float).clip(lower=1e-9))
    chg = lr.diff(bars)
    px = np.log(close.astype(float)).diff(bars)
    beta = rolling_beta(chg, px, win=win, lag=lag)
    res = chg - beta * px
    out = pd.DataFrame({"chg": chg, "px": px, "beta": beta, "res": res})
    out["res_p"] = res.rolling(win, min_periods=max(50, win // 4)).rank(pct=True)
    return out


def range_gate(df: pd.DataFrame, win: int = RANGE_WIN,
               max_width: float = RANGE_MAX_WIDTH) -> pd.DataFrame:
    """Barres situées dans une **plage** : (haut − bas) / milieu ≤ `max_width` sur `win`.

    Colonnes : `width` (largeur relative), `pos` (position de la clôture dans la plage,
    0 = plancher, 1 = plafond), `in_range` (booléen). Le tell de positionnement n'a été
    mesuré que **dans** ce régime : hors plage il disparaît (écart +0,47 %, p = 0,45)."""
    hi = df["high"].rolling(win).max()
    lo = df["low"].rolling(win).min()
    mid = (hi + lo) / 2.0
    width = (hi - lo) / mid
    span = (hi - lo).replace(0.0, np.nan)
    return pd.DataFrame({"width": width, "pos": (df["close"] - lo) / span,
                         "in_range": width <= max_width}, index=df.index)


def read_positioning(df: pd.DataFrame, ratio: "pd.Series | None",
                     top_positions: "pd.Series | None" = None,
                     oi_coin: "pd.Series | None" = None, win: int = WIN_NORM,
                     bars: int = CHG_BARS, range_win: int = RANGE_WIN) -> dict:
    """Lecture **froide** du positionnement sur la dernière barre de `df`.

    `ratio` = ratio long/short de **comptes** (ce que sert Coinalyze / `fetch_long_short_ratio`
    — c'est la foule, pas les baleines) ; `top_positions` = part des positions du top 20 %
    (archive *metrics*, retard ~1 j) ; `oi_coin` facultatif pour l'exposition nette.

    Renvoie un dict : `crowding` (percentile du côté long), `tell` ('exces_achat',
    'exces_vente', 'neutre' ou None), `regime` ('plage' / 'hors plage'), `verdict`
    (texte en une phrase, vocabulaire maison), `fiable` (le tell n'est mesuré que dans une
    plage). Jamais d'affirmation directionnelle sur le seul positionnement : le verdict dit
    « confirme / affaiblit / rien d'exploitable », à croiser avec volume puis OI."""
    out = {"crowding": None, "tell": None, "regime": None, "verdict": None,
           "fiable": False, "res_p": None, "top_positions_p": None}
    if df is None or len(df) < 2:
        return out
    # `range_win` doit couvrir ~5 jours de la TF analysée (120 en 1h, 30 en 4h, 15 en 8h).
    g = range_gate(df, win=min(range_win, max(10, len(df) // 2)))
    in_r = bool(g["in_range"].iloc[-1]) if pd.notna(g["in_range"].iloc[-1]) else False
    out["regime"] = "plage" if in_r else "hors plage"
    out["pos_plage"] = float(g["pos"].iloc[-1]) if pd.notna(g["pos"].iloc[-1]) else None

    if ratio is None or len(ratio.dropna()) < 30:
        out["verdict"] = "positionnement indisponible — lecture volume + OI seuls."
        return out
    r = ratio.reindex(df.index).astype(float)
    cw = crowding(r, win=win)
    out["crowding"] = float(cw.iloc[-1]) if pd.notna(cw.iloc[-1]) else None
    pa = price_adjusted_change(r, df["close"], bars=bars, win=min(WIN_BETA, max(60, len(df))))
    rp = pa["res_p"].iloc[-1]
    out["res_p"] = float(rp) if pd.notna(rp) else None
    out["beta"] = float(pa["beta"].iloc[-1]) if pd.notna(pa["beta"].iloc[-1]) else None
    if out["res_p"] is not None:
        out["tell"] = ("exces_achat" if out["res_p"] >= P_TELL else
                       "exces_vente" if out["res_p"] <= 1 - P_TELL else "neutre")
    if top_positions is not None and len(top_positions.dropna()) >= 30:
        tp = crowding(top_positions.reindex(df.index).astype(float), win=win)
        out["top_positions_p"] = float(tp.iloc[-1]) if pd.notna(tp.iloc[-1]) else None
    if oi_coin is not None and len(oi_coin.dropna()) >= bars + 1:
        ne = net_exposure(r, oi_coin.reindex(df.index))
        out["flux_net_coin"] = float(ne.diff(bars).iloc[-1])
    out["fiable"] = bool(in_r and out["tell"] in ("exces_achat", "exces_vente"))

    bits = []
    if out["crowding"] is not None:
        if out["crowding"] >= P_CROWDED:
            bits.append(f"côté long encombré (percentile {out['crowding']:.2f} sur {win} barres) "
                        "— carburant de flush si le support casse")
        elif out["crowding"] <= P_EMPTY:
            bits.append(f"côté long dégarni (percentile {out['crowding']:.2f}) "
                        "— des shorts sont en place, carburant de squeeze")
        else:
            bits.append(f"encombrement neutre (percentile {out['crowding']:.2f})")
    if out["tell"] == "exces_achat":
        bits.append("les comptes se sont allongés plus que la baisse du prix ne l'explique")
    elif out["tell"] == "exces_vente":
        bits.append("les comptes se sont délestés / retournés short plus que le prix ne l'explique")
    if out["fiable"]:
        sens = "hausse" if out["tell"] == "exces_achat" else "baisse"
        bits.append(f"en plage, ce déséquilibre a penché vers la {sens} sur ~3 j "
                    "(écart mesuré ±0,8 %/côté, 6 actifs sur 6) — confirme ou affaiblit, "
                    "ne décide pas")
    else:
        bits.append("hors plage le tell n'est pas mesuré — rien d'exploitable ici")
    if out["top_positions_p"] is not None:
        bits.append(f"positions du top 20 % au percentile {out['top_positions_p']:.2f} "
                    "(pro-cyclique : haut aux sommets, bas aux creux — pas un vote directionnel)")
    out["verdict"] = " ; ".join(bits) + "."
    return out
